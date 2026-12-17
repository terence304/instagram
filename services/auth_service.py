"""Authentication service -- JWT token-based auth."""

from datetime import datetime, timedelta

from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import config
from models.user import User
from services.id_generator import SnowflakeIDGenerator

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(user_id: int) -> str:
    """Create a JWT containing user_id."""
    expire = datetime.utcnow() + timedelta(minutes=config.token_expire_minutes)
    payload = {"sub": str(user_id), "exp": expire}
    return jwt.encode(payload, config.secret_key, algorithm=ALGORITHM)


def decode_token(token: str) -> dict | None:
    """Decode and validate a JWT. Returns payload or None."""
    try:
        return jwt.decode(token, config.secret_key, algorithms=[ALGORITHM])
    except JWTError:
        return None


async def register_user(
    db: AsyncSession,
    id_gen: SnowflakeIDGenerator,
    username: str,
    email: str,
    password: str,
    display_name: str | None = None,
) -> User:
    """Register a new user."""
    user = User(
        user_id=id_gen.generate(),
        username=username,
        email=email,
        password_hash=hash_password(password),
        display_name=display_name or username,
    )
    db.add(user)
    await db.commit()
    return user


async def authenticate_user(
    db: AsyncSession, username: str, password: str
) -> User | None:
    """Verify credentials and return user, or None."""
    result = await db.execute(select(User).where(User.username == username))
    user = result.scalar_one_or_none()
    if user and verify_password(password, user.password_hash):
        return user
    return None


async def get_user_by_id(db: AsyncSession, user_id: int) -> User | None:
    result = await db.execute(select(User).where(User.user_id == user_id))
    return result.scalar_one_or_none()
