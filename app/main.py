"""Spotify Wrapped Explorer — FastAPI entrypoint for Databricks Apps.

Serves:
  GET /api/meta              -> data date range, calendar years, selectable windows
  GET /api/wrapped?window=.. -> the full slide journey for a window
  GET /healthz               -> liveness probe
  GET /                      -> the static story-deck frontend

Run locally:   DATABRICKS_WAREHOUSE_ID=<id> python main.py
On Databricks Apps the warehouse id + OAuth creds are injected as env vars.
"""
from __future__ import annotations

import logging
import os
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles

from backend.engine import build_journey, get_meta


class RevalidateStaticFiles(StaticFiles):
    """Serve static assets with ``Cache-Control: no-cache`` so browsers revalidate
    via ETag/Last-Modified on every load. Unchanged files come back as a cheap 304;
    a redeployed JS/CSS file (incl. ES-module imports like renderers.js) is fetched
    fresh immediately — no manual hard-refresh needed after a deploy."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("wrapped")

app = FastAPI(title="Spotify Wrapped Explorer", version="1.0.0")

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/api/meta")
def meta():
    try:
        return get_meta()
    except Exception as exc:  # noqa: BLE001 - surface a clean error to the client
        log.exception("meta failed")
        raise HTTPException(status_code=503, detail=f"Warehouse unavailable: {exc}")


@app.get("/api/wrapped")
def wrapped(
    window: str = Query("ytd"),
    category: Optional[str] = Query(None, description="hub category id; omit for all slides"),
    start: Optional[str] = Query(None, description="custom window start, YYYY-MM-DD"),
    end: Optional[str] = Query(None, description="custom window end, YYYY-MM-DD"),
):
    try:
        return build_journey(window, category=category, start=start, end=end)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:  # noqa: BLE001
        log.exception("wrapped failed for window=%s category=%s", window, category)
        raise HTTPException(status_code=503, detail=f"Could not build journey: {exc}")


# Mount the static frontend LAST so the /api and /healthz routes win.
app.mount("/", RevalidateStaticFiles(directory=STATIC_DIR, html=True), name="static")


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("DATABRICKS_APP_PORT", "8000"))
    uvicorn.run("main:app", host="0.0.0.0", port=port)
