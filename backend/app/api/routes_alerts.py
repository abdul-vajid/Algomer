"""Alerts CRUD + notifications + live scanner. All owner-scoped."""

from __future__ import annotations

import psycopg
import requests
from fastapi import APIRouter, HTTPException, Query
from psycopg.types.json import Jsonb
from pydantic import BaseModel

from ..services.market_data import fetch_tickers
from .deps import CurrentUser, DbConn
from .schemas import AlertCreate, AlertEventOut, AlertOut, ScannerRow

router = APIRouter(prefix="/api/v1", tags=["alerts"])

_VALID = {
    "signal": {"rule", "side"},
    "rsi": {"op", "value"},
    "price": {"op", "value"},
}


def _validate(kind: str, config: dict) -> None:
    missing = _VALID[kind] - set(config)
    if missing:
        raise HTTPException(422, f"{kind} alert missing config: {sorted(missing)}")
    if config.get("side") and config["side"] not in ("BUY", "SELL"):
        raise HTTPException(422, "side must be BUY or SELL")
    if config.get("op") and config["op"] not in ("above", "below"):
        raise HTTPException(422, "op must be above or below")


@router.post("/alerts", response_model=AlertOut, status_code=201)
def create_alert(req: AlertCreate, user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    _validate(req.kind, req.config)
    sid = conn.execute("select id from symbols where canonical=%s", (req.symbol,)).fetchone()
    if not sid:
        raise HTTPException(404, f"Unknown symbol: {req.symbol}")
    row = conn.execute(
        """
        insert into alerts (user_id, symbol_id, timeframe, kind, config, note)
        values (%s,%s,%s,%s,%s,%s) returning id
        """,
        (user["id"], sid[0], req.timeframe, req.kind, Jsonb(req.config), req.note),
    ).fetchone()
    conn.commit()
    return _get_alert(conn, user["id"], str(row[0]))


@router.get("/alerts", response_model=list[AlertOut])
def list_alerts(user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    rows = conn.execute(
        """
        select a.id, s.canonical, a.timeframe, a.kind, a.config, a.note,
               a.enabled, a.last_fired_at, a.created_at
        from alerts a join symbols s on s.id = a.symbol_id
        where a.user_id = %s order by a.created_at desc
        """,
        (user["id"],),
    ).fetchall()
    return [_alert_row(r) for r in rows]


class _Toggle(BaseModel):
    enabled: bool


@router.patch("/alerts/{alert_id}", response_model=AlertOut)
def toggle_alert(alert_id: str, body: _Toggle, user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    n = conn.execute(
        "update alerts set enabled=%s where id=%s and user_id=%s",
        (body.enabled, alert_id, user["id"]),
    ).rowcount
    conn.commit()
    if not n:
        raise HTTPException(404, "Alert not found")
    return _get_alert(conn, user["id"], alert_id)


@router.delete("/alerts/{alert_id}", status_code=204)
def delete_alert(alert_id: str, user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    conn.execute("delete from alerts where id=%s and user_id=%s", (alert_id, user["id"]))
    conn.commit()


# ---- notifications --------------------------------------------------------
@router.get("/notifications", response_model=list[AlertEventOut])
def list_notifications(
    unread_only: bool = False,
    limit: int = Query(50, ge=1, le=200),
    user: dict = CurrentUser,
    conn: psycopg.Connection = DbConn,
):
    clause = "and not read" if unread_only else ""
    rows = conn.execute(
        f"""
        select e.id, e.message, s.canonical, e.read, e.triggered_at
        from alert_events e left join symbols s on s.id = e.symbol_id
        where e.user_id = %s {clause}
        order by e.triggered_at desc limit %s
        """,
        (user["id"], limit),
    ).fetchall()
    return [
        AlertEventOut(id=r[0], message=r[1], symbol=r[2], read=r[3], triggered_at=r[4].isoformat())
        for r in rows
    ]


@router.post("/notifications/read", status_code=204)
def mark_all_read(user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    conn.execute("update alert_events set read=true where user_id=%s and not read", (user["id"],))
    conn.commit()


# ---- live scanner ---------------------------------------------------------
@router.get("/scanner", response_model=list[ScannerRow])
def scanner(
    timeframe: str = "1d",
    user: dict = CurrentUser,
    conn: psycopg.Connection = DbConn,
):
    """Per-coin snapshot: live price + the latest signal stance for each rule."""
    syms = conn.execute("select canonical, exchange_sym from symbols where active order by canonical").fetchall()
    ex_by_canon = {c: e for c, e in syms}
    try:
        tickers = fetch_tickers(list(ex_by_canon.values()))
    except requests.RequestException:
        tickers = {}

    sig_rows = conn.execute(
        """
        select distinct on (s.canonical, sg.rule)
               s.canonical, sg.rule, sg.signal, sg.confidence
        from signals sg join symbols s on s.id = sg.symbol_id
        where sg.timeframe = %s
        order by s.canonical, sg.rule, sg.candle_close desc
        """,
        (timeframe,),
    ).fetchall()
    by_symbol: dict[str, dict] = {}
    for canon, rule, signal, conf in sig_rows:
        by_symbol.setdefault(canon, {})[rule] = {"signal": signal, "confidence": conf}

    out = []
    for canon, ex in ex_by_canon.items():
        t = tickers.get(ex, {})
        out.append(ScannerRow(
            symbol=canon,
            price=t.get("price"),
            change_pct_24h=t.get("change_pct_24h"),
            signals=by_symbol.get(canon, {}),
        ))
    return out


# ---- helpers --------------------------------------------------------------
def _alert_row(r) -> AlertOut:
    return AlertOut(
        id=str(r[0]), symbol=r[1], timeframe=r[2], kind=r[3], config=r[4],
        note=r[5], enabled=r[6],
        last_fired_at=r[7].isoformat() if r[7] else None,
        created_at=r[8].isoformat(),
    )


def _get_alert(conn: psycopg.Connection, user_id: str, alert_id: str) -> AlertOut:
    row = conn.execute(
        """
        select a.id, s.canonical, a.timeframe, a.kind, a.config, a.note,
               a.enabled, a.last_fired_at, a.created_at
        from alerts a join symbols s on s.id = a.symbol_id
        where a.id = %s and a.user_id = %s
        """,
        (alert_id, user_id),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Alert not found")
    return _alert_row(row)
