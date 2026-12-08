"""FastAPI host for the local React frontend."""

from __future__ import annotations

import socket
import threading
import webbrowser
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from sqlalchemy.exc import NoResultFound

from jobapp.api.routes import router
from jobapp.app_context import AppContext

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend_dist"


def find_free_port(start: int = 8080, end: int = 8099) -> int:
    for port in range(start, end + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise OSError(f"No free port between {start} and {end}. Use --port to choose one.")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    try:
        yield
    finally:
        app.state.ctx.db.dispose()


def create_app(ctx: AppContext) -> FastAPI:
    app = FastAPI(title="jobapp", docs_url=None, redoc_url=None, lifespan=lifespan)
    app.state.ctx = ctx
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type"],
    )
    app.include_router(router)

    @app.exception_handler(ValueError)
    async def value_error_handler(_: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(ValidationError)
    async def validation_error_handler(_: Request, exc: ValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "detail": [
                    {"loc": list(error["loc"]), "msg": error["msg"]} for error in exc.errors()
                ]
            },
        )

    @app.exception_handler(NoResultFound)
    async def no_result_handler(_: Request, exc: NoResultFound) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc) or "Resource not found."})

    if (FRONTEND_DIR / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=FRONTEND_DIR / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def frontend(path: str) -> FileResponse:
        if path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API route not found.")
        candidate = (FRONTEND_DIR / path).resolve()
        if (
            path
            and candidate.is_file()
            and FRONTEND_DIR.resolve() in candidate.parents
            and not path.startswith("api/")
        ):
            return FileResponse(candidate)
        index = FRONTEND_DIR / "index.html"
        if index.is_file():
            return FileResponse(index)
        raise HTTPException(
            status_code=503,
            detail="Frontend assets have not been built. Run `npm run build` in frontend/.",
        )

    return app


def run_ui(ctx: AppContext, *, port: int = 8080, native: bool = False, show: bool = True) -> None:
    url = f"http://127.0.0.1:{port}"
    print(
        f"\n  jobapp is running at {url}"
        + (" (demo data)" if ctx.demo else "")
        + f"\n  Data folder: {ctx.paths.root}"
        + "\n  Keep this window open while you use the app. Close it (or press Ctrl+C) to quit.\n",
        flush=True,
    )
    if native:
        print("  Native-window mode is not available with the React frontend; opening a browser.\n")
    if show:
        threading.Timer(0.8, webbrowser.open, args=(url,)).start()
    uvicorn.run(create_app(ctx), host="127.0.0.1", port=port, log_level="warning")
