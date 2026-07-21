from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from cachetools import TTLCache
import redis.asyncio as redis
from datetime import datetime, timezone, timedelta
import logging

from app.utils.timezone import now, is_expired, to_db_datetime
from app.core.config import settings
from app.core.snowflake import snowflake, base62_encoder
from app.models.link import ShortLink, LinkAccessLog
from app.schemas.link import ShortLinkCreate, AccessLogCreate, normalize_url
from app.utils.bloom_filter import BloomFilter, MemoryBloomFilter

logger = logging.getLogger(__name__)

redis_client = None
redis_available = False

async def init_redis():
    """
    初始化Redis客户端连接
    
    使用redis-py 4.x异步API创建Redis连接，通过PING命令验证连接有效性
    连接成功后设置redis_available标志为True，失败则保持为None并记录错误日志
    
    Returns:
        None
    """
    global redis_client, redis_available
    try:
        redis_client = redis.from_url(
            settings.REDIS_URL,
            max_connections=settings.REDIS_MAX_CONNECTIONS,
            socket_timeout=10,
            socket_connect_timeout=10,
            health_check_interval=30
        )
        await redis_client.ping()
        redis_available = True
        logger.info("[link_service] Redis client initialized successfully")
    except Exception as e:
        redis_client = None
        redis_available = False
        logger.error(f"[link_service] Redis initialization failed: {e}")

l1_cache = TTLCache(maxsize=1000, ttl=300)
logger.info("[link_service] L1 cache initialized: maxsize=1000, ttl=300s")

bloom_filter = MemoryBloomFilter()
logger.info("[link_service] Using Memory BloomFilter (Redis will be initialized on first use)")


async def create_short_link(db: AsyncSession, data: ShortLinkCreate, base_url: str = "http://localhost:8000") -> ShortLink:
    """
    创建短链接
    
    流程：
    1. 使用雪花算法生成唯一ID，通过Base62编码生成短码
    2. 检查短码是否已存在（防止碰撞），碰撞则重新生成
    3. 将短链接记录保存到数据库
    4. 将短码添加到布隆过滤器
    
    Args:
        db: 异步数据库会话
        data: 短链接创建数据（包含long_url, expired_at等）
        base_url: 基础URL，用于构建完整短链接
    
    Returns:
        ShortLink: 创建成功的短链接模型对象
    """
    logger.info(f"[create_short_link] Starting, long_url: {data.long_url}")
    
    snowflake_id = snowflake.generate()
    short_code = base62_encoder.encode(snowflake_id)
    logger.info(f"[create_short_link] Generated short_code: {short_code}")
    
    existing_link = await db.execute(select(ShortLink).where(ShortLink.short_code == short_code))
    if existing_link.scalar_one_or_none():
        logger.warning(f"[create_short_link] Code collision detected, regenerating...")
        snowflake_id = snowflake.generate()
        short_code = base62_encoder.encode(snowflake_id)
    
    normalized_url = normalize_url(data.long_url)
    logger.info(f"[create_short_link] Normalized URL: {normalized_url}")
    
    if data.expired_at is None:
        data.expired_at = now() + timedelta(minutes=30)
        logger.info(f"[create_short_link] Set default expired_at: {data.expired_at}")
    
    db_expired_at = to_db_datetime(data.expired_at) if data.expired_at else None
    
    short_link = ShortLink(
        short_code=short_code,
        long_url=normalized_url,
        user_id=data.user_id,
        expired_at=db_expired_at
    )
    
    db.add(short_link)
    await db.commit()
    await db.refresh(short_link)
    logger.info(f"[create_short_link] Saved to database, id: {short_link.id}")
    
    await bloom_filter.add(short_code)
    logger.info(f"[create_short_link] Added to bloom filter")
    
    return short_link


