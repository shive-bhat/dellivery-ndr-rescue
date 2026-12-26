"""All configuration comes from environment variables (see .env.example)."""
import os
from app import clock


def _env(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


def tms_base_url() -> str:
    return _env("TMS_BASE_URL", "https://d2fx6o52qv8n2b.cloudfront.net").rstrip("/")


def tms_api_key() -> str:
    return _env("TMS_API_KEY")


def poll_seconds() -> int:
    return int(_env("POLL_SECONDS", "60") or 0)


def anthropic_key() -> str:
    return _env("ANTHROPIC_API_KEY")


def llm_model() -> str:
    return _env("LLM_MODEL", "claude-haiku-5-5")


def price_in() -> float:
    return float(_env("LLM_PRICE_IN_PER_MTOK", "1.0"))


def price_out() -> float:
    return float(_env("LLM_PRICE_OUT_PER_MTOK", "5.0"))


def usd_inr() -> float:
    return float(_env("USD_INR", "85"))


def db_path() -> str:
    return _env("DB_PATH", "./data/app.db")


def eval_hooks_enabled() -> bool:
    return _env("ENABLE_EVAL_HOOKS", "0") == "1"


def console_creds() -> tuple[str, str]:
    # No default password: an empty value means "generate one at startup and print it once".
    return _env("CONSOLE_USER", "ops"), _env("CONSOLE_PASSWORD", "")


def webhook_secret() -> str:
    return _env("WEBHOOK_SECRET")


def reminder_minutes() -> float:
    return float(_env("REMINDER_MINUTES", "30"))


def msg_cost_inr() -> float:
    """Assumed cost of one outbound customer message. WhatsApp Business conversations are not free; the brief's target is under Rs 10 per rescue."""
    return float(_env("MSG_COST_INR", "0.80"))


def poll_batch() -> int:
    return int(_env("POLL_BATCH", "50"))


def auto_max_open() -> int:
    """Most unanswered auto-started conversations at any moment. Contacting a whole backlog at once is not what the brief asks for."""
    return int(_env("AUTO_MAX_OPEN", "25"))


def judge_creds() -> tuple[str, str]:
    """Optional read-only login for reviewers. Blank password = no judge login."""
    return _env("JUDGE_USER", "judge"), _env("JUDGE_PASSWORD", "")


# ---- optional outbound voice call (Twilio); all four must be set to turn it on
def twilio_sid() -> str:
    return _env("TWILIO_ACCOUNT_SID")


def twilio_token() -> str:
    return _env("TWILIO_AUTH_TOKEN")


def twilio_from() -> str:
    return _env("TWILIO_FROM")


def public_base_url() -> str:
    return _env("PUBLIC_BASE_URL").rstrip("/")
