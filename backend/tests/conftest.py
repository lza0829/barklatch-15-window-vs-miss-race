"""窗缺对撞测试夹具。

- 每测一库：BARKLATCH_DB 指向临时文件，测间清表，板规复位（窗缺碰撞规则=关窗优先，钉死臂）。
- live_server：真 uvicorn 起在线程里，双人并发/三路叠发走真 HTTP 真锁。
- 关缺失败夹具：单独备——关缺先败（404/409），再验关窗是否续成。
- 回滚夹具：monkeypatch 把「恢复」事件emit炸掉，模拟半截脏开窗，验事务整体回滚。
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="barklatch-窗缺对撞-")
os.environ["BARKLATCH_DB"] = str(Path(_TMP) / "test.db")

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import connect  # noqa: E402
from app.main import app  # noqa: E402

TABLES = [
    "unclosed_accounts",
    "collision_bucket",
    "write_attempts",
    "miss_ledgers",
    "reset_windows",
    "latch_events",
    "feed_ticks",
    "events",
    "settings",
    "boards",
]

DEFAULT_SETTINGS = {
    "default_timeout_sec": "8",
    "reset_window_sec": "20",
    "miss_auto_open": "1",
    "窗缺碰撞规则": "关窗优先",
}


@pytest.fixture(autouse=True)
def fresh_state():
    conn = connect()
    try:
        for t in TABLES:
            conn.execute(f"DELETE FROM {t}")
        for k, v in DEFAULT_SETTINGS.items():
            conn.execute("INSERT INTO settings(key, value) VALUES (?, ?)", (k, v))
        conn.commit()
    finally:
        conn.close()
    yield


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def 板(client):
    """造板工厂：登记→返回板id。"""
    def _make(name="对撞板", timeout_sec=8):
        r = client.post("/api/板卡", json={"name": name, "timeout_sec": timeout_sec, "note": "测试"})
        assert r.status_code == 200, r.text
        return r.json()["id"]

    return _make


@pytest.fixture()
def 扳闩(client):
    """扳闩工厂：返回 (窗id, 缺id)。"""
    def _trip(board_id):
        r = client.post("/api/闩/扳闩", json={"board_id": board_id, "reason": "测试扳闩"})
        assert r.status_code == 200, r.text
        body = r.json()
        return body["window_id"], body["ledger_id"]

    return _trip


@pytest.fixture()
def 关缺失败夹具(client, 板, 扳闩):
    """单独备的夹具：板上挂着一条待补缺口，另备一个不存在台账号，
    专验「关缺失败后关窗是否续成」。"""
    board_id = 板("关缺失败板")
    window_id, ledger_id = 扳闩(board_id)
    return {"板": board_id, "窗": window_id, "缺": ledger_id, "不存在缺": 999999}


@pytest.fixture()
def 回滚夹具(monkeypatch):
    """半截脏开窗：关窗事务写到一半（恢复事件前）炸掉，须整体回滚。"""
    import app.routers.latch as latch_mod

    real_emit = latch_mod.emit

    def bomb(conn, kind, detail, ref=None):
        if kind == "恢复":
            raise RuntimeError("半截故障注入：关窗写到一半断电")
        return real_emit(conn, kind, detail, ref)

    monkeypatch.setattr(latch_mod, "emit", bomb)
    return bomb


@pytest.fixture(scope="session")
def live_server():
    """真服务起在线程里，双人并发走真锁。"""
    import socket
    import threading
    import time

    import uvicorn

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    for _ in range(200):
        try:
            httpx.get(f"{base}/api/健康", timeout=0.3)
            break
        except Exception:
            time.sleep(0.05)
    else:
        raise RuntimeError("live_server 起不来")
    yield base
    server.should_exit = True
    thread.join(timeout=5)


def 直查(sql, args=()):
    """测试旁读：直查库，绕开 API。"""
    conn = connect()
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()
