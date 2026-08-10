from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    # API configuration
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    ENVIRONMENT: str = "development"
    
    # Required keys (empty by default to be set in environment)
    ETHERSCAN_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    DATABASE_URL: str = "postgresql://postgres:password123@localhost:5432/onchain_forensics"

    # Pydantic Configuration
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()
