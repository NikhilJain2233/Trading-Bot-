import os
from math import isfinite
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(PROJECT_ROOT / ".env")

APCA_API_KEY_ID = os.getenv("APCA_API_KEY_ID")
APCA_API_SECRET_KEY = os.getenv("APCA_API_SECRET_KEY")
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    str(PROJECT_ROOT / "app.db"),
)
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "openrouter/auto")
try:
    OPENROUTER_TIMEOUT_SECONDS = float(
        os.getenv("OPENROUTER_TIMEOUT_SECONDS", "30")
    )
except ValueError as error:
    raise ValueError("OPENROUTER_TIMEOUT_SECONDS must be a positive number.") from error
if not isfinite(OPENROUTER_TIMEOUT_SECONDS) or OPENROUTER_TIMEOUT_SECONDS <= 0:
    raise ValueError("OPENROUTER_TIMEOUT_SECONDS must be greater than zero.")
OPENROUTER_HTTP_REFERER = os.getenv("OPENROUTER_HTTP_REFERER")
OPENROUTER_APP_TITLE = os.getenv("OPENROUTER_APP_TITLE")
