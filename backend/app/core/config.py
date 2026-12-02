from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str = ""
    SECRET_KEY: str = "change-me"
    TOKEN_EXPIRE_HOURS: int = 24 * 7

    LLM_PROVIDER: str = "gemini"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-opus-5-5"
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"

    CORS_ORIGINS: str = "http://localhost:3000"
    MAX_UPLOAD_MB: int = 25
    QUERY_TIMEOUT_MS: int = 8000
    MAX_RESULT_ROWS: int = 1000
    MAX_SQL_ATTEMPTS: int = 3

    @property
    def sqlalchemy_url(self) -> str:
        # Neon gives "postgresql://..."; SQLAlchemy needs the psycopg 3 driver name.
        url = self.DATABASE_URL
        for prefix in ("postgresql://", "postgres://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
