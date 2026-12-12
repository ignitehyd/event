import os
from functools import lru_cache
from typing import List
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Centralized environment-driven configuration. Never hardcode secrets."""

    def __init__(self) -> None:
        environment = os.getenv("APP_ENV", "development").lower()
        if environment in ("prod", "production", "stage", "staging"):
            self.APP_ENV = "production"
        elif environment in ("dev", "development", "test", "testing"):
            self.APP_ENV = environment
        else:
            raise RuntimeError("APP_ENV must be development, test, staging, or production.")
        self.DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"

        self.SECRET_KEY: str = os.getenv("SECRET_KEY", "")
        self.TICKET_SECRET_KEY: str = os.getenv("TICKET_SECRET_KEY", "")
        self.OTP_SECRET_KEY: str = os.getenv("OTP_SECRET_KEY", "") or self.SECRET_KEY
        self.SEED_DEMO_DATA: bool = os.getenv("SEED_DEMO_DATA", "false").lower() == "true"

        # Database
        self.USE_SQLITE: bool = os.getenv("USE_SQLITE", "false").lower() == "true"
        self.DATABASE_URL: str = os.getenv("DATABASE_URL", "")
        if self.APP_ENV == "production" and self.USE_SQLITE:
            raise RuntimeError("USE_SQLITE=true is forbidden in production.")

        # Supabase Auth & Admin
        self.SUPABASE_URL: str = os.getenv("SUPABASE_URL", "").rstrip("/")
        self.SUPABASE_SECRET_KEY: str = os.getenv("SUPABASE_SECRET_KEY", "")
        self.SUPABASE_JWKS_URL: str = os.getenv(
            "SUPABASE_JWKS_URL",
            f"{self.SUPABASE_URL}/auth/v1/.well-known/jwks.json" if self.SUPABASE_URL else "",
        )
        self.SUPABASE_JWT_SECRET: str = os.getenv("SUPABASE_JWT_SECRET", "")

        # Razorpay
        self.RAZORPAY_KEY_ID: str = os.getenv("RAZORPAY_KEY_ID", "")
        self.RAZORPAY_KEY_SECRET: str = os.getenv("RAZORPAY_KEY_SECRET", "")
        self.RAZORPAY_WEBHOOK_SECRET: str = os.getenv("RAZORPAY_WEBHOOK_SECRET", "")
        self.RAZORPAY_SSL_VERIFY: bool = os.getenv("RAZORPAY_SSL_VERIFY", "true").lower() == "true"

        # Email / SMTP
        self.SMTP_HOST: str = os.getenv("SMTP_HOST", "smtp.gmail.com")
        self.SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
        self.SMTP_USERNAME: str = os.getenv("SMTP_USERNAME", "")
        self.SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "")
        self.SMTP_FROM_EMAIL: str = os.getenv("SMTP_FROM_EMAIL", self.SMTP_USERNAME)
        self.SMTP_FROM_NAME: str = os.getenv("SMTP_FROM_NAME", "IGNITE.HYD Tickets")
        self.EMAIL_OUTBOX_WORKER_SECRET: str = os.getenv("EMAIL_OUTBOX_WORKER_SECRET", "")

        # Dual-Domain & CORS
        self.APP_URL: str = os.getenv("APP_URL", "http://localhost:3000").rstrip("/")
        raw_domains = os.getenv(
            "PRIMARY_DOMAINS",
            "https://ignitehyd.in,https://www.ignitehyd.in,https://ignitehyd.com,https://www.ignitehyd.com",
        )
        self.PRIMARY_DOMAINS: List[str] = [d.strip().rstrip("/") for d in raw_domains.split(",") if d.strip()]

        raw_origins = os.getenv(
            "ALLOWED_ORIGINS",
            f"{self.APP_URL},{','.join(self.PRIMARY_DOMAINS)}",
        )
        self.ALLOWED_ORIGINS: List[str] = list(
            dict.fromkeys([o.strip().rstrip("/") for o in raw_origins.split(",") if o.strip()])
        )

        if self.APP_ENV == "production":
            required = {
                "SECRET_KEY": self.SECRET_KEY,
                "TICKET_SECRET_KEY": self.TICKET_SECRET_KEY,
                "OTP_SECRET_KEY": os.getenv("OTP_SECRET_KEY", ""),
                "DATABASE_URL": self.DATABASE_URL,
                "SUPABASE_URL": self.SUPABASE_URL,
                "SUPABASE_SECRET_KEY": self.SUPABASE_SECRET_KEY,
                "RAZORPAY_KEY_ID": self.RAZORPAY_KEY_ID,
                "RAZORPAY_KEY_SECRET": self.RAZORPAY_KEY_SECRET,
                "RAZORPAY_WEBHOOK_SECRET": self.RAZORPAY_WEBHOOK_SECRET,
                "SMTP_USERNAME": self.SMTP_USERNAME,
                "SMTP_PASSWORD": self.SMTP_PASSWORD,
                "SMTP_FROM_EMAIL": self.SMTP_FROM_EMAIL,
            }
            missing = [key for key, value in required.items() if not value]
            if missing:
                raise RuntimeError(f"Missing production configuration: {', '.join(missing)}.")
            if self.DEBUG:
                raise RuntimeError("DEBUG=true is forbidden in production.")
            if not self.APP_URL.startswith("https://"):
                raise RuntimeError("APP_URL must use HTTPS in production.")
            if not self.DATABASE_URL.startswith(("postgresql://", "postgres://")):
                raise RuntimeError("DATABASE_URL must use PostgreSQL in production.")
            if not self.SUPABASE_URL.startswith("https://"):
                raise RuntimeError("SUPABASE_URL must use HTTPS in production.")
            if any(origin == "*" for origin in self.ALLOWED_ORIGINS):
                raise RuntimeError("Wildcard CORS origins are forbidden in production.")
            if any(not origin.startswith("https://") for origin in self.ALLOWED_ORIGINS):
                raise RuntimeError("All production CORS origins must use HTTPS.")
            if any(len(secret) < 32 for secret in (self.SECRET_KEY, self.TICKET_SECRET_KEY, self.OTP_SECRET_KEY)):
                raise RuntimeError("Production signing secrets must contain at least 32 characters.")
            if len({self.SECRET_KEY, self.TICKET_SECRET_KEY, self.OTP_SECRET_KEY}) != 3:
                raise RuntimeError("SECRET_KEY, TICKET_SECRET_KEY, and OTP_SECRET_KEY must be distinct.")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
