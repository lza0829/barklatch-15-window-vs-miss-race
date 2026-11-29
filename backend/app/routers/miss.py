from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import db
from app.services.common import row_to_dict, rows_to_list
from app.services import collision

router = APIRouter(tags=["漏喂台账"])


class CloseIn(BaseModel):
    ledger_id: int
    note: str = "已补"


def _annotate(conn, rows) -> list[dict]:
    """给每条台账补上未关闭账旁读：关窗未补 = 待补且挂着未核销账。"""
    out = []
    for r in rows_to_list(rows):
        acct = conn.execute(
            "SELECT * FROM unclosed_accounts WHERE ledger_id=? AND status='挂账' ORDER BY id DESC LIMIT 1",
            (r["id"],),
        ).fetchone()
        r["未关闭账"] = acct["id"] if acct else None
        r["关窗未补"] = bool(r["status"] == "待补" and acct)
        out.append(r)
    return out


@router.get("/漏喂")
def list_miss(board_id: int | None = None):
    with db() as conn:
        if board_id is None:
            rows = conn.execute("SELECT * FROM miss_ledgers ORDER BY id DESC LIMIT 80").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM miss_ledgers WHERE board_id=? ORDER BY id DESC LIMIT 80",
                (board_id,),
            ).fetchall()
        return _annotate(conn, rows)


@router.post("/漏喂/关闭")
def close_miss(body: CloseIn):
    """关缺口径：待补→已补；挂在该缺口上的未关闭账同笔核销，待补格同笔清。"""
    with db(immediate=True) as conn:
        row = conn.execute("SELECT * FROM miss_ledgers WHERE id=?", (body.ledger_id,)).fetchone()
        if not row:
            raise HTTPException(404, "台账不存在")
        if row["status"] != "待补":
            raise HTTPException(409, "台账已关闭")
        receipt = collision.settle_accounts(conn, row, body.note)
        return {
            "台账": row_to_dict(conn.execute("SELECT * FROM miss_ledgers WHERE id=?", (body.ledger_id,)).fetchone()),
            "关缺回执": receipt,
        }
