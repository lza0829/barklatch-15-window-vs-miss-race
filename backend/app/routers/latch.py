from __future__ import annotations
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import db
from app.services.common import emit, now_iso, row_to_dict, rows_to_list
from app.services import collision

router = APIRouter(tags=["复位闩"])


class TripIn(BaseModel):
    board_id: int
    reason: str = "超时未喂"


def _setting(conn, key: str, default: str) -> str:
    row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


@router.get("/闩事件")
def list_latch_events(board_id: int | None = None):
    with db() as conn:
        if board_id is None:
            rows = conn.execute("SELECT * FROM latch_events ORDER BY id DESC LIMIT 80").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM latch_events WHERE board_id=? ORDER BY id DESC LIMIT 80",
                (board_id,),
            ).fetchall()
        return rows_to_list(rows)


@router.post("/闩/扳闩")
def trip_latch(body: TripIn):
    with db(immediate=True) as conn:
        b = conn.execute("SELECT * FROM boards WHERE id=?", (body.board_id,)).fetchone()
        if not b:
            raise HTTPException(404, "板不存在")
        if b["latch_state"] == "已扳闩":
            raise HTTPException(409, "已经扳闩")
        now = now_iso()
        gen = b["feed_generation"]
        conn.execute(
            "UPDATE boards SET latch_state='已扳闩' WHERE id=?",
            (body.board_id,),
        )
        cur = conn.execute(
            "INSERT INTO latch_events(board_id, action, generation, at, detail) VALUES (?,?,?,?,?)",
            (body.board_id, "扳闩", gen, now, body.reason),
        )
        win_sec = int(_setting(conn, "reset_window_sec", "20"))
        closes = (datetime.now(timezone.utc) + timedelta(seconds=win_sec)).replace(microsecond=0).isoformat()
        win_id = conn.execute(
            "INSERT INTO reset_windows(board_id, status, opened_at, closes_at, forbid_write) VALUES (?,?,?,?,1)",
            (body.board_id, "开窗", now, closes),
        ).lastrowid
        emit(conn, "开窗", f"板#{body.board_id} 复位窗#{win_id} 开，{win_sec}s 内禁写", f"窗#{win_id}")
        ledger_id = None
        if _setting(conn, "miss_auto_open", "1") == "1":
            ledger_id = conn.execute(
                "INSERT INTO miss_ledgers(board_id, status, opened_at, detail) VALUES (?,?,?,?)",
                (body.board_id, "待补", now, f"扳闩触发漏喂缺口：{body.reason}"),
            ).lastrowid
            emit(conn, "开缺", f"板#{body.board_id} 漏喂缺口#{ledger_id} 待补", f"缺#{ledger_id}")
        emit(conn, "扳闩", f"板#{body.board_id} {body.reason}，开复位窗{win_sec}s", str(cur.lastrowid))
        return {
            "latch": row_to_dict(conn.execute("SELECT * FROM latch_events WHERE id=?", (cur.lastrowid,)).fetchone()),
            "board": row_to_dict(conn.execute("SELECT * FROM boards WHERE id=?", (body.board_id,)).fetchone()),
            "window_id": win_id,
            "ledger_id": ledger_id,
        }


@router.post("/闩/恢复")
def recover_latch(body: TripIn):
    """关窗口径：与关缺对撞时按板规一锤定音，同笔落定，不问人。"""
    with db(immediate=True) as conn:
        b = conn.execute("SELECT * FROM boards WHERE id=?", (body.board_id,)).fetchone()
        if not b:
            raise HTTPException(404, "板不存在")
        if b["latch_state"] != "已扳闩":
            raise HTTPException(409, "当前未扳闩")
        wins = collision.open_windows(conn, body.board_id)
        pendings = collision.pending_ledgers(conn, body.board_id)
        rule = collision.collision_rule(conn)
        if pendings and rule == collision.RULE_MISS_FIRST:
            # 关缺优先臂：关窗打回（回执失败、窗保持开窗）。审计落库后由下方 409 回执。
            receipt = collision.bounce_close_window(conn, body.board_id, wins[0] if wins else None, pendings, rule)
            conn.commit()
            raise HTTPException(
                409,
                f"关窗被打回：板#{body.board_id} 有待补缺口{receipt['待补缺口']}（关缺优先），"
                f"窗保持开窗，碰撞桶#{receipt['桶']}",
            )
        now = now_iso()
        new_gen = b["feed_generation"] + 1
        conn.execute(
            "UPDATE boards SET latch_state='开闩', feed_generation=?, last_feed_at=? WHERE id=?",
            (new_gen, now, body.board_id),
        )
        conn.execute(
            "UPDATE reset_windows SET status='关窗', closes_at=? WHERE board_id=? AND status='开窗'",
            (now, body.board_id),
        )
        for w in wins:
            emit(conn, "关窗", f"板#{body.board_id} 复位窗#{w['id']} 关", f"窗#{w['id']}")
        cur = conn.execute(
            "INSERT INTO latch_events(board_id, action, generation, at, detail) VALUES (?,?,?,?,?)",
            (body.board_id, "恢复", new_gen, now, body.reason or "人工恢复"),
        )
        emit(conn, "恢复", f"板#{body.board_id} 世代→{new_gen}", str(cur.lastrowid))
        if pendings:
            # 关窗优先臂（默认钉死）：窗照关，缺口挂未关闭账，待补格不清。
            receipt = collision.hang_unclosed(conn, body.board_id, wins[0] if wins else None, pendings, rule)
        else:
            receipt = {"结果": "成", "碰撞": False, "规则": rule}
        return {
            "板": row_to_dict(conn.execute("SELECT * FROM boards WHERE id=?", (body.board_id,)).fetchone()),
            "关窗回执": receipt,
        }
