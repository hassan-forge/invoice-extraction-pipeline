from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_path: str = "var/invoices.db"
    upload_dir: str = "var/uploads"
    max_upload_mb: int = 10
    max_pages: int = 20

    # "fake" parses the sample layout with regex, offline. "openai" uses structured outputs.
    llm_provider: str = "fake"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"

    # An invoice with no issues at all is approved without a person. Turn off to review all.
    auto_approve: bool = True
    # How far subtotal + tax may drift from the total before it is flagged (rounding).
    amount_tolerance: float = 0.02
    allowed_currencies: list[str] = ["USD", "EUR", "GBP", "CAD", "AUD", "AED", "PKR"]
    # How to read 03/04/2026 when an invoice uses slashes. Day first is the norm outside the US.
    slash_date_order: Literal["DMY", "MDY"] = "DMY"

    # Approved invoices are posted here (your accounting system, n8n, Zapier). Empty = stored only.
    export_webhook_url: str | None = None
    dry_run: bool = True

    # Folder of sample invoices the dashboard can load with one click. Empty to turn it off.
    samples_dir: str = "../samples"

    api_token: str = ""
    cors_origins: list[str] = ["http://localhost:3000"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
