from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    secret_key: str = "insecure-dev-key-change-me"
    database_url: str = "sqlite:///./cvbuilder.db"
    cors_origins: str = "http://localhost:5173"

    anthropic_api_key: str = ""

    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_id: str = ""
    stripe_success_url: str = "http://localhost:5173/premium/success"
    stripe_cancel_url: str = "http://localhost:5173/premium/cancel"

    google_play_package_name: str = ""
    google_service_account_json: str = ""

    # Free-tier limits — tune as you like
    free_max_cvs: int = 2
    free_max_letters: int = 2
    free_ai_calls_per_day: int = 5

    @property
    def cors_origin_list(self):
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
