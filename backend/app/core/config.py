from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> 项目根目录
ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "知序 ZhiXu"
    app_env: str = "dev"
    secret_key: str = "change-me"
    access_token_expire_minutes: int = 60 * 24 * 7
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # PostgreSQL
    database_url: str = "postgresql+asyncpg://zhixu:zhixu_dev_2026@localhost:5433/zhixu"
    db_echo: bool = False

    # DeepSeek —— 主力推理模型
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    deepseek_model: str = "deepseek-chat"

    # 硅基流动 —— 向量模型 + 兜底模型
    siliconflow_api_key: str = ""
    siliconflow_base_url: str = "https://api.siliconflow.cn/v1"
    siliconflow_model: str = "Qwen/Qwen2.5-72B-Instruct"
    embedding_model: str = "BAAI/bge-m3"
    embedding_dim: int = 1024

    # Qdrant
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str | None = None
    qdrant_knowledge_collection: str = "zhixu_knowledge"
    qdrant_memory_collection: str = "zhixu_memories"

    # 业务
    upload_dir: str = str(ROOT_DIR / "backend" / "storage" / "uploads")
    max_upload_mb: int = 20
    chunk_size: int = 700
    chunk_overlap: int = 120
    agent_max_replans: int = 2
    tool_timeout_seconds: int = 60
    memory_recall_top_k: int = 4
    short_term_message_limit: int = 12

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def is_dev(self) -> bool:
        return self.app_env.lower() in {"dev", "development", "local"}


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
