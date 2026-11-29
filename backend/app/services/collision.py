"""窗缺对撞落定：关复位窗与关漏喂叠发时的唯一裁判。

钉死的默认规则（板规 `窗缺碰撞规则`，可用值见下）：
  关窗优先（默认）：关窗落成，撞上的待补缺口挂「未关闭账」，待补格不清，
                    缺口关闭前账不核销；写口不再见开窗色。
  关缺优先        ：关窗被打回（回执失败、窗保持开窗），须先关缺再关窗。

铁律：
  * 对撞瞬间按板规自裁，不问人；
  * 关窗+挂账同笔落定，关缺+核销同笔落定；
  * 碰撞桶一次对撞只记一行、只记一个胜者，永不双成；
  * 板退役在途债务另立，不归这里管。
"""
from __future__ import annotations
from app.services.common import emit, now_iso

RULE_WINDOW_FIRST = "关窗优先"
RULE_MISS_FIRST = "关缺优先"
RULES = (RULE_WINDOW_FIRST, RULE_MISS_FIRST)

WIN_WINDOW = "关窗"
WIN_MISS = "关缺"
RECEIPT_HANG = "挂账"
RECEIPT_BOUNCE = "打回"


def collision_rule(conn) -> str:
    row = conn.execute("SELECT value FROM settings WHERE key='窗缺碰撞规则'").fetchone()
    rule = row["value"] if row else RULE_WINDOW_FIRST
    return rule if rule in RULES else RULE_WINDOW_FIRST


def pending_ledgers(conn, board_id: int) -> list:
    return conn.execute(
        "SELECT * FROM miss_ledgers WHERE board_id=? AND status='待补' ORDER BY id",
        (board_id,),
    ).fetchall()


def open_windows(conn, board_id: int) -> list:
    return conn.execute(
        "SELECT * FROM reset_windows WHERE board_id=? AND status='开窗' ORDER BY id",
        (board_id,),
    ).fetchall()


def _bucket(conn, board_id, window_id, ledger_id, rule, winner, loser_receipt, account_id, detail, now) -> int:
    cur = conn.execute(
        "INSERT INTO collision_bucket(board_id, window_id, ledger_id, rule, winner, loser_receipt, account_id, detail, at)"
        " VALUES (?,?,?,?,?,?,?,?,?)",
        (board_id, window_id, ledger_id, rule, winner, loser_receipt, account_id, detail, now),
    )
    return cur.lastrowid


def hang_unclosed(conn, board_id: int, window, ledgers: list, rule: str) -> dict:
    """关窗优先臂：窗照关，撞上的每条待补缺口挂一笔未关闭账（同笔落定）。"""
    now = now_iso()
    account_ids = []
    for lg in ledgers:
        cur = conn.execute(
            "INSERT INTO unclosed_accounts(board_id, ledger_id, window_id, status, opened_at, detail)"
            " VALUES (?,?,?,?,?,?)",
            (
                board_id,
                lg["id"],
                window["id"] if window else None,
                "挂账",
                now,
                f"关窗未补：窗#{window['id'] if window else '-'} 先落，缺#{lg['id']} 挂账待核销",
            ),
        )
        account_ids.append(cur.lastrowid)
        emit(conn, "挂账", f"板#{board_id} 缺#{lg['id']} 挂未关闭账#{cur.lastrowid}", f"账#{cur.lastrowid}")
    ledger_ids = [lg["id"] for lg in ledgers]
    bucket_id = _bucket(
        conn,
        board_id,
        window["id"] if window else None,
        ledger_ids[0],
        rule,
        WIN_WINDOW,
        RECEIPT_HANG,
        account_ids[0],
        f"关窗撞上待补{ledger_ids} → 关窗成，挂账{account_ids}，待补格不清",
        now,
    )
    emit(conn, "窗缺碰撞", f"板#{board_id} 关窗优先：关窗成，挂账{account_ids}", f"桶#{bucket_id}")
    return {
        "结果": "成",
        "碰撞": True,
        "规则": rule,
        "胜": WIN_WINDOW,
        "负方回执": RECEIPT_HANG,
        "桶": bucket_id,
        "未关闭账": account_ids,
        "待补缺口": ledger_ids,
    }


def bounce_close_window(conn, board_id: int, window, ledgers: list, rule: str) -> dict:
    """关缺优先臂：关窗回执失败、窗保持开窗；碰撞桶记打回，不记双成。"""
    now = now_iso()
    ledger_ids = [lg["id"] for lg in ledgers]
    bucket_id = _bucket(
        conn,
        board_id,
        window["id"] if window else None,
        ledger_ids[0],
        rule,
        WIN_MISS,
        RECEIPT_BOUNCE,
        None,
        f"关窗撞上待补{ledger_ids} → 关窗打回，窗保持开窗",
        now,
    )
    emit(conn, "窗缺碰撞", f"板#{board_id} 关缺优先：关窗打回，桶#{bucket_id}", f"桶#{bucket_id}")
    emit(conn, "打回", f"板#{board_id} 关窗回执失败，窗保持开窗", f"桶#{bucket_id}")
    return {
        "结果": "打回",
        "碰撞": True,
        "规则": rule,
        "胜": WIN_MISS,
        "负方回执": RECEIPT_BOUNCE,
        "桶": bucket_id,
        "待补缺口": ledger_ids,
    }


def settle_accounts(conn, ledger, note: str) -> dict:
    """关缺口径：待补→已补，并把挂在该缺口上的未关闭账同笔核销。"""
    now = now_iso()
    conn.execute(
        "UPDATE miss_ledgers SET status='已补', closed_at=?, detail=? WHERE id=?",
        (now, f"{ledger['detail']} | {note}", ledger["id"]),
    )
    hanging = conn.execute(
        "SELECT * FROM unclosed_accounts WHERE ledger_id=? AND status='挂账' ORDER BY id",
        (ledger["id"],),
    ).fetchall()
    settled = []
    for acct in hanging:
        conn.execute(
            "UPDATE unclosed_accounts SET status='核销', settled_at=? WHERE id=?",
            (now, acct["id"]),
        )
        settled.append(acct["id"])
        emit(conn, "核销", f"板#{ledger['board_id']} 未关闭账#{acct['id']} 随缺#{ledger['id']} 核销", f"账#{acct['id']}")
    emit(conn, "关缺", f"板#{ledger['board_id']} 缺#{ledger['id']} 已补", f"缺#{ledger['id']}")
    return {"结果": "成", "缺口": ledger["id"], "核销账": settled}
