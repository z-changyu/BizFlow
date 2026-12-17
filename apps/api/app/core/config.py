from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[4]
ENV_FILE = REPO_ROOT / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ENV_FILE, ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "local"
    app_mode: str = "LIVE"
    app_base_url: str = "http://localhost:3000"
    api_base_url: str = "http://localhost:8000"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://bizflow:bizflow_dev_pw@127.0.0.1:5432/bizflow"
    redis_url: str = "redis://127.0.0.1:6379/0"

    session_cookie_name: str = "bizflow_session"
    session_secret: str = "change-me-session-secret"
    session_cookie_secure: bool = False
    session_cookie_samesite: str = "lax"
    session_ttl_seconds: int = 604800
    csrf_secret: str = "change-me-csrf-secret"
    csrf_header_name: str = "X-CSRF-Token"

    llm_provider: str = "openai_compatible"
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_supports_json_schema: bool = False
    llm_supports_json_object: bool = True
    llm_supports_tool_calling: bool = False
    llm_max_retries: int = 2
    llm_timeout_seconds: int = 120
    llm_input_price_per_million: Decimal | None = None
    llm_output_price_per_million: Decimal | None = None
    llm_cached_input_price_per_million: Decimal | None = None
    llm_cost_currency: str = "CNY"
    agent_max_context_chars: int = 30000
    agent_max_tool_rounds: int = 3
    agent_max_tool_calls_per_round: int = 4
    review_idempotency_ttl_seconds: int = 604800

    arq_parse_queue: str = "parse"
    arq_agent_queue: str = "agent"
    arq_notify_queue: str = "notify"
    parse_max_jobs: int = 1
    agent_max_jobs: int = 2
    notify_max_jobs: int = 5

    upload_max_bytes: int = 26214400
    upload_max_files_per_visit: int = 10
    pdf_max_pages: int = 80
    pdf_text_min_chars_per_page: int = 40
    ocr_page_timeout_seconds: int = 60
    parse_max_memory_mb: int = 0
    ocr_model_dir: str = "./models/rapidocr"
    object_storage_mode: str = "local"
    object_storage_root: str = "./uploads"
    s3_endpoint_url: str = "http://127.0.0.1:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_bucket: str = "bizflow"
    s3_region: str = "us-east-1"

    extraction_confidence_threshold_default: float = 0.80
    extraction_confidence_threshold_customer: float = 0.90
    extraction_confidence_threshold_amount: float = 0.90
    extraction_confidence_threshold_date: float = 0.85
    extraction_confidence_threshold_stage: float = 0.85
    confidence_policy_version: str = "v1"
    extraction_auto_approve_enabled: bool = False
    visit_progress_window_days: int = 14
    visit_stale_days: int = 30
    notify_webhook_url: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True

    fixture_dir: str = "./fixtures"
    fixture_default_id: str = "visit_basic_v1"
    demo_database_reset_enabled: bool = True

    @model_validator(mode="after")
    def _production_safety(self):
        if self.app_env.lower() == "production":
            if self.session_secret.startswith("change-me"):
                raise ValueError("production 必须设置 SESSION_SECRET")
            if self.csrf_secret.startswith("change-me"):
                raise ValueError("production 必须设置 CSRF_SECRET")
            if not self.session_cookie_secure:
                raise ValueError("production 必须设置 SESSION_COOKIE_SECURE=true")
        return self

    @property
    def is_fixture_mode(self) -> bool:
        return self.app_mode.upper() == "FIXTURE"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
