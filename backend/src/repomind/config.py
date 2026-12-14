from typing import Literal

from pydantic import Field, HttpUrl, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RM_", hide_input_in_errors=True)

    db_host: str = Field(default="db", pattern=r"^[a-zA-Z0-9.-]+$")
    db_port: int = Field(default=5432, ge=1, le=65535)
    db_user: Literal["repomind_app", "repomind_migrator"] = "repomind_app"
    db_password: SecretStr = Field(min_length=24, max_length=128)

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.db_user,
            password=self.db_password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database="repomind",
        )


class Settings(DatabaseSettings):
    ai_seconds: int = Field(105, ge=5, le=155)
    ai_tools: int = Field(8, ge=1, le=10)
    ai_timeout: int = Field(35, ge=1, le=38)
    external_url: HttpUrl | None = None
    external_model: str = Field("", max_length=100)
    external_key: SecretStr | None = None
    external_repositories: list[str] = Field(default_factory=list)
    embed_batch: int = Field(8, ge=1, le=32)
    embed_tokens: int = Field(256, ge=32, le=256)
    embed_timeout: int = Field(12, ge=1, le=25)
    search_chunks: int = Field(5000, ge=1, le=10000)
    search_query: int = Field(2000, ge=1, le=2000)
    search_context: int = Field(24576, ge=1024, le=65536)
    search_candidates: int = Field(50, ge=1, le=150)
    search_neighbors: int = Field(20, ge=0, le=80)
    search_rrf: int = Field(60, ge=1, le=200)
    search_seconds: int = Field(165, ge=5, le=600)
    parse_bytes: int = Field(default=262144, ge=1024, le=524288)
    parse_ms: int = Field(default=1500, ge=50, le=5000)
    syntax_nodes: int = Field(default=40000, ge=50, le=100000)
    syntax_depth: int = Field(default=128, ge=8, le=256)
    symbols_per_file: int = Field(default=300, ge=1, le=500)
    chunk_bytes: int = Field(default=2048, ge=128, le=8192)
    chunks_per_file: int = Field(default=256, ge=1, le=512)
    analysis_edges: int = Field(default=12000, ge=10, le=20000)
    graph_depth: int = Field(default=5, ge=1, le=8)
    graph_limit: int = Field(default=80, ge=2, le=150)
    # Local IDs are registered separately. A mount alone never grants ingestion.
    local_grants: dict[str, list[str]] = Field(default_factory=dict)
    acquisition_bytes: int = Field(default=32 << 20, ge=1024, le=128 << 20)
    max_entries: int = Field(default=5000, ge=1, le=10000)
    max_file_bytes: int = Field(default=512 << 10, ge=1, le=1 << 20)
    source_bytes: int = Field(default=8 << 20, ge=1, le=16 << 20)
    response_bytes: int = Field(default=128 << 10, ge=8192, le=1 << 20)
    max_depth: int = Field(default=32, ge=1, le=40)
    ingestion_seconds: int = Field(default=180, ge=10, le=600)
    network_seconds: int = Field(default=10, ge=1, le=20)
    github_requests: int = Field(default=55, ge=1, le=200)
    ingestion_retries: int = Field(default=2, ge=0, le=3)
    source_excludes: list[str] = Field(default_factory=list)
    relay_enabled: bool = False
    web_origin: HttpUrl = Field(default=HttpUrl("https://localhost"))
    allow_registration: bool = False
    session_seconds: int = Field(default=28800, ge=60, le=86400)
    local_sources: list[str] = Field(default_factory=list)
    repository_limit: int = Field(default=50, ge=1, le=1000)

    @field_validator("web_origin")
    @classmethod
    def safe_origin(cls, url: HttpUrl) -> HttpUrl:
        cls.exact_origins([url])
        if url.scheme != "https" and url.host not in ("127.0.0.1", "localhost"):
            raise ValueError("HTTP is restricted to loopback development")
        return url

    @property
    def cookie_name(self) -> str:
        return (
            "__Host-repomind" if self.web_origin.scheme == "https" else "repomind_local"
        )

    redis_host: str = Field(default="redis", pattern=r"^[a-zA-Z0-9.-]+$")
    redis_port: int = Field(default=6379, ge=1, le=65535)
    redis_password: SecretStr = Field(min_length=24, max_length=128)
    worker_concurrency: int = Field(default=1, ge=1, le=8)
    cors_origins: list[HttpUrl] = Field(default_factory=list)

    @field_validator("cors_origins")
    @classmethod
    def exact_origins(cls, origins: list[HttpUrl]) -> list[HttpUrl]:
        for url in origins:
            if (
                url.username
                or url.password
                or url.path != "/"
                or url.query
                or url.fragment
                or "*" in str(url)
            ):
                raise ValueError("CORS requires exact HTTP origins")
        return origins

    @property
    def broker_url(self) -> str:
        from urllib.parse import quote

        password = quote(self.redis_password.get_secret_value(), safe="")
        return f"redis://:{password}@{self.redis_host}:{self.redis_port}/0"
