"""Synthetic rate-limit target. No lifespan, database, or external provider."""

from backend.app.middleware.rate_limit import RateLimitMiddleware
from backend.app.middleware.security import SecurityHeadersMiddleware
from fastapi import FastAPI

app = FastAPI()
app.add_middleware(
    RateLimitMiddleware,
    trusted_proxies=frozenset({"172.30.80.10"}),
    requests_per_minute=1,
    burst=1,
    auth_requests_per_minute=1,
    auth_burst=1,
)
app.add_middleware(SecurityHeadersMiddleware, enable_hsts=False)


@app.get("/auth/login")
@app.get("/probe")
def probe():
    return {"synthetic": True}


@app.get("/health/live")
def health():
    return {"status": "ok"}
