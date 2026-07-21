from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from contextlib import asynccontextmanager
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)

from app.api import shorten_router, redirect_router, auth_router
from app.models.link import init_db, async_session, ShortLink
from app.services import link_service
from app.core.config import settings

print("====== 代码已更新，正在运行 ======")

limiter = Limiter(key_func=get_remote_address)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI生命周期管理器
    
    启动时执行：
    1. 初始化数据库连接并创建表
    2. 初始化Redis连接
    3. 重建布隆过滤器（从数据库加载所有短码）
    
    Args:
        app: FastAPI应用实例
    
    Yields:
        None
    """
    logger.info("[lifespan] Starting application...")
    await init_db()
    await link_service.init_redis()
    await rebuild_bloom_filter()
    logger.info("[lifespan] Application started successfully")
    yield

async def rebuild_bloom_filter():
    """
    重建布隆过滤器
    
    流程：
    1. 从数据库查询所有短码
    2. 将短码添加到内存布隆过滤器
    3. 记录日志
    
    Returns:
        None
    """
    logger.info("[rebuild_bloom_filter] Starting bloom filter rebuild")
    
    try:
        async with async_session() as session:
            result = await session.execute(
                ShortLink.__table__.select().with_only_columns(ShortLink.short_code)
            )
            short_codes = [row[0] for row in result.all()]
            logger.info(f"[rebuild_bloom_filter] Found {len(short_codes)} short codes in database")
            
            for code in short_codes:
                await link_service.bloom_filter.add(code)
            
            logger.info("[rebuild_bloom_filter] Bloom filter rebuilt successfully")
    except Exception as e:
        logger.error(f"[rebuild_bloom_filter] Failed: {e}")

app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc"
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)



@app.get("/")
def root():
    """
    根路由
    
    返回欢迎信息和文档链接
    
    Returns:
        dict: 欢迎信息
    """
    return {
        "message": "Welcome to ShortLink Service",
        "docs": "/docs"
    }

@app.get("/test")
async def test():
    """
    测试路由
    
    返回简单测试消息，用于验证服务是否正常运行
    
    Returns:
        dict: 测试消息
    """
    logger.info("[test] Test endpoint called")
    return {"msg": "hello"}

@app.get("/health")
def health_check():
    """
    健康检查
    
    用于健康检查，返回服务状态
    
    Returns:
        dict: 健康状态
    """
    return {"status": "healthy"}

shorten_router.limiter = limiter
redirect_router.limiter = limiter

app.include_router(auth_router, prefix="/api", tags=["auth"])
app.include_router(shorten_router)
app.include_router(redirect_router)

from fastapi.responses import JSONResponse

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """
    全局异常处理器
    
    捕获所有未处理异常，记录日志并返回统一错误响应
    
    Args:
        request: FastAPI请求对象
        exc: 异常对象
    
    Returns:
        JSONResponse: 错误响应
    """
    logger.error(f"[global_exception] {exc}", exc_info=True)
    
    return JSONResponse(
        status_code=500,
        content={"message": "服务器内部错误", "detail": str(exc)},
    )

if __name__ == "__main__":
    """
    应用入口
    
    直接运行此文件时启动uvicorn服务器
    
    Returns:
        None
    """
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.APP_HOST,
        port=settings.APP_PORT,
        reload=True
    )