from decimal import Decimal
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    bot_token: SecretStr | None = None
    database_path: Path = Path("data/clio.sqlite3")
    pallas_api_key: SecretStr | None = None
    pallas_stock_field: str | None = None
    pallas_price_currency: str | None = None
    markup_usd: Decimal = Field(default=Decimal("2.00"), ge=0)
    usd_rub_rate: Decimal | None = Field(default=None, gt=0)
    support_username: str = "nund0n"
    admin_ids: list[int] = Field(default_factory=list)
    admin_password: SecretStr | None = None
    admin_bind: str = "127.0.0.1"
    admin_port: int = Field(default=8080, ge=1, le=65535)
