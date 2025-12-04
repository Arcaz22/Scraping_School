import time, random
from src.config import RATE_MIN, RATE_MAX

def polite_sleep():
    time.sleep(random.uniform(RATE_MIN, RATE_MAX))
