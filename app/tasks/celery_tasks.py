from celery import shared_task
from sqlalchemy import select, func
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.config import settings
from app.models.link import ShortLink, LinkAccessLog, Base
from app.services import link_service
from app.utils.timezone import now, to_db_datetime

sync_engine = create_engine(
    settings.DATABASE_URL.replace("+aiomysql", "+pymysql"),
    echo=False,
    future=True
)
SyncSession = sessionmaker(sync_engine, expire_on_commit=False)


@shared_task(bind=True, max_retries=3, retry_backoff=2)
def record_access(self, short_code: str, ip: str = None, user_agent: str = None, referer: str = None):
    """
    记录访问日志（异步任务）
    
    流程：
    1. 调用link_service增加UV计数（同步版本）
    2. 创建访问日志记录到数据库
    
    Args:
        short_code: 短链接码
        ip: 用户IP
        user_agent: 用户代理
        referer: 来源页面
    
    Returns:
        None
    """
    try:
        link_service.increment_uv_sync(short_code, ip)
        
        with SyncSession() as session:
            log = LinkAccessLog(
                short_code=short_code,
                ip=ip,
                user_agent=user_agent,
                referer=referer,
                accessed_at=to_db_datetime(now())
            )
            session.add(log)
            session.commit()
        
    except Exception as e:
        self.retry(exc=e)


@shared_task(bind=True, max_retries=3, retry_backoff=5)
def batch_record_access(self, access_logs: list):
    """
    批量记录访问日志（异步任务）
    
    流程：
    1. 遍历访问日志列表
    2. 为每条日志增加UV计数（同步版本）
    3. 批量创建访问日志记录到数据库
    
    Args:
        access_logs: 访问日志列表
        
    Returns:
        None
    """
    try:
        with SyncSession() as session:
            for log_data in access_logs:
                log = LinkAccessLog(
                    short_code=log_data["short_code"],
                    ip=log_data.get("ip"),
                    user_agent=log_data.get("user_agent"),
                    referer=log_data.get("referer"),
                    accessed_at=to_db_datetime(now())
                )
                session.add(log)
                link_service.increment_uv_sync(log_data["short_code"], log_data.get("ip"))
            session.commit()
        
    except Exception as e:
        self.retry(exc=e)


@shared_task
def clean_expired_links():
    """
    清理过期短链接（定时任务，每小时执行）
    
    流程：
    1. 查询所有已过期的短链接
    2. 删除过期短链接
    3. 提交数据库事务
    
    Returns:
        None
    """
    try:
        with SyncSession() as session:
            current_time = to_db_datetime(now())
            result = session.execute(
                select(ShortLink).where(
                    ShortLink.expired_at.isnot(None),
                    ShortLink.expired_at < current_time
                )
            )
            expired_links = result.scalars().all()
            
            deleted_count = len(expired_links)
            for link in expired_links:
                session.delete(link)
            
            session.commit()
            print(f"Cleaned {deleted_count} expired links")
        
    except Exception as e:
        print(f"Failed to clean expired links: {e}")
