"""FastAPI dependencies for request-scoped database sessions."""

from __future__ import annotations

from collections.abc import Generator
from typing import cast

from fastapi import Request
from sqlalchemy.orm import Session

from jobapp.app_context import AppContext


def app_context(request: Request) -> AppContext:
    return cast(AppContext, request.app.state.ctx)


def db_session(request: Request) -> Generator[Session, None, None]:
    ctx: AppContext = request.app.state.ctx
    with ctx.db.session() as session:
        yield session
