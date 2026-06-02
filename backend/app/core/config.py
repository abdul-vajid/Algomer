"""Backend configuration.

Loads settings from the environment (.env). Distinguishes the two Supabase
keys by their role: the PUBLISHABLE key is for client-side/RLS-bound access,
the SECRET key is backend-only and bypasses RLS — so it must never reach the
browser. Live trading is gated behind an explicit flag that defaults to OFF.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # URL + publishable key are browser-safe, so the Next.js `NEXT_PUBLIC_`
    # names are accepted (one shared .env). The secret key must stay unprefixed.
    supabase_url: str = Field(
        ..., validation_alias=AliasChoices("SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_URL")
    )
    supabase_publishable_key: str = Field(
        ...,
        validation_alias=AliasChoices(
            "SUPABASE_PUBLISHABLE_KEY", "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY"
        ),
    )
    supabase_secret_key: str = Field(..., alias="SUPABASE_SECRET_KEY")
    database_url: str = Field(..., alias="DATABASE_URL")

    binance_base_url: str = Field("https://api.binance.com", alias="BINANCE_BASE_URL")

    # Hard safety gate. No order-placement code path runs while this is False.
    enable_live_trading: bool = Field(False, alias="ENABLE_LIVE_TRADING")

    def assert_keys_are_new_format(self) -> None:
        """Fail fast if someone wires up legacy anon/service_role JWT keys."""
        if not self.supabase_publishable_key.startswith("sb_publishable_"):
            raise ValueError(
                "SUPABASE_PUBLISHABLE_KEY must be a new-format key "
                "(sb_publishable_…). Legacy `anon` keys are not supported."
            )
        if not self.supabase_secret_key.startswith("sb_secret_"):
            raise ValueError(
                "SUPABASE_SECRET_KEY must be a new-format key (sb_secret_…). "
                "Legacy `service_role` keys are not supported."
            )


@lru_cache
def get_settings() -> Settings:
    settings = Settings()  # type: ignore[call-arg]
    settings.assert_keys_are_new_format()
    return settings
