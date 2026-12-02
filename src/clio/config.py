from decimal import Decimal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    bot_token: SecretStr
    database_url: str
    redis_url: str
    pallas_api_key: SecretStr | None = None
    pallas_stock_field: str | None = None
    markup_usd: Decimal = Field(default=Decimal("2.00"), ge=0)
    usd_rub_rate: Decimal | None = Field(default=None, gt=0)
    support_username: str | None = None
