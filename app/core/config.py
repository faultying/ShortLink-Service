from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    APP_NAME: str = "ShortLink Service"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000

    DATABASE_URL: str = "mysql+aiomysql://root:faultying@localhost:13306/fastapi_db"
    DB_POOL_SIZE: int = 20
    DB_MAX_OVERFLOW: int = 30
    DB_POOL_RECYCLE: int = 3600
    DB_POOL_TIMEOUT: int = 30

    REDIS_URL: str = "redis://:faultying@localhost:6379/0"
    REDIS_CACHE_TTL: int = 3600
    REDIS_POOL_SIZE: int = 50
    REDIS_MAX_CONNECTIONS: int = 100

    SNOWFLAKE_WORKER_ID: int = 1
    SNOWFLAKE_DATACENTER_ID: int = 1

    SHORT_CODE_LENGTH: int = 6
    SHORT_CODE_ALPHABET: str = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"

    SECRET_KEY: str = "a7f3d9e2c4b8a1f6d3e8c2b7a4d9f1e3c7b2a5d8f4c1e7b3a6d9f2c4e8b1a3"
    RATE_LIMIT_CREATE: str = "30/minute"
    RATE_LIMIT_REDIRECT: str = "300/minute"

    class Config:
        env_file = ".env"

settings = Settings()
