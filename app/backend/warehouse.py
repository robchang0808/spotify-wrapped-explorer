"""Databricks SQL warehouse access for the Wrapped app.

Authentication model (per project conventions): the app runs as its own service
principal on Databricks Apps. The SQL warehouse is attached as an app *resource*
and its id is injected via the ``DATABRICKS_WAREHOUSE_ID`` env var (app.yaml
``valueFrom``). OAuth credentials (``DATABRICKS_HOST``/``DATABRICKS_CLIENT_ID``/
``DATABRICKS_CLIENT_SECRET``) are injected automatically and picked up by the SDK
``Config``. No personal access token is ever used.

Locally, ``Config()`` falls back to your CLI auth (default profile), so the same
code path works for local smoke tests as long as ``DATABRICKS_WAREHOUSE_ID`` is set.
"""
from __future__ import annotations

import datetime as dt
import decimal
import os
from typing import Any

from databricks import sql
from databricks.sdk.core import Config

# A single Config is safe to reuse across threads; it resolves auth lazily.
_CFG = Config()


def _http_path() -> str:
    warehouse_id = os.environ.get("DATABRICKS_WAREHOUSE_ID")
    if not warehouse_id:
        raise RuntimeError(
            "DATABRICKS_WAREHOUSE_ID is not set. On Databricks Apps this is "
            "injected from the attached SQL warehouse resource (see app.yaml). "
            "Locally, export it before running."
        )
    return f"/sql/1.0/warehouses/{warehouse_id}"


def _connect():
    return sql.connect(
        server_hostname=_CFG.host,
        http_path=_http_path(),
        credentials_provider=lambda: _CFG.authenticate,
    )


def _coerce(value: Any) -> Any:
    """Make warehouse values JSON-serializable while keeping numbers numeric."""
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()
    if isinstance(value, decimal.Decimal):
        # Keep integers as int, everything else as float for clean JSON.
        return int(value) if value == value.to_integral_value() else float(value)
    return value


def run_query(query: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Execute a parameterized query and return a list of row dicts.

    Use named markers in SQL (``:start_date``) and pass ``params`` as a dict.
    """
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(query, parameters=params or {})
            if cur.description is None:
                return []
            columns = [c[0] for c in cur.description]
            return [
                {col: _coerce(val) for col, val in zip(columns, row)}
                for row in cur.fetchall()
            ]
    finally:
        conn.close()
