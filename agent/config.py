import os
from pathlib import Path
from datetime import date

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent

load_dotenv(ROOT_DIR / ".env")

SHOP_DIR = ROOT_DIR / "shop"
DB_PATH = SHOP_DIR / "shop.db"
SQL_PATH = SHOP_DIR / "shop.sql"
RULES_PATH = SHOP_DIR / "rules.md"
COURSES_PATH = SHOP_DIR / "courses.md"

ARTIFACTS_DIR = ROOT_DIR / "artifacts"

BASE_URL = os.getenv("OPENAI_BASE_URL")
API_KEY = os.getenv("OPENAI_API_KEY")
MODEL = os.getenv("OPENAI_MODEL")

CURRENT_DATE = date(2026, 12, 15)
REFUND_PAYMENT_THRESHOLD = date(2026, 12, 1)
REFUND_PROGRESS_THRESHOLD = 30
CERTIFICATE_PROGRESS_THRESHOLD = 80

MAX_STEPS = 8
MAX_TOTAL_TOKENS = 16000
MAX_OUTPUT_TOKENS = 2048
REQUEST_TIMEOUT = 120