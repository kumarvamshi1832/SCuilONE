import os
import sys

from dotenv import load_dotenv
from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

load_dotenv()


def portal_or_ip_key(request: Request) -> str:
    """Rate-limit per authenticated portal user when known, otherwise per client IP."""
    portal_user_id = getattr(request.state, "portal_user_id", None)
    if portal_user_id:
        return f"portal:{portal_user_id}"
    return get_remote_address(request)


if "pytest" in sys.modules:
    storage_uri = "memory://"
else:
    storage_uri = os.getenv("RATE_LIMIT_STORAGE_URI", "memory://")

limiter = Limiter(
    key_func=portal_or_ip_key,
    storage_uri=storage_uri,
    headers_enabled=True,
    in_memory_fallback_enabled=True,
)