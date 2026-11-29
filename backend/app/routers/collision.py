from __future__ import annotations
from fastapi import APIRouter
from app.db import db
from app.services.common import rows_to_list

router = APIRouter(tags=["窗缺对撞"])


@router.get("/碰撞桶")
def list_bucket(board_id: int | None = None):
    with db() as conn:
        if board_id is None:
            rows = conn.execute("SELECT * FROM collision_bucket ORDER BY id DESC LIMIT 80").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM collision_bucket WHERE board_id=? ORDER BY id DESC LIMIT 80",
                (board_id,),
            ).fetchall()
        return rows_to_list(rows)


@router.get("/未关闭账")
def list_accounts(board_id: int | None = None, status: str | None = None):
    with db() as conn:
        sql = "SELECT * FROM unclosed_accounts"
        cond, args = [], []
        if board_id is not None:
            cond.append("board_id=?")
            args.append(board_id)
        if status is not None:
            cond.append("status=?")
            args.append(status)
        if cond:
            sql += " WHERE " + " AND ".join(cond)
        sql += " ORDER BY id DESC LIMIT 80"
        return rows_to_list(conn.execute(sql, args).fetchall())
