"""Auth router -- register and login."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from models.database import get_db
from services.auth_service import authenticate_user, create_access_token, register_user

router = APIRouter(prefix="/v1/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    username: str
    email: str
    password: str
    display_name: str | None = None


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str


@router.post("/register", response_model=TokenResponse, status_code=201)
async def register(req: RegisterRequest, db: AsyncSession = Depends(get_db)):
    from main import app_state

    try:
        user = await register_user(
            db, app_state.id_generator, req.username, req.email, req.password, req.display_name
        )
    except Exception:
        raise HTTPException(status_code=400, detail="Username or email already taken")

    token = create_access_token(user.user_id)
    return TokenResponse(access_token=token, user_id=str(user.user_id))


@router.post("/login", response_model=TokenResponse)
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    user = await authenticate_user(db, req.username, req.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_access_token(user.user_id)
    return TokenResponse(access_token=token, user_id=str(user.user_id))
