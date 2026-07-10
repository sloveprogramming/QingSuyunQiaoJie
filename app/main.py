"""FastAPI 主应用"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.models.database import init_db
from app.routers import callback, analysis, dashboard

# 日志配置
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期"""
    logger.info("🚀 青速云 ↔ Dify 桥接服务启动中...")
    # 启动时初始化数据库
    await init_db()
    logger.info("✅ 数据库初始化完成")
    logger.info(f"📡 回调地址: POST /api/v1/callback")
    logger.info(f"📊 看板地址: GET /dashboard")
    yield
    logger.info("👋 服务关闭")


app = FastAPI(
    title="青速云 ↔ Dify 试卷分析桥接服务",
    description="接收青速云考试回调，调用 Dify 工作流进行试卷分析",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(callback.router)
app.include_router(analysis.router)
app.include_router(dashboard.router)


@app.get("/health")
async def health_check():
    """健康检查"""
    return {
        "status": "ok",
        "service": "qingsuyun-dify-bridge",
        "version": "1.0.0",
    }
