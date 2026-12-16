import logging

from app.db.base import Base
from app.db.session import engine

# 触发所有模型注册到 metadata
import app.models  # noqa: F401

logger = logging.getLogger(__name__)


async def init_models() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("数据库表结构已就绪")
