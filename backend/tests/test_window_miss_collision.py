"""窗缺叠发自动化：关复位窗 × 关漏喂对撞的全套验收。

钉死臂（默认板规）：关窗优先——关窗落成则关缺挂未关闭账，待补格不清；
对侧臂（关缺优先）单独验：关缺落成前关窗回执失败、窗保持开窗、碰撞桶不记双成。
"""
from __future__ import annotations

import threading

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import 直查


def 关窗(client, board_id):
    return client.post("/api/闩/恢复", json={"board_id": board_id, "reason": "测试关窗"})


def 关缺(client, ledger_id):
    return client.post("/api/漏喂/关闭", json={"ledger_id": ledger_id, "note": "测试已补"})


def 对读板(client, board_id):
    r = client.get(f"/api/对读/板/{board_id}")
    assert r.status_code == 200, r.text
    return r.json()


def 设规则(client, rule):
    r = client.post("/api/板规", json={"key": "窗缺碰撞规则", "value": rule})
    assert r.status_code == 200, r.text


# ---------------------------------------------------------------- 顺序两臂

def test_先关窗后关缺_挂账再核销同笔(client, 板, 扳闩):
    bid = 板("顺序板A")
    win, led = 扳闩(bid)

    r = 关窗(client, bid)
    assert r.status_code == 200, r.text
    回执 = r.json()["关窗回执"]
    assert 回执["结果"] == "成" and 回执["碰撞"] is True
    assert 回执["胜"] == "关窗" and 回执["负方回执"] == "挂账"
    账 = 回执["未关闭账"][0]

    # 关窗落成但缺口仍待补：待补格不得清，未关闭账挂着
    snap = 对读板(client, bid)
    assert snap["最近复位窗"]["status"] == "关窗"
    assert snap["最近漏喂"]["status"] == "待补"
    assert [a["id"] for a in snap["未关闭账"]] == [账]
    assert snap["未关闭账"][0]["status"] == "挂账"

    r = 关缺(client, led)
    assert r.status_code == 200, r.text
    缺回执 = r.json()["关缺回执"]
    assert 缺回执["结果"] == "成" and 缺回执["核销账"] == [账]

    # 同笔落定：缺已补、账核销、待补格清，一笔全到
    snap = 对读板(client, bid)
    assert snap["最近漏喂"]["status"] == "已补"
    assert snap["未关闭账"][0]["status"] == "核销"
    全量 = client.get("/api/对读").json()
    assert 全量["待补漏喂"] == [] and 全量["未关闭账投影"] == []


def test_先关缺后关窗_无碰撞无桶行(client, 板, 扳闩):
    bid = 板("顺序板B")
    _, led = 扳闩(bid)
    assert 关缺(client, led).status_code == 200

    r = 关窗(client, bid)
    assert r.status_code == 200, r.text
    assert r.json()["关窗回执"]["碰撞"] is False
    assert 直查("SELECT * FROM collision_bucket") == []
    assert 直查("SELECT * FROM unclosed_accounts") == []
    assert 对读板(client, bid)["最近复位窗"]["status"] == "关窗"


def test_关窗未补后再写_不见开窗色_但债务露出(client, 板, 扳闩):
    """未关闭账下写口不再见开窗色（钉死）：写放行，待补格与账仍露出。"""
    bid = 板("写口板")
    _, led = 扳闩(bid)

    r = client.post("/api/写口/试写", json={"board_id": bid, "payload": "cfg=1"})
    assert r.status_code == 409  # 开窗色：禁写

    assert 关窗(client, bid).status_code == 200
    r = client.post("/api/写口/试写", json={"board_id": bid, "payload": "cfg=2"})
    assert r.status_code == 200, r.text  # 关窗落成，写口放行
    assert r.json()["result"] == "写成"

    snap = 对读板(client, bid)  # 债务仍在，未退化成角标
    assert snap["最近漏喂"]["status"] == "待补"
    assert snap["未关闭账"][0]["status"] == "挂账"

    assert 关缺(client, led).status_code == 200
    r = client.post("/api/写口/试写", json={"board_id": bid, "payload": "cfg=3"})
    assert r.status_code == 200