async def get_long_url(short_code: str) -> str | None:
    """
    从缓存获取长链接
    
    三级缓存查询策略：
    1. 布隆过滤器快速判断短码是否可能存在（过滤不存在的请求）
    2. L1本地缓存（cachetools TTLCache）查询
    3. Redis分布式缓存查询，命中后同时更新L1缓存
    
    Args:
        short_code: 短链接码
    
    Returns:
        str | None: 长链接URL，未命中返回None
    """
    logger.info(f"[get_long_url] Looking up short_code: {short_code}")
    
    if not await bloom_filter.contains(short_code):
        logger.info(f"[get_long_url] Bloom filter says not exists, returning None")
        return None
    
    if short_code in l1_cache:
        long_url = l1_cache[short_code]
        logger.info(f"[get_long_url] Found in L1 cache: {long_url}")
        return long_url
    
    if redis_available and redis_client:
        try:
            long_url = await redis_client.get(f"shortlink:{short_code}")
            if long_url:
                if isinstance(long_url, bytes):
                    long_url = long_url.decode('utf-8')
                l1_cache[short_code] = long_url
                logger.info(f"[get_long_url] Found in Redis cache: {long_url}, warmed L1 cache")
                return long_url
        except Exception as e:
            logger.error(f"[get_long_url] Redis get failed: {e}")
    
    logger.info(f"[get_long_url] Cache miss, returning None (will query DB)")
    return None


async def get_long_url_from_db(db: AsyncSession, short_code: str) -> str | None:
    """
    从数据库查询长链接
    
    查询数据库获取短码对应的长链接，同时检查是否过期
    
    Args:
        db: 异步数据库会话
        short_code: 短链接码
    
    Returns:
        str | None: 长链接URL，不存在或已过期返回None
    """
    logger.info(f"[get_long_url_from_db] Querying database for short_code: {short_code}")
    
    result = await db.execute(select(ShortLink).where(ShortLink.short_code == short_code))
    link = result.scalar_one_or_none()
    
    if link:
        if is_expired(link.expired_at):
            logger.warning(f"[get_long_url_from_db] Link expired: {short_code}")
            return None
        normalized_url = normalize_url(link.long_url)
        logger.info(f"[get_long_url_from_db] Found in database: {link.long_url}, normalized to: {normalized_url}")
        return normalized_url
    
    logger.warning(f"[get_long_url_from_db] Not found in database: {short_code}")
    return None


async def update_cache(short_code: str, long_url: str) -> None:
    """
    更新缓存
    
    同时更新L1本地缓存和Redis分布式缓存，Redis缓存设置TTL过期时间
    
    Args:
        short_code: 短链接码
        long_url: 长链接URL
    
    Returns:
        None
    """
    logger.info(f"[update_cache] Updating cache for {short_code} -> {long_url}")
    
    l1_cache[short_code] = long_url
    logger.info(f"[update_cache] Updated L1 cache")
    
    if redis_available and redis_client:
        try:
            await redis_client.setex(
                f"shortlink:{short_code}",
                settings.REDIS_CACHE_TTL,
                long_url
            )
            logger.info(f"[update_cache] Updated Redis cache, ttl: {settings.REDIS_CACHE_TTL}s")
        except Exception as e:
            logger.error(f"[update_cache] Redis setex failed: {e}")


async def record_access_log(db: AsyncSession, data: AccessLogCreate) -> None:
    """
    记录访问日志
    
    将短链接访问记录写入数据库，包含IP、User-Agent、Referer等信息
    
    Args:
        db: 异步数据库会话
        data: 访问日志数据
    
    Returns:
        None
    """
    logger.info(f"[record_access_log] Recording access: {data.short_code}, ip: {data.ip}")
    
    log = LinkAccessLog(
        short_code=data.short_code,
        ip=data.ip,
        user_agent=data.user_agent,
        referer=data.referer
    )
    db.add(log)
    await db.commit()
    logger.info(f"[record_access_log] Saved to database")


async def increment_uv(short_code: str, ip: str, client=None) -> None:
    """
    增加UV计数（异步版本）
    
    使用Redis HyperLogLog数据结构统计独立访客数，具有去重特性
    
    Args:
        short_code: 短链接码
        ip: 访问者IP地址
        client: 可选的Redis客户端实例
    
    Returns:
        None
    """
    red = client or redis_client
    if redis_available and red and ip:
        try:
            await red.pfadd(f"uv:{short_code}", ip)
            logger.info(f"[increment_uv] Added to HyperLogLog: {short_code}, ip: {ip}")
        except Exception as e:
            logger.error(f"[increment_uv] Redis pfadd failed: {e}")


