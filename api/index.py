"""Vercel ASGI entrypoint for the STRATUM FastAPI backend."""

from api.main import app

__all__ = ["app"]