def test_关缺优先臂_打回关窗_窗保持开窗(client, 板, 扳闩):
    """对侧臂单独验：关缺优先时关窗回执失败，碰撞桶记打回不记双成。"""
    设规则(client, "关缺优先")
    bid = 板("打回板")
    _, led = 扳闩(bid)

    r = 关窗(client, bid)
    assert r.status_code == 409, r.text
    assert "打回" in r.json()["detail"] and "窗保持开窗" in r.json()["detail"]

    snap = 对读板(client, bid)  # 窗仍开，缺仍待补，桶记打回
    assert snap["最近复位窗"]["status"] == "开窗"
    assert snap["最近漏喂"]["status"] == "待补"
    桶 = snap["碰撞桶"]
    assert len(桶) == 1 and 桶[0]["winner"] == "关缺" and 桶[0]["loser_receipt"] == "打回"
    assert 桶[0]["account_id"] is None
    assert 直查("SELECT * FROM unclosed_accounts") == []

    r = client.post("/api/写口/试写", json={"board_id": bid, "payload": "cfg=1"})
    assert r.status_code == 409  # 开窗色仍在

    assert 关缺(client, led).status_code == 200  # 先关缺
    r = 关窗(client, bid)  # 再关窗：落成
    assert r.status_code == 200 and r.json()["关窗回执"]["碰撞"] is False
    assert len(直查("SELECT * FROM collision_bucket")) == 1  # 不记双成


# ---------------------------------------------------------------- 关缺失败夹具（单独备）

def test_关缺失败404_关窗续成且挂账(client, 关缺失败夹具):
    """关缺先败（台账不存在）不阻关窗：关窗续成，缺口照挂账。"""
    f = 关缺失败夹具
    r = 关缺(client, f["不存在缺"])
    assert r.status_code == 404

    r = 关窗(client, f["板"])
    assert r.status_code == 200, r.text
    回执 = r.json()["关窗回执"]
    assert 回执["结果"] == "成" and 回执["碰撞"] is True and 回执["负方回执"] == "挂账"
    assert 直查("SELECT * FROM miss_ledgers WHERE id=?", (f["缺"],))[0]["status"] == "待补"


def test_关缺失败409_关窗续成(client, 关缺失败夹具):
    """关缺先成再败（重复关已补 409）：失败不污染，关窗干净落定。"""
    f = 关缺失败夹具
    assert 关缺(client, f["缺"]).status_code == 200
    r = 关缺(client, f["缺"])
    assert r.status_code == 409  # 关已补：失败

    r = 关窗(client, f["板"])
    assert r.status_code == 200, r.text
    assert r.json()["关窗回执"]["碰撞"] is False
    assert 直查("SELECT * FROM collision_bucket") == []


def test_关缺优先臂_关缺失败404_关窗仍打回(client, 关缺失败夹具):
    """对侧臂下关缺失败：缺口没关上，关窗照样打回——失败不被当成关缺落成。"""
    设规则(client, "关缺优先")
    f = 关缺失败夹具
    assert 关缺(client, f["不存在缺"]).status_code == 404
    r = 关窗(client, f["板"])
    assert r.status_code == 409 and "打回" in r.json()["detail"]
    assert 直查("SELECT * FROM miss_ledgers WHERE id=?", (f["缺"],))[0]["status"] == "待补"


# ---------------------------------------------------------------- 半截回滚

def test_半截脏开窗回滚_再试续成(client, 板, 扳闩, 回滚夹具, monkeypatch):
    """关窗事务半截炸掉：窗/缺/闩/桶/账/事件全回滚；故障清除后关窗续成。"""
    bid = 板("回滚板")
    win, led = 扳闩(bid)
    事前事件 = len(直查("SELECT * FROM events"))

    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.post("/api/闩/恢复", json={"board_id": bid, "reason": "半截"})
    assert r.status_code == 500

    # 整体回滚：窗仍开、缺仍待补、闩仍扳、无桶无账无新事件
    assert 直查("SELECT * FROM reset_windows WHERE id=?", (win,))[0]["status"] == "开窗"
    assert 直查("SELECT * FROM miss_ledgers WHERE id=?", (led,))[0]["status"] == "待补"
    assert 直查("SELECT * FROM boards WHERE id=?", (bid,))[0]["latch_state"] == "已扳闩"
    assert 直查("SELECT * FROM collision_bucket") == []
    assert 直查("SELECT * FROM unclosed_accounts") == []
    assert len(直查("SELECT * FROM events")) == 事前事件

    r = client.post("/api/写口/试写", json={"board_id": bid, "payload": "cfg=1"})
    assert r.status_code == 409  # 半截没漏出脏开窗色：窗真还开着

    monkeypatch.undo()  # 故障清除，关窗续成
    r = 关窗(client, bid)
    assert r.status_code == 200 and r.json()["关窗回执"]["负方回执"] == "挂账"


# ---------------------------------------------------------------- 双人并发 / 三路叠发

def _并发放枪(base, 动作):
    """动作: {名字: (method, path, json)}；齐射后收 {名字: response}。"""
    barrier = threading.Barrier(len(动作) + 1)
    结果 = {}

    def fire(name, method, path, payload):
        barrier.wait()
        with httpx.Client(base_url=base, timeout=30) as c:
            结果[name] = c.request(method, path, json=payload)

    threads = [threading.Thread(target=fire, args=(n, *a)) for n, a in 动作.items()]
    for t in threads:
        t.start()
    barrier.wait()
    for t in threads:
        t.join()
    return 结果


