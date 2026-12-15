"""Serve the built React app from the API process.

Used by the desktop app, which runs one local process. The Docker setup keeps using nginx for this job.
Only files inside the build folder are ever served; every other path falls back to index.html so that
client-side routes such as /datasets/3 survive a reload.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

# Same policy as frontend/nginx.conf. 'unsafe-eval' is required by Plotly; fonts come from Google Fonts when online.
APP_CSP = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
           "font-src 'self' https://fonts.gstatic.com data:; script-src 'self' 'unsafe-eval'; connect-src 'self'; "
           "frame-ancestors 'none'; base-uri 'self'")


def mount_frontend(app: FastAPI, dist: Path) -> None:
    dist = Path(dist).resolve()
    index = dist / "index.html"
    if not index.is_file():
        raise ValueError(f"DISKWISE_FRONTEND_DIST has no index.html ({dist}). Build the interface first: cd frontend && npm run build:app")
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")
    headers = {"Content-Security-Policy": APP_CSP, "Cache-Control": "no-cache"}

    @app.get("/{path:path}", include_in_schema=False)
    def single_page_app(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "Not Found")                       # unknown API routes stay JSON 404s
        target = (dist / path).resolve()
        if path and target.is_file() and dist in target.parents:        # never serve anything outside the build folder
            return FileResponse(target, headers=headers)
        return FileResponse(index, headers=headers)
