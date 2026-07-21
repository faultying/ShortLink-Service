from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from sqlalchemy.ext.asyncio import AsyncSession
import logging

from app.models.link import async_session, User
from app.schemas.link import ShortLinkCreate, ShortLinkResponse, ShortLinkStats
from app.services import link_service
from app.api.auth import get_current_user
from app.core.config import settings

logger = logging.getLogger(__name__)

limiter = Limiter(key_func=get_remote_address)

router = APIRouter(prefix="/api", tags=["shorten"])

async def get_db():
    """
    获取异步数据库会话
    
    Returns:
        AsyncSession: SQLAlchemy异步数据库会话
    """
    async with async_session() as session:
        yield session

@router.post("/shorten", response_model=ShortLinkResponse)
@limiter.limit(settings.RATE_LIMIT_CREATE)
async def create_short_link(
    request: Request,
    data: ShortLinkCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    创建短链接
    
    流程：
    1. Token验证获取当前用户
    2. 从请求获取基础URL
    3. 调用link_service创建短链接
    4. 构建完整短链接URL
    5. 返回短链接信息
    
    Args:
        request: FastAPI请求对象
        data: 短链接创建数据（long_url, expired_at）
        db: 异步数据库会话
        current_user: 当前认证用户
    
    Returns:
        ShortLinkResponse: 短链接信息
    """
    logger.info(f"[create_short_link] User {current_user.username} creating short link for: {data.long_url}")
    
    base_url = str(request.base_url).rstrip("/")
    data.user_id = current_user.id
    
    link = await link_service.create_short_link(db, data, base_url)
    
    short_url = f"{base_url}/{link.short_code}"
    logger.info(f"[create_short_link] Short link created: {short_url}")
    
    return ShortLinkResponse.from_orm(link, short_url=short_url)

@router.get("/stats/{short_code}", response_model=ShortLinkStats)
async def get_link_stats(
    short_code: str,
    db: AsyncSession = Depends(get_db)
):
    """
    获取短链接统计信息
    
    流程：
    1. 调用link_service获取统计数据
    2. 检查短链接是否存在
    3. 返回统计信息（点击次数、UV数、创建时间）
    
    Args:
        short_code: 短链接码
        db: 异步数据库会话
    
    Returns:
        ShortLinkStats: 统计信息
    
    Raises:
        HTTPException(404): 短链接不存在
    """
    logger.info(f"[get_link_stats] Getting stats for: {short_code}")
    
    stats = await link_service.get_short_link_stats(db, short_code)
    
    if not stats["created_at"]:
        logger.warning(f"[get_link_stats] Short link not found: {short_code}")
        raise HTTPException(status_code=404, detail="Short link not found")
        
    logger.info(f"[get_link_stats] Stats retrieved: clicks={stats['total_clicks']}, uv={stats['uv_count']}")
    return stats

@router.delete("/shorten/{short_code}")
async def delete_short_link(
    short_code: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    删除短链接
    
    流程：
    1. Token验证获取当前用户
    2. 调用link_service删除短链接
    3. 返回删除成功消息
    
    Args:
        short_code: 短链接码
        db: 异步数据库会话
        current_user: 当前认证用户
    
    Returns:
        dict: 删除成功消息
    
    Raises:
        HTTPException(404): 短链接不存在
    """
    logger.info(f"[delete_short_link] User {current_user.username} deleting: {short_code}")
    
    success = await link_service.delete_short_link(db, short_code)
    if not success:
        logger.warning(f"[delete_short_link] Not found: {short_code}")
        raise HTTPException(status_code=404, detail="Short link not found")
    
    logger.info(f"[delete_short_link] Deleted successfully: {short_code}")
    return {"message": "Short link deleted successfully"}