from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import timedelta
import logging

from app.models.link import async_session, User
from app.core.security import verify_password, get_password_hash, create_access_token, decode_access_token, ACCESS_TOKEN_EXPIRE_MINUTES
from app.schemas.auth import UserCreate, UserResponse, Token

logger = logging.getLogger(__name__)

router = APIRouter(tags=["auth"])

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/login")

async def get_db():
    """
    获取异步数据库会话
    
    Returns:
        AsyncSession: SQLAlchemy异步数据库会话
    """
    async with async_session() as session:
        yield session

async def get_current_user(
    token: str = Depends(oauth2_scheme), 
    db: AsyncSession = Depends(get_db)
) -> User | None:
    """
    获取当前认证用户
    
    流程：
    1. 从请求头提取Bearer Token
    2. 解码JWT验证签名和过期时间
    3. 从Payload提取用户名
    4. 查询数据库验证用户存在
    
    Args:
        token: JWT Token
        db: 异步数据库会话
    
    Returns:
        User: 用户模型对象
    
    Raises:
        HTTPException(401): Token无效或用户不存在
    """
    logger.info(f"[get_current_user] Validating token")
    
    payload = decode_access_token(token)
    if not payload:
        logger.warning(f"[get_current_user] Invalid token")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    username = payload.get("sub")
    if not username:
        logger.warning(f"[get_current_user] No username in token")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    result = await db.execute(select(User).where(User.username == username))
    user = result.scalar_one_or_none()
    
    if not user:
        logger.warning(f"[get_current_user] User not found: {username}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    logger.info(f"[get_current_user] User validated: {username}")
    return user

@router.post("/register", response_model=UserResponse)
async def register(user_data: UserCreate, db: AsyncSession = Depends(get_db)):
    """
    用户注册
    
    流程：
    1. 检查用户名是否已存在
    2. 检查邮箱是否已存在
    3. 使用pbkdf2_sha256哈希密码
    4. 创建用户并保存到数据库
    
    Args:
        user_data: 用户注册数据
        db: 异步数据库会话
    
    Returns:
        UserResponse: 用户信息
    
    Raises:
        HTTPException(400): 用户名或邮箱已存在
    """
    logger.info(f"[register] Registering user: {user_data.username}, email: {user_data.email}")
    
    existing_user = await db.execute(select(User).where(User.username == user_data.username))
    if existing_user.scalar_one_or_none():
        logger.warning(f"[register] Username already exists: {user_data.username}")
        raise HTTPException(status_code=400, detail="Username already registered")
        
    existing_email = await db.execute(select(User).where(User.email == user_data.email))
    if existing_email.scalar_one_or_none():
        logger.warning(f"[register] Email already exists: {user_data.email}")
        raise HTTPException(status_code=400, detail="Email already registered")
    
    hashed_password = get_password_hash(user_data.password)
    logger.info(f"[register] Password hashed")
    
    new_user = User(
        username=user_data.username,
        email=user_data.email,
        hashed_password=hashed_password
    )
    
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)
    logger.info(f"[register] User created successfully, id: {new_user.id}")

    return UserResponse.model_validate(new_user)

@router.post("/login", response_model=Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(get_db)):
    """
    用户登录
    
    流程：
    1. 查询数据库获取用户信息
    2. 验证密码正确性
    3. 创建JWT Token（有效期30分钟）
    4. 返回Token
    
    Args:
        form_data: OAuth2密码表单（username, password）
        db: 异步数据库会话
    
    Returns:
        Token: 包含access_token和token_type
    
    Raises:
        HTTPException(401): 用户名或密码错误
    """
    logger.info(f"[login] Login attempt for username: {form_data.username}")
    
    result = await db.execute(select(User).where(User.username == form_data.username))
    user = result.scalar_one_or_none()
    
    if not user or not verify_password(form_data.password, user.hashed_password):
        logger.warning(f"[login] Failed login attempt: {form_data.username}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username, "user_id": user.id},
        expires_delta=access_token_expires
    )
    
    logger.info(f"[login] Login successful: {form_data.username}")
    return {"access_token": access_token, "token_type": "bearer"}