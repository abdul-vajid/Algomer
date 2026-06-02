"""Leveraged paper positions (take/exit a trade from a plan). Owner-scoped."""

from __future__ import annotations

import psycopg
import requests
from fastapi import APIRouter, HTTPException

from ..services import positions as pos
from .deps import CurrentUser, DbConn
from .schemas import PositionCreate, PositionOut

router = APIRouter(prefix="/api/v1/positions", tags=["positions"])


@router.post("", response_model=list[PositionOut], status_code=201)
def take_trade(req: PositionCreate, user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    try:
        pos.open_position(conn, user["id"], req.symbol, req.direction, req.margin,
                          req.leverage, req.stop, req.target, req.plan)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except requests.RequestException:
        raise HTTPException(503, "Price feed unavailable")
    return pos.list_positions(conn, user["id"])


@router.get("", response_model=list[PositionOut])
def list_positions(user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    try:
        return pos.list_positions(conn, user["id"])
    except requests.RequestException:
        raise HTTPException(503, "Price feed unavailable")


@router.delete("/{pid}", status_code=204)
def delete_position(pid: str, user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    conn.execute("delete from positions where id=%s and user_id=%s", (pid, user["id"]))
    conn.commit()


@router.post("/{pid}/close", response_model=list[PositionOut])
def close(pid: str, user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    try:
        pos.close_position(conn, user["id"], pid)
    except ValueError as exc:
        raise HTTPException(404, str(exc))
    except requests.RequestException:
        raise HTTPException(503, "Price feed unavailable")
    return pos.list_positions(conn, user["id"])
