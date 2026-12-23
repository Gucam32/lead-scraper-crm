from functools import lru_cache
from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional
import os


class Settings(BaseSettings):
    # Database
    database_url: str = Field(default="sqlite:///leads.db", alias="DATABASE_URL")

    # Google Maps
    google_maps_api_key: Optional[str] = Field(default=None, alias="GOOGLE_MAPS_API_KEY")

    # Apollo.io
    apollo_api_key: Optional[str] = Field(default=None, alias="APOLLO_API_KEY")
    apollo_base_url: str = "https://api.apollo.io/v1"

    # Hunter.io
    hunter_api_key: Optional[str] = Field(default=None, alias="HUNTER_API_KEY")
    hunter_base_url: str = "https://api.hunter.io/v2"

    # RapidAPI (LinkedIn, etc.)
    rapidapi_key: Optional[str] = Field(default=None, alias="RAPIDAPI_KEY")

    # CNPJ.ws
    cnpj_ws_token: Optional[str] = Field(default=None, alias="CNPJ_WS_TOKEN")
    cnpj_ws_base_url: str = "https://cnpj.ws/v1"

    # ReceitaWS
    receita_ws_token: Optional[str] = Field(default=None, alias="RECEITA_WS_TOKEN")
    receita_ws_base_url: str = "https://receitaws.com.br/v1"

    # Twilio
    twilio_account_sid: Optional[str] = Field(default=None, alias="TWILIO_ACCOUNT_SID")
    twilio_auth_token: Optional[str] = Field(default=None, alias="TWILIO_AUTH_TOKEN")
    twilio_phone_number: Optional[str] = Field(default=None, alias="TWILIO_PHONE_NUMBER")

    # Proxy
    proxy_url: Optional[str] = Field(default=None, alias="PROXY_URL")

    # General
    default_country: str = Field(default="BR", alias="DEFAULT_COUNTRY")
    default_language: str = Field(default="pt-BR", alias="DEFAULT_LANGUAGE")
    timezone: str = Field(default="America/Sao_Paulo", alias="TIMEZONE")
    max_retries: int = Field(default=3, alias="MAX_RETRIES")
    rate_limit_delay: float = Field(default=2.0, alias="RATE_LIMIT_DELAY")

    # Scraping
    scrape_timeout: int = 30
    scrape_max_pages: int = 5
    scrape_delay_min: float = 1.0
    scrape_delay_max: float = 3.0

    # CRM
    max_call_attempts: int = 3
    follow_up_days: int = 3
    voicemail_follow_up_days: int = 1

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()