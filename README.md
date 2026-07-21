# ShortLink Service

基于 FastAPI 构建的高性能短链接服务，支持用户认证、短链接生成、访问统计和异步任务处理。

## ✨ 功能特性

- **用户认证**: JWT Token 认证机制，支持注册、登录
- **短链接生成**: 基于雪花算法生成唯一ID，Base62编码生成短码
- **三级缓存**: 布隆过滤器 + L1本地缓存 + Redis分布式缓存
- **访问统计**: 点击次数统计 + UV独立访客统计（基于Redis HyperLogLog）
- **异步任务**: Celery 异步记录访问日志
- **定时任务**: Celery Beat 定时清理过期短链接
- **速率限制**: 使用 slowapi 实现接口限流
- **性能测试**: Locust 压力测试脚本

## 🛠️ 技术栈

- **框架**: FastAPI 0.100+
- **数据库**: MySQL 8.0 (SQLAlchemy async)
- **缓存**: Redis 7.0+
- **认证**: JWT (python-jose)
- **密码加密**: passlib (pbkdf2_sha256)
- **限流**: slowapi
- **异步任务**: Celery 5.3+
- **性能测试**: Locust 2.0+

## 📋 环境要求

- Python 3.11+
- MySQL 8.0+
- Redis 7.0+

## 🚀 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置环境

复制 `.env.example` 为 `.env` 并修改配置：

```bash
cp .env.example .env
```

修改 `.env` 文件：

```
DATABASE_URL=mysql+aiomysql://root:your_password@localhost:3306/fastapi_db
REDIS_URL=redis://:your_password@localhost:6379/0
SECRET_KEY=your-secret-key-here
```

### 3. 启动服务

```bash
# 启动 FastAPI 服务
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# 启动 Celery Worker（异步任务处理）
celery -A app.tasks.celery_app worker --loglevel=info --pool=solo

# 启动 Celery Beat（定时任务）
celery -A app.tasks.celery_app beat --loglevel=info
```

### 4. 访问文档

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## 🔌 API 接口

### 认证接口

| 方法 | 路径 | 描述 |
|------|------|------|
| POST | /api/register | 用户注册 |
| POST | /api/login | 用户登录 |

### 短链接接口

| 方法 | 路径 | 描述 |
|------|------|------|
| POST | /api/shorten | 创建短链接 |
| GET | /api/stats/{short_code} | 获取短链接统计 |
| DELETE | /api/shorten/{short_code} | 删除短链接 |

### 重定向接口

| 方法 | 路径 | 描述 |
|------|------|------|
| GET | /{short_code} | 短链接重定向 |

### 健康检查

| 方法 | 路径 | 描述 |
|------|------|------|
| GET | /health | 健康检查 |

## 📁 项目结构

```
app/
├── api/              # 路由层
│   ├── auth.py       # 认证路由
│   ├── redirect.py   # 重定向路由
│   └── shorten.py    # 短链接路由
├── core/             # 核心配置
│   ├── config.py     # 配置管理
│   ├── security.py   # 安全相关
│   └── snowflake.py  # 雪花算法
├── models/           # 数据模型
│   └── link.py       # 数据库模型
├── schemas/          # Pydantic 模式
│   ├── auth.py       # 认证模式
│   └── link.py       # 短链接模式
├── services/         # 业务逻辑
│   └── link_service.py  # 短链接服务
├── tasks/            # 异步任务
│   ├── celery_app.py    # Celery配置
│   └── celery_tasks.py  # 任务定义
├── utils/            # 工具类
│   ├── bloom_filter.py  # 布隆过滤器
│   └── timezone.py      # 时区工具
└── main.py           # 应用入口
```

## 🐳 Docker 部署

```bash
# Redis
docker run -d --name shortlink-redis --restart always -p 6379:6379 \
  -v /path/to/redis/data:/data redis:7.0 redis-server \
  --appendonly yes --requirepass "your_password"

# MySQL
docker run -d --name shortlink-mysql --restart always -p 3306:3306 \
  -v /path/to/mysql/data:/var/lib/mysql \
  -e MYSQL_ROOT_PASSWORD=your_password -e MYSQL_DATABASE=fastapi_db mysql:8.0
```

## 📊 性能测试

```bash
# Web界面模式
locust -f locustfile.py --host=http://localhost:8000

# 无界面模式
locust -f locustfile.py --host=http://localhost:8000 --headless -u 100 -r 10 -t 10m
```

## 🔄 缓存策略

采用旁路缓存模式（Cache-Aside）：

1. **读操作**: 布隆过滤器 → L1缓存 → Redis缓存 → 数据库
2. **写操作**: 数据库 → 缓存更新
3. **缓存预热**: 应用启动时从数据库加载所有短码到布隆过滤器

## 📝 License

MIT License
