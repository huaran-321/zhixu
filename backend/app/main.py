from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.router import api_router
from app.core.config import settings
from app.db.init_db import init_models
from app.db.session import AsyncSessionLocal, dispose_engine
from app.services.vector_store import vector_store

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)


class _HealthProbeLogFilter(logging.Filter):
    """屏蔽 IDE / 预览服务对 /health 的轮询日志，避免控制台被 404 刷屏。"""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3:
            path = str(args[2]).split("?", 1)[0]
            if path in {"/health", "/healthz"}:
                return False
        return True


logging.getLogger("uvicorn.access").addFilter(_HealthProbeLogFilter())
logger = logging.getLogger("zhixu")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("正在初始化 %s ...", settings.app_name)
    await init_models()
    try:
        await vector_store.ensure_collections()
        logger.info("Qdrant 连接正常")
    except Exception as exc:  # noqa: BLE001
        logger.error("Qdrant 初始化失败（上传与检索将降级）：%s", exc)
    yield
    await vector_store.close()
    await dispose_engine()
    logger.info("服务已停止")


app = FastAPI(
    title="知序 ZhiXu API",
    description="个人学习助理：自主规划 + RAG 知识库 + 长短记忆",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api")


@app.get("/api/health", tags=["系统"])
async def health() -> dict:
    db_ok = True
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        db_ok = False

    return {
        "status": "ok" if db_ok else "degraded",
        "database": db_ok,
        "qdrant": await vector_store.health(),
        "llm_key": bool(settings.deepseek_api_key),
        "embedding_key": bool(settings.siliconflow_api_key),
        "embedding_model": settings.embedding_model,
        "embedding_dim": settings.embedding_dim,
    }


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("未处理异常 %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "服务器内部错误，请查看后端日志"},
    )


@app.get("/health", include_in_schema=False)
async def health_probe() -> dict:
    """轻量健康探针：供 IDE / 浏览器预览服务轮询，不访问数据库与向量库。"""
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
async def index() -> dict:
    return {"name": settings.app_name, "docs": "/docs"}
