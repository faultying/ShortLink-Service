from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional
from app.utils.timezone import from_db_datetime, SH_TZ

def normalize_url(url: str) -> str:
    """
    规范化URL，确保带有协议前缀
    
    如果URL没有协议前缀，默认添加https://
    
    Args:
        url: 用户输入的URL
        
    Returns:
        str: 规范化后的URL
    """
    url = url.strip()
    if not url.lower().startswith(('http://', 'https://')):
        return f"https://{url}"
    return url

class ShortLinkCreate(BaseModel):
    long_url: str
    user_id: Optional[int] = None
    expired_at: Optional[datetime] = None

    model_config = {
        "json_schema_extra": {
            "example": {
                "long_url": "https://example.com/very/long/url",
                "expired_at": "2026-12-31T23:59:59"
            }
        }
    }

class ShortLinkResponse(BaseModel):
    id: int
    short_code: str
    long_url: str
    short_url: str
    user_id: Optional[int]
    created_at: datetime
    expired_at: Optional[datetime]

    @classmethod
    def from_orm(cls, obj, **kwargs):
        obj_dict = {k: v for k, v in obj.__dict__.items() if k != '_sa_instance_state'}
        if obj_dict.get('created_at'):
            obj_dict['created_at'] = from_db_datetime(obj_dict['created_at'])
        if obj_dict.get('expired_at'):
            obj_dict['expired_at'] = from_db_datetime(obj_dict['expired_at'])
        obj_dict.update(kwargs)
        return cls(**obj_dict)

class ShortLinkStats(BaseModel):
    short_code: str
    total_clicks: int
    uv_count: int
    created_at: Optional[datetime]

class AccessLogCreate(BaseModel):
    short_code: str
    ip: Optional[str]
    user_agent: Optional[str]
    referer: Optional[str]