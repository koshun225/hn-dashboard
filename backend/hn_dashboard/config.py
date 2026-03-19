from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    sqlite_path: Path = Path("data/cache.db")
    duckdb_extension_dir: Path = Path(".duckdb_extensions")
    cors_origins: list[str] = ["http://localhost:3000"]
    duckdb_query_timeout_ms: int = 30000
    duckdb_http_timeout_ms: int = 30000
    batch_duckdb_http_timeout_ms: int = 120000
    hn_parquet_path: str = "hf://datasets/open-index/hacker-news/data/*/*.parquet"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v):
        if isinstance(v, str):
            parsed = [origin.strip() for origin in v.split(",")]
        else:
            parsed = v
        if "*" in parsed:
            raise ValueError("Wildcard '*' is not allowed in CORS_ORIGINS")
        return parsed

    model_config = {"env_prefix": "", "env_file": ".env"}


settings = Settings()
