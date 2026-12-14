# app/config.py

import os
from dataclasses import dataclass

from dotenv import load_dotenv

# Load environment variables from .env
load_dotenv()


@dataclass
class Settings:
    APP_NAME: str
    DATABASE_URL: str
    SECRET_KEY: str
    ACCESS_TOKEN_MINUTES: int
    ADMISSION_YEAR: int


def load_settings() -> Settings:
    secret_key = os.getenv("SECRET_KEY", "")

    # Validate SECRET_KEY
    if len(secret_key) < 32:
        raise ValueError(
            "CONFIGURATION ERROR: SECRET_KEY must contain at least "
            "32 characters. Please update your .env file."
        )

    try:
        access_token_minutes = int(
            os.getenv("ACCESS_TOKEN_MINUTES", "30")
        )
        admission_year = int(
            os.getenv("ADMISSION_YEAR", "2026")
        )
    except ValueError as error:
        raise ValueError(
            "CONFIGURATION ERROR: ACCESS_TOKEN_MINUTES and "
            "ADMISSION_YEAR must be valid integers."
        ) from error

    return Settings(
        APP_NAME=os.getenv(
            "APP_NAME", "GIST Student Management System"
        ),
        DATABASE_URL=os.getenv(
            "DATABASE_URL", "sqlite:///./sms.db"
        ),
        SECRET_KEY=secret_key,
        ACCESS_TOKEN_MINUTES=access_token_minutes,
        ADMISSION_YEAR=admission_year,
    )


# Global settings object
settings = load_settings()