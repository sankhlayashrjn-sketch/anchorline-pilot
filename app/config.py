"""Configuration: config.yaml + environment variables. Secrets come only from env (G2)."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# G1: the only broker endpoint this code will ever talk to.
ALPACA_PAPER_URL = "https://paper-api.alpaca.markets"
ALPACA_DATA_URL = "https://data.alpaca.markets"

# G24: hard bounds an emailed change can never leave. (min, max)
HARD_BOUNDS: dict[str, tuple[float, float]] = {
    "max_position_pct": (1.0, 10.0),
    "entry_position_pct": (0.5, 9.0),
    "min_entry_position_pct": (0.5, 9.0),
    "cash_floor_pct": (5.0, 100.0),
    "max_gross_exposure_pct": (0.0, 90.0),
    "max_open_positions": (0, 20),
    "stop_loss_pct": (1.0, 10.0),          # stop can never be removed
    "take_profit_pct": (1.0, 50.0),
    "max_hold_days": (1, 3),               # brief: every position sold within 3 trading days
    "planned_hold_days": (1, 3),
    "daily_drawdown_halt_pct": (0.5, 10.0),
    "min_combined_confidence": (0.2, 0.95),
    "max_new_trades_per_day": (0, 20),
    "anti_chase_pct": (1.0, 20.0),
    "min_price": (1.0, 1000.0),
    "min_avg_dollar_volume": (1_000_000, 10_000_000_000),
    "news_max_age_hours": (1, 72),
    "stop_cooldown_days": (0, 5),
}
LIST_RULES = {"excluded_tickers", "excluded_sectors", "allowed_sectors", "disabled_sources"}
TIME_RULES = {"no_entries_after_et", "no_entries_before_et"}
BOOL_RULES = {"trading_enabled"}
# What an instruction email may change (owner decision, 14 Dec 2026): trading thresholds, the entry window,
# which stocks/sectors may be traded, pausing trading, and the open positions themselves.
# Never the system design: news sources, AI model, schedules, reports, email settings, dashboard or code.
EMAIL_RULE_KEYS = set(HARD_BOUNDS) | TIME_RULES | BOOL_RULES | {"excluded_tickers", "excluded_sectors", "allowed_sectors"}
SECTORS = [
    "technology", "healthcare", "financials", "energy", "consumer_discretionary",
    "consumer_staples", "industrials", "materials", "utilities", "real_estate",
    "communication_services", "other",
]


@lru_cache
def load_yaml() -> dict:
    with open(ROOT / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def env(name: str, default: str | None = None) -> str | None:
    v = os.environ.get(name)
    return v if v not in (None, "") else default


class Settings:
    def __init__(self) -> None:
        cfg = load_yaml()
        self.cfg = cfg
        self.pilot = cfg["pilot"]
        self.default_rules = dict(cfg["rules"])
        self.schedule = cfg["schedule"]
        self.llm = cfg["llm"]
        self.costs = cfg["costs"]
        self.family = cfg["family"]
        self.database_url = env("DATABASE_URL", f"sqlite:///{ROOT / 'data' / 'anchorline.db'}")
        self.alpaca_key = env("ALPACA_API_KEY_ID")
        self.alpaca_secret = env("ALPACA_API_SECRET_KEY")
        self.alpaca_base_url = env("ALPACA_BASE_URL", ALPACA_PAPER_URL)
        self.gemini_key = env("GEMINI_API_KEY") or env("GOOGLE_API_KEY")
        self.llm_model = env("LLM_MODEL", self.llm["model"])
        self.llm_daily_cap = float(env("LLM_DAILY_CAP_USD", str(self.llm["daily_spend_cap_usd"])))
        self.smtp_host = env("SMTP_HOST", "smtp.gmail.com")
        self.smtp_port = int(env("SMTP_PORT", "465"))
        self.imap_host = env("IMAP_HOST", "imap.gmail.com")
        self.mail_user = env("MAIL_ADDRESS")
        self.mail_password = env("MAIL_APP_PASSWORD")
        # Outgoing mail is OFF unless explicitly switched on, and only to addresses listed here (comma-separated).
        self.mail_send_enabled = env("MAIL_SEND_ENABLED", "false").lower() == "true"
        self.mail_allowed_recipients = {a.strip().lower() for a in env("MAIL_ALLOWED_RECIPIENTS", "").split(",") if a.strip()}
        self.assessor_email = self.pilot["assessor_email"].lower()
        self.sec_user_agent = env("SEC_USER_AGENT", f"AnchorlinePilot research bot {self.mail_user or 'contact@example.com'}")
        self.trading_enabled_env = env("TRADING_ENABLED", "true").lower() == "true"
        self.dry_run = env("DRY_RUN", "false").lower() == "true"
        self.tick_token = env("TICK_TOKEN")  # shared secret for the external heartbeat
        self.admin_key = env("ADMIN_KEY")    # no longer used: Settings are open (owner decision)


@lru_cache
def settings() -> Settings:
    return Settings()
