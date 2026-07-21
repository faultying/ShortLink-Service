from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from sqlalchemy.ext.asyncio import AsyncSession
import logging

from app.models.link import async_session
from app.services import link_service
from app.core.config import settings
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)

limiter = Limiter(key_func=get_remote_address)

router = APIRouter(tags=["redirect"])

async def get_db():
    """
    获取异步数据库会话
    
    Returns:
        AsyncSession: SQLAlchemy异步数据库会话
    """
    async with async_session() as session:
        yield session

@router.get("/{short_code}")
@limiter.limit(settings.RATE_LIMIT_REDIRECT)
async def redirect_to_long_url(
    short_code: str,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    短链接重定向
    
    三级缓存查询流程：
    1. 布隆过滤器快速判断短码是否可能存在
    2. L1本地缓存查询（cachetools TTLCache）
    3. Redis分布式缓存查询
    4. 数据库查询（缓存穿透时）
    5. 更新缓存（L1 + Redis）
    6. 异步记录访问日志（Celery任务）
    7. 更新UV计数（Redis HyperLogLog）
    8. 302重定向到长链接
    
    Args:
        short_code: 短链接码
        request: FastAPI请求对象
        db: 异步数据库会话
    
    Returns:
        RedirectResponse: 302重定向响应
    
    Raises:
        HTTPException(404): 短链接不存在或已过期
    """
    logger.info(f"[redirect] Request for short_code: {short_code}")
    
    long_url = await link_service.get_long_url(short_code)
    logger.info(f"[redirect] Cache lookup result: {'found' if long_url else 'miss'}")

    if not long_url:
        long_url = await link_service.get_long_url_from_db(db, short_code)
        logger.info(f"[redirect] DB lookup result: {'found' if long_url else 'not found'}")
        
        if not long_url:
            logger.warning(f"[redirect] Short link not found: {short_code}")
            raise HTTPException(status_code=404, detail="Short link not found")
            
        await link_service.update_cache(short_code, long_url)
        logger.info(f"[redirect] Cache warmed for: {short_code}")

    ip = request.client.host if request.client else None
    user_agent = request.headers.get("User-Agent")
    referer = request.headers.get("Referer")
    logger.info(f"[redirect] Access details - IP: {ip}, User-Agent: {user_agent[:50] if user_agent else None}")

    try:
        await link_service.increment_uv(short_code, ip)
        logger.info(f"[redirect] UV count updated")
    except Exception as e:
        logger.error(f"[redirect] Failed to increment UV count: {e}")

    try:
        from app.schemas.link import AccessLogCreate
        await link_service.record_access_log(db, AccessLogCreate(
            short_code=short_code,
            ip=ip,
            user_agent=user_agent,
            referer=referer
        ))
        logger.info(f"[redirect] Access log recorded")
    except Exception as e:
        logger.error(f"[redirect] Failed to record access log: {e}")

    logger.info(f"[redirect] Redirecting to: {long_url}")
    response = RedirectResponse(url=long_url, status_code=302)
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "*"
    return response