def _在线造板扳闩(base, name):
    with httpx.Client(base_url=base, timeout=30) as c:
        bid = c.post("/api/板卡", json={"name": name, "timeout_sec": 8}).json()["id"]
        body = c.post("/api/闩/扳闩", json={"board_id": bid, "reason": "并发"}).json()
    return bid, body["window_id"], body["ledger_id"]


def test_双人并发_关窗关缺叠发_关窗优先臂(live_server):
    """双人同时按关窗与关缺：锁串行，终态确定——窗关、缺补、账核销、桶不双成。"""
    for 回合 in range(6):
        bid, win, led = _在线造板扳闩(live_server, f"并发板{回合}")
        结果 = _并发放枪(live_server, {
            "关窗": ("POST", "/api/闩/恢复", {"board_id": bid, "reason": "甲"}),
            "关缺": ("POST", "/api/漏喂/关闭", {"ledger_id": led, "note": "乙"}),
        })
        assert 结果["关窗"].status_code == 200, 结果["关窗"].text
        assert 结果["关缺"].status_code == 200, 结果["关缺"].text

        板行 = 直查("SELECT * FROM boards WHERE id=?", (bid,))[0]
        assert 板行["latch_state"] == "开闩" and 板行["feed_generation"] == 2
        assert 直查("SELECT status FROM reset_windows WHERE id=?", (win,))[0]["status"] == "关窗"
        assert 直查("SELECT status FROM miss_ledgers WHERE id=?", (led,))[0]["status"] == "已补"

        账 = 直查("SELECT * FROM unclosed_accounts WHERE board_id=?", (bid,))
        assert all(a["status"] == "核销" for a in 账)  # 挂过的账必已核销
        桶 = 直查("SELECT * FROM collision_bucket WHERE board_id=?", (bid,))
        assert len(桶) <= 1  # 一次对撞至多一行，绝不双成
        if 桶:
            assert 桶[0]["winner"] == "关窗" and 桶[0]["loser_receipt"] == "挂账"
            assert 桶[0]["account_id"] == 账[0]["id"]


def test_双人并发_关缺优先臂_打回或后成(live_server, client):
    """对侧臂并发：关窗要么后成（关缺先落）要么打回；打回后重试必成。"""
    设规则(client, "关缺优先")
    for 回合 in range(6):
        bid, win, led = _在线造板扳闩(live_server, f"并发打回板{回合}")
        结果 = _并发放枪(live_server, {
            "关窗": ("POST", "/api/闩/恢复", {"board_id": bid, "reason": "甲"}),
            "关缺": ("POST", "/api/漏喂/关闭", {"ledger_id": led, "note": "乙"}),
        })
        assert 结果["关缺"].status_code == 200
        if 结果["关窗"].status_code == 409:  # 打回：窗保持开窗，重试落成
            assert 直查("SELECT status FROM reset_windows WHERE id=?", (win,))[0]["status"] == "开窗"
            with httpx.Client(base_url=live_server, timeout=30) as c:
                r = c.post("/api/闩/恢复", json={"board_id": bid, "reason": "重试"})
            assert r.status_code == 200
        else:
            assert 结果["关窗"].status_code == 200
        assert 直查("SELECT status FROM reset_windows WHERE id=?", (win,))[0]["status"] == "关窗"
        assert 直查("SELECT status FROM miss_ledgers WHERE id=?", (led,))[0]["status"] == "已补"
        桶 = 直查("SELECT * FROM collision_bucket WHERE board_id=?", (bid,))
        assert len(桶) <= 1
        if 桶:
            assert 桶[0]["winner"] == "关缺" and 桶[0]["loser_receipt"] == "打回"
            assert 桶[0]["account_id"] is None
        assert 直查("SELECT * FROM unclosed_accounts WHERE board_id=?", (bid,)) == []


