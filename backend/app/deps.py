from __future__ import annotations

from fastapi import Request


def get_db(request: Request):
    db = request.app.state.session_factory()
    try:
        yield db
    finally:
        db.close()


def get_storage(request: Request):
    return request.app.state.storage


def get_settings(request: Request):
    return request.app.state.settings
