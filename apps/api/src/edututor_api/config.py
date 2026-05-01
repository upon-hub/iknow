from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = "local"
    log_level: str = "INFO"

    ollama_api_key: str | None = None
    ollama_host: str = "https://ollama.com"

    database_url: str | None = None
    redis_url: str | None = None

    langfuse_host: str = "https://cloud.langfuse.com"
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None

    api_port: int = 8030
    web_port: int = 3030

    cors_origins: list[str] = [
        "http://localhost:3030",
        "https://*.vercel.app",
    ]


settings = Settings()
