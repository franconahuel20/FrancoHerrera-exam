from __future__ import annotations

from functools import cached_property

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # DB
    DATABASE_URL: str

    # CoinGecko (FREE / Demo)
    COINGECKO_BASE_URL: str = "https://api.coingecko.com/api/v3"
    COINGECKO_API_KEY: str = "CG-ec5vyXgT4pDKCLBQ1GPGFseb"
    COINGECKO_API_KEY_HEADER: str = "x-cg-demo-api-key"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @cached_property
    def cg_headers(self) -> dict[str, str]:
        """
        En FREE/Demo CoinGecko exige API Key en HEADER, no en querystring.
        """
        return {self.COINGECKO_API_KEY_HEADER: self.COINGECKO_API_KEY}


settings = Settings()
