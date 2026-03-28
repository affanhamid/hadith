from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://hadith:hadith@localhost:5432/hadith"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3-flash-preview"
    gemini_batch_size: int = 60
    gemini_rate_limit_delay: float = 0.3

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