def test_三路叠发_关窗_关已补_碰撞旁读(live_server):
    """关窗、关缺、碰撞旁读三路齐发：旁读任何瞬间都自洽（挂账⇒待补在）。"""
    bid, win, led = _在线造板扳闩(live_server, "三路板")
    违例 = []
    停 = threading.Event()

    def 旁读():
        with httpx.Client(base_url=live_server, timeout=30) as c:
            while not 停.is_set():
                snap = c.get("/api/对读").json()
                待补ids = {m["id"] for m in snap["待补漏喂"]}
                for a in snap["未关闭账投影"]:
                    if a["ledger_id"] not in 待补ids:
                        违例.append(f"账#{a['id']} 挂账但缺#{a['ledger_id']} 不在待补")
                for b in snap["碰撞桶投影"]:
                    if b["winner"] == "关窗" and b["account_id"] is None:
                        违例.append(f"桶#{b['id']} 关窗胜却无账")

    读线程 = threading.Thread(target=旁读)
    读线程.start()
    结果 = _并发放枪(live_server, {
        "关窗": ("POST", "/api/闩/恢复", {"board_id": bid, "reason": "甲"}),
        "关缺": ("POST", "/api/漏喂/关闭", {"ledger_id": led, "note": "乙"}),
    })
    停.set()
    读线程.join()
    assert 结果["关窗"].status_code == 200 and 结果["关缺"].status_code == 200
    assert 违例 == []
    assert 直查("SELECT status FROM miss_ledgers WHERE id=?", (led,))[0]["status"] == "已补"


# ---------------------------------------------------------------- 自洽与重放

def test_碰撞桶与未关闭账字段自洽(client, 板, 扳闩):
    bid = 板("自洽板")
    win, led = 扳闩(bid)
    回执 = 关窗(client, bid).json()["关窗回执"]

    桶 = 直查("SELECT * FROM collision_bucket")[0]
    账 = 直查("SELECT * FROM unclosed_accounts")[0]
    assert 桶["winner"] == "关窗" and 桶["loser_receipt"] == "挂账"
    assert 桶["account_id"] == 账["id"] and 桶["ledger_id"] == led and 桶["window_id"] == win
    assert 账["ledger_id"] == led and 账["window_id"] == win and 账["status"] == "挂账"
    assert 回执["桶"] == 桶["id"] and 回执["未关闭账"] == [账["id"]]

    关缺(client, led)
    账后 = 直查("SELECT * FROM unclosed_accounts")[0]
    assert 账后["status"] == "核销" and 账后["settled_at"] is not None


def test_未关闭账未消时待补格不得清(client, 板, 扳闩):
    bid = 板("待补格板")
    _, led = 扳闩(bid)
    关窗(client, bid)

    行 = [r for r in client.get("/api/漏喂").json() if r["id"] == led][0]
    assert 行["关窗未补"] is True and 行["未关闭账"] is not None
    全量 = client.get("/api/对读").json()
    assert led in {m["id"] for m in 全量["待补漏喂"]}  # 账未消，待补格在

    关缺(client, led)  # 唯一清理路径：关缺落成，账同笔核销
    行 = [r for r in client.get("/api/漏喂").json() if r["id"] == led][0]
    assert 行["status"] == "已补" and 行["关窗未补"] is False
    全量 = client.get("/api/对读").json()
    assert led not in {m["id"] for m in 全量["待补漏喂"]}
    assert 全量["未关闭账投影"] == []


def test_事件痕窗缺交错_读侧可重放(client, 板, 扳闩):
    """事件流折叠重放，必须落回对读投影的终态。"""
    bid = 板("重放板")
    扳闩(bid)
    关窗(client, bid)  # 挂账
    缺 = 直查("SELECT id FROM miss_ledgers WHERE board_id=?", (bid,))[0]["id"]
    关缺(client, 缺)   # 核销
    扳闩(bid)           # 第二回合：先关缺后关窗
    缺2 = 直查("SELECT id FROM miss_ledgers WHERE board_id=? AND status='待补'", (bid,))[0]["id"]
    关缺(client, 缺2)
    关窗(client, bid)

    事件 = 直查("SELECT * FROM events ORDER BY id")
    痕 = [e["kind"] for e in 事件]
    for 该有 in ("开窗", "开缺", "关窗", "挂账", "窗缺碰撞", "核销", "关缺"):
        assert 该有 in 痕, f"事件痕缺 {该有}: {痕}"
    assert 痕.index("挂账") < 痕.index("核销") < 痕.index("关缺")

    win开, 缺待, 账挂 = set(), set(), set()
    for e in 事件:
        ref = e["ref"] or ""
        if e["kind"] == "开窗":
            win开.add(ref)
        elif e["kind"] == "关窗":
            win开.discard(ref)
        elif e["kind"] == "开缺":
            缺待.add(ref)
        elif e["kind"] == "关缺":
            缺待.discard(ref)
        elif e["kind"] == "挂账":
            账挂.add(ref)
        elif e["kind"] == "核销":
            账挂.discard(ref)

    全量 = client.get("/api/对读").json()
    assert win开 == {f"窗#{w['id']}" for w in 全量["开窗投影"]}
    assert 缺待 == {f"缺#{m['id']}" for m in 全量["待补漏喂"]}
    assert 账挂 == {f"账#{a['id']}" for a in 全量["未关闭账投影"]}
