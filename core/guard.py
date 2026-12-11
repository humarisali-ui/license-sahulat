"""Secrets, rate limiting and masked logging."""
import hashlib
import hmac
import os
import threading
import time
from collections import defaultdict, deque
from datetime import datetime

from dotenv import load_dotenv

from .safety import mask_pii

load_dotenv()  # reads .env locally (never committed); on the cloud use the Secrets panel

LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")


def get_secret(name: str, default: str = "") -> str:
    """Streamlit secrets first (cloud), then environment / .env (local)."""
    try:
        import streamlit as st
        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:
        pass
    return os.getenv(name, default)


def check_password(given: str, real: str) -> bool:
    return bool(real) and hmac.compare_digest(given.encode(), real.encode())  # constant-time compare


class RateLimiter:
    """Sliding window: at most `limit` messages per `window` seconds per user."""

    def __init__(self, limit: int = 10, window: int = 60):
        self.limit, self.window = limit, window
        self.hits = defaultdict(deque)
        self.lock = threading.Lock()

    def allow(self, user_key: str):
        now = time.time()
        with self.lock:
            q = self.hits[user_key]
            while q and now - q[0] > self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False, int(self.window - (now - q[0])) + 1
            q.append(now)
            return True, 0


def user_hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()[:10]  # never log raw IPs


def log_event(user_key: str, query: str, kind: str, source_id: str = "", confidence=None):
    """Append one line to logs/chat.log. CNIC/phone/email are masked BEFORE writing."""
    os.makedirs(LOG_DIR, exist_ok=True)
    q = mask_pii(query).replace("\n", " ")[:500]
    conf = "" if confidence is None else f"{confidence:.3f}"
    line = f"{datetime.now().isoformat(timespec='seconds')}\t{user_hash(user_key)}\t{kind}\t{source_id}\t{conf}\t{q}\n"
    with open(os.path.join(LOG_DIR, "chat.log"), "a", encoding="utf-8") as f:
        f.write(line)
