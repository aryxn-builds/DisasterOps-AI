"""Vercel's FastAPI entry point for the private simulation API."""

from disasterops.hosting.api import create_app

app = create_app()
