import requests
from tenacity import retry, stop_after_attempt, wait_exponential
from src.config import HEADERS

session = requests.Session()
session.headers.update(HEADERS)

@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8))
def fetch(url: str) -> str:
    r = session.get(url, timeout=30)
    r.raise_for_status()
    return r.text
