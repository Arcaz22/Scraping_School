import os
from dotenv import load_dotenv
import logging

# Setup basic logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger("config")

# Log before loading .env file
logger.info("Environment before loading .env file:")
logger.info(f"SERPAPI_KEY exists: {'SERPAPI_KEY' in os.environ}")
logger.info(f"USER_AGENT exists: {'USER_AGENT' in os.environ}")

# Load .env file
logger.info("Loading .env file...")
load_dotenv()

# Log after loading .env file
logger.info("Environment after loading .env file:")
logger.info(f"SERPAPI_KEY exists: {'SERPAPI_KEY' in os.environ}")
logger.info(f"USER_AGENT exists: {'USER_AGENT' in os.environ}")

BASE_URL = "https://referensi.data.kemendikdasmen.go.id/pendidikan/dikdas"

USER_AGENT = os.getenv(
    "USER_AGENT",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0"
)
logger.info(f"USER_AGENT value: {USER_AGENT}")

RATE_MIN = float(os.getenv("RATE_MIN", "0.7"))
logger.info(f"RATE_MIN value: {RATE_MIN}")

RATE_MAX = float(os.getenv("RATE_MAX", "1.6"))
logger.info(f"RATE_MAX value: {RATE_MAX}")

SERPAPI_KEY = os.getenv("SERPAPI_KEY", "")
# Don't log the full API key for security reasons
logger.info(f"SERPAPI_KEY is set: {bool(SERPAPI_KEY)}")
logger.info(f"SERPAPI_KEY first 4 chars: {SERPAPI_KEY[:4] if SERPAPI_KEY else 'empty'}")

SERPAPI_BUDGET = int(os.getenv("SERPAPI_BUDGET", "1"))
logger.info(f"SERPAPI_BUDGET value: {SERPAPI_BUDGET}")

HEADERS = {"User-Agent": USER_AGENT}
