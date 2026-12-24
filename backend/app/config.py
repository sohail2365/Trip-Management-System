from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    DATABASE_URL: str
    JWT_SECRET: str = "change-me-in-production"
    APP_NAME: str = "TMS Backend"
    
    # Superadmin — comma-separated emails, inko tenant_id=None allow
    SUPERADMIN_EMAILS: str = ""
    
    # Allow public self-registration of new tenants
    ALLOW_SIGNUP: bool = True

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

settings = Settings()