from datetime import datetime, timezone, timedelta

SH_TZ = timezone(timedelta(hours=8))

def now() -> datetime:
    """
    获取当前时间（带上海时区）
    
    Returns:
        datetime: 当前上海时间
    """
    return datetime.now(SH_TZ)

def now_utc() -> datetime:
    """
    获取当前UTC时间
    
    Returns:
        datetime: 当前UTC时间
    """
    return datetime.now(timezone.utc)

def to_shanghai(dt: datetime) -> datetime:
    """
    转换为上海时间
    
    Args:
        dt: 任意时区的datetime
    
    Returns:
        datetime: 上海时间
    """
    if dt.tzinfo is None:
        return dt.replace(tzinfo=SH_TZ)
    return dt.astimezone(SH_TZ)

def to_utc(dt: datetime) -> datetime:
    """
    转换为UTC时间
    
    Args:
        dt: 任意时区的datetime
    
    Returns:
        datetime: UTC时间
    """
    if dt.tzinfo is None:
        return dt.replace(tzinfo=SH_TZ).astimezone(timezone.utc)
    return dt.astimezone(timezone.utc)

def is_expired(expired_at: datetime | None) -> bool:
    """
    判断是否过期（处理MySQL返回的naive datetime）
    
    MySQL的DATETIME不存储时区，读取时是naive datetime。
    假设数据库中存储的是上海时间（UTC+8），判断时转换为aware datetime。
    
    Args:
        expired_at: 过期时间（可能是naive datetime）
    
    Returns:
        bool: 是否已过期
    """
    if not expired_at:
        return False
    if expired_at.tzinfo is None:
        expired_at = expired_at.replace(tzinfo=SH_TZ)
    return expired_at < now()

def to_db_datetime(dt: datetime) -> datetime:
    """
    转换为适合数据库存储的datetime
    
    MySQL DATETIME不存储时区，这里返回naive datetime（上海时间值）
    
    Args:
        dt: 任意时区的datetime
    
    Returns:
        datetime: naive datetime（上海时间值）
    """
    if dt.tzinfo is None:
        return dt
    sh_time = dt.astimezone(SH_TZ)
    return sh_time.replace(tzinfo=None)

def from_db_datetime(dt: datetime) -> datetime:
    """
    从数据库读取的datetime转换为aware datetime
    
    MySQL返回的是naive datetime，假设是上海时间，添加时区信息
    
    Args:
        dt: naive datetime（上海时间值）
    
    Returns:
        datetime: aware datetime（上海时区）
    """
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=SH_TZ)
    return dt