def increment_uv_sync(short_code: str, ip: str) -> None:
    """
    增加UV计数（同步版本，用于Celery任务）
    
    使用同步Redis客户端执行HyperLogLog计数
    
    Args:
        short_code: 短链接码
        ip: 访问者IP地址
    
    Returns:
        None
    """
    if not ip:
        return
    
    try:
        import redis
        sync_redis = redis.Redis.from_url(settings.REDIS_URL)
        sync_redis.pfadd(f"uv:{short_code}", ip)
        logger.info(f"[increment_uv_sync] Added to HyperLogLog: {short_code}, ip: {ip}")
    except Exception as e:
        logger.error(f"[increment_uv_sync] Redis pfadd failed: {e}")


async def get_short_link_stats(db: AsyncSession, short_code: str):
    """
    获取短链接统计信息
    
    查询数据库获取点击次数，从Redis HyperLogLog获取UV数
    
    Args:
        db: 异步数据库会话
        short_code: 短链接码
    
    Returns:
        dict: 包含total_clicks(点击次数), uv_count(独立访客数), created_at(创建时间)
    """
    logger.info(f"[get_short_link_stats] Getting stats for: {short_code}")
    
    click_count_result = await db.execute(
        select(func.count(LinkAccessLog.id)).where(LinkAccessLog.short_code == short_code)
    )
    click_count = click_count_result.scalar_one()
    
    uv_count = 0
    if redis_available and redis_client:
        try:
            uv_count = int(await redis_client.pfcount(f"uv:{short_code}"))
            logger.info(f"[get_short_link_stats] UV count from Redis: {uv_count}")
        except Exception as e:
            logger.error(f"[get_short_link_stats] Redis pfcount failed: {e}")
            uv_count = 0
    
    link_result = await db.execute(
        select(ShortLink.created_at).where(ShortLink.short_code == short_code)
    )
    created_at = link_result.scalar_one_or_none()
    
    logger.info(f"[get_short_link_stats] Stats: clicks={click_count}, uv={uv_count}")
    
    return {
        "short_code": short_code,
        "total_clicks": click_count,
        "uv_count": uv_count,
        "created_at": created_at
    }


async def get_short_link_by_code(db: AsyncSession, short_code: str) -> ShortLink | None:
    """
    根据短码查询短链接模型
    
    Args:
        db: 异步数据库会话
        short_code: 短链接码
    
    Returns:
        ShortLink | None: 短链接模型对象，不存在返回None
    """
    result = await db.execute(select(ShortLink).where(ShortLink.short_code == short_code))
    return result.scalar_one_or_none()


async def delete_short_link(db: AsyncSession, short_code: str) -> bool:
    """
    删除短链接
    
    删除数据库记录，同时清除L1缓存和Redis缓存
    
    Args:
        db: 异步数据库会话
        short_code: 短链接码
    
    Returns:
        bool: 删除成功返回True，未找到返回False
    """
    logger.info(f"[delete_short_link] Deleting: {short_code}")
    
    result = await db.execute(select(ShortLink).where(ShortLink.short_code == short_code))
    link = result.scalar_one_or_none()
    if not link:
        logger.warning(f"[delete_short_link] Not found: {short_code}")
        return False
    
    await db.delete(link)
    await db.commit()
    logger.info(f"[delete_short_link] Deleted from database")
    
    try:
        del l1_cache[short_code]
        logger.info(f"[delete_short_link] Cleared L1 cache")
    except KeyError:
        pass
    
    if redis_available and redis_client:
        try:
            await redis_client.delete(f"shortlink:{short_code}")
            logger.info(f"[delete_short_link] Cleared Redis cache")
        except Exception as e:
            logger.error(f"[delete_short_link] Redis delete failed: {e}")
    
    return True
