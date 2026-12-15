"""FastAPI REST application for civic-rag-assistant."""

from civic_rag.api.app import app, create_app
from civic_rag.api.dependencies import AppContainer, build_default_container

__all__ = ["AppContainer", "app", "build_default_container", "create_app"]
