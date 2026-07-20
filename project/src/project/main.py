import os
import pickle
from datetime import timedelta
from fastapi import FastAPI, Depends, HTTPException, Query, status, UploadFile, File
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
import jwt
import redis.asyncio as redis
import cloudinary
import cloudinary.uploader

try:
    from fastapi_limiter import FastLimiter
    from fastapi_limiter.depends import RateLimiter
    HAS_LIMITER = True
except (ImportError, Exception):
    HAS_LIMITER = False
    def RateLimiter(*args, **kwargs):
        return lambda: None

from src.project.database import engine, Base, get_db, ACCESS_TOKEN_EXPIRE_MINUTES, REFRESH_TOKEN_EXPIRE_DAYS, SECRET_KEY, ALGORITHM, REDIS_URL
import src.project.models
import src.project.crud as crud
from src.project.schemas import ContactCreate, ContactUpdate, ContactResponse, UserCreate, UserResponse, Token, TokenRefreshRequest, RequestEmail, ResetPassword
from src.project.auth import verify_password, create_access_token, create_refresh_token, get_current_user, create_email_token, get_password_hash, get_redis_client
from src.project.mail_services import send_verification_email, send_reset_password_email

app = FastAPI(title="Contacts API", version="3.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

cloudinary.config(
    cloud_name=os.getenv("CLOUDINARY_NAME", "dummy"),
    api_key=os.getenv("CLOUDINARY_API_KEY", "dummy"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET", "dummy"),
    secure=True
)

@app.on_event("startup")
async def startup():
    Base.metadata.create_all(bind=engine)
    if HAS_LIMITER:
        try:
            async_redis = redis.from_url(REDIS_URL, encoding="utf-8", decode_responses=True)
            await FastLimiter.init(async_redis)
        except Exception:
            pass

@app.post("/auth/signup", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def signup(user_data: UserCreate, db: Session = Depends(get_db)):
    db_user = crud.get_user_by_email(db, email=user_data.email)
    if db_user:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    new_user = crud.create_user(db=db, user_data=user_data)
    token = create_email_token(data={"sub": new_user.email})
    try:
        await send_verification_email(new_user.email, token)
    except Exception:
        pass
    return new_user

@app.get("/auth/verify/{token}")
def verify_email(token: str, db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email = payload.get("sub")
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid token")
    user = crud.get_user_by_email(db, email=email)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.is_verified:
        return {"message": "Already verified"}
    crud.verify_user_email(db, user)
    return {"message": "Email verified successfully"}

@app.post("/auth/login", response_model=Token, status_code=status.HTTP_201_CREATED)
async def login(login_data: UserCreate, db: Session = Depends(get_db), redis_pool: redis.Redis = Depends(get_redis_client)):
    user = crud.get_user_by_email(db, email=login_data.email)
    if not user or not verify_password(login_data.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    if not user.is_verified:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Email not verified")
    
    access_token = create_access_token(data={"sub": user.email}, expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    refresh_token = create_refresh_token(data={"sub": user.email}, expires_delta=timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS))
    
    crud.update_user_refresh_token(db, user, refresh_token)
    try:
        await redis_pool.setex(f"user:{user.email}", 1800, pickle.dumps(user))
    except Exception:
        pass
    
    return {"access_token": access_token, "refresh_token": refresh_token, "token_type": "bearer"}

@app.post("/auth/request-password-reset")
async def request_password_reset(body: RequestEmail, db: Session = Depends(get_db)):
    user = crud.get_user_by_email(db, email=body.email)
    if user:
        token = create_email_token(data={"sub": user.email})
        try:
            await send_reset_password_email(user.email, token)
        except Exception:
            pass
    return {"message": "If the email exists, a reset link has been sent"}

@app.get("/auth/reset-password-confirm/{token}", response_class=HTMLResponse)
def reset_password_page(token: str):
    return f"""
    <html>
        <head><title>Reset Password</title></head>
        <body>
            <h2>Enter your new password</h2>
            <form action="/auth/reset-password" method="POST">
                <input type="hidden" name="token" value="{token}" />
                <input type="password" name="new_password" placeholder="New Password" required minlength="6" />
                <button type="submit">Reset Password</button>
            </form>
        </body>
    </html>
    """

@app.post("/auth/reset-password")
def reset_password(body: ResetPassword, db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(body.token, SECRET_KEY, algorithms=[ALGORITHM])
        email = payload.get("sub")
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired token")
    user = crud.get_user_by_email(db, email=email)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    crud.reset_user_password(db, user, get_password_hash(body.new_password))
    return {"message": "Password reset successfully"}

@app.patch("/users/avatar", response_model=UserResponse)
async def update_avatar(file: UploadFile = File(...), db: Session = Depends(get_db), current_user: src.project.models.User = Depends(get_current_user), redis_pool: redis.Redis = Depends(get_redis_client)):
    r = cloudinary.uploader.upload(file.file, public_id=f"avatars/{current_user.id}", overwrite=True)
    src_url = cloudinary.CloudinaryImage(f"avatars/{current_user.id}").build_url(width=250, height=250, crop="fill", version=r.get("version"))
    updated_user = crud.update_user_avatar(db, current_user, src_url)
    try:
        await redis_pool.setex(f"user:{updated_user.email}", 1800, pickle.dumps(updated_user))
    except Exception:
        pass
    return updated_user

@app.post("/contacts", response_model=ContactResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(RateLimiter(times=5, seconds=60))])
def create_contact(contact: ContactCreate, db: Session = Depends(get_db), current_user: src.project.models.User = Depends(get_current_user)):
    return crud.create_contact(db=db, contact=contact, user_id=current_user.id)

@app.get("/contacts", response_model=list[ContactResponse], dependencies=[Depends(RateLimiter(times=20, seconds=60))])
def read_contacts(skip: int = 0, limit: int = 100, db: Session = Depends(get_db), current_user: src.project.models.User = Depends(get_current_user)):
    return crud.get_contacts(db=db, user_id=current_user.id, skip=skip, limit=limit)

@app.get("/contacts/search", response_model=list[ContactResponse])
def search_contacts(query: str = Query(..., min_length=1), db: Session = Depends(get_db), current_user: src.project.models.User = Depends(get_current_user)):
    return crud.search_contacts(db=db, query=query, user_id=current_user.id)

@app.get("/contacts/birthdays", response_model=list[ContactResponse])
def get_upcoming_birthdays(db: Session = Depends(get_db), current_user: src.project.models.User = Depends(get_current_user)):
    return crud.get_upcoming_birthdays(db=db, user_id=current_user.id)

@app.get("/contacts/{contact_id}", response_model=ContactResponse)
def read_contact(contact_id: int, db: Session = Depends(get_db), current_user: src.project.models.User = Depends(get_current_user)):
    db_contact = crud.get_contact_by_id(db=db, contact_id=contact_id, user_id=current_user.id)
    if db_contact is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    return db_contact

@app.put("/contacts/{contact_id}", response_model=ContactResponse)
def update_contact(contact_id: int, contact_data: ContactUpdate, db: Session = Depends(get_db), current_user: src.project.models.User = Depends(get_current_user)):
    db_contact = crud.update_contact(db=db, contact_id=contact_id, contact_data=contact_data, user_id=current_user.id)
    if db_contact is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    return db_contact

@app.delete("/contacts/{contact_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_contact(contact_id: int, db: Session = Depends(get_db), current_user: src.project.models.User = Depends(get_current_user)):
    db_contact = crud.delete_contact(db=db, contact_id=contact_id, user_id=current_user.id)
    if db_contact is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    return None