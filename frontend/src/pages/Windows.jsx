import React, { useEffect, useState } from "react";
import { api } from "../api";

function 关窗回执文(r) {
  if (!r) return "";
  if (r.结果 === "打回") return `打回 · 窗保持开窗 · 桶#${r.桶}`;
  if (r.碰撞) return `成 · 挂未关闭账${(r.未关闭账 || []).map((i) => `#${i}`).join("")} · 桶#${r.桶}`;
  return "成 · 无碰撞";
}

export default function Windows() {
  const [rows, setRows] = useState([]);
  const [bucket, setBucket] = useState([]);
  const [accounts, setAccounts] = useState([]);
  const [receipts, setReceipts] = useState({});
  const [err, setErr] = useState("");

  const load = async () => {
    setErr("");
    try {
      setRows(await api.windows());
      setBucket(await api.collisionBucket());
      setAccounts(await api.unclosedAccounts());
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const 关窗 = async (boardId) => {
    setErr("");
    try {
      const res = await api.recover({ board_id: boardId, reason: "复位窗页关窗" });
      setReceipts((m) => ({ ...m, [boardId]: 关窗回执文(res.关窗回执) }));
    } catch (e) {
      setReceipts((m) => ({ ...m, [boardId]: `打回 · ${e.message}` }));
    }
    await load();
  };

  return (
    <div className="page">
      <h1>复位窗</h1>
      <p className="sub">
        开窗灯亮即禁写。关窗与关缺叠发按板规一锤定音：关窗优先挂未关闭账；关缺优先则打回关窗。对撞瞬间不问人。
      </p>
      <div className="panel">
        <div className="row">
          <button className="ghost" onClick={load}>
            刷新
          </button>
        </div>
        {err && <div className="err">{err}</div>}
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>板</th>
              <th>开窗灯</th>
              <th>禁写</th>
              <th>开窗</th>
              <th>关窗</th>
              <th>关窗回执</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td className="mono">{r.id}</td>
                <td className="mono">{r.board_id}</td>
                <td>
                  <span className={`light ${r.status === "开窗" ? "on" : "off"}`} />
                  <span className={`tag ${r.status === "开窗" ? "tripped" : "open"}`}>{r.status}</span>
                </td>
                <td className="mono">{r.forbid_write ? "是" : "否"}</td>
                <td className="mono">{r.opened_at}</td>
                <td className="mono">{r.closes_at || "-"}</td>
                <td className="mono">{receipts[r.board_id] || "-"}</td>
                <td>
                  {r.status === "开窗" && (
                    <button className="ghost" onClick={() => 关窗(r.board_id)}>
                      关窗
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="panel">
        <h3>窗缺碰撞桶 · {bucket.length}</h3>
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>板</th>
              <th>窗</th>
              <th>缺</th>
              <th>规则</th>
              <th>胜</th>
              <th>负方回执</th>
              <th>账</th>
              <th>时间</th>
            </tr>
          </thead>
          <tbody>
            {bucket.map((b) => (
              <tr key={b.id}>
                <td className="mono">{b.id}</td>
                <td className="mono">{b.board_id}</td>
                <td className="mono">{b.window_id ?? "-"}</td>
                <td className="mono">{b.ledger_id ?? "-"}</td>
                <td>{b.rule}</td>
                <td>
                  <span className={`tag ${b.winner === "关窗" ? "open" : "tripped"}`}>{b.winner}</span>
                </td>
                <td>{b.loser_receipt}</td>
                <td className="mono">{b.account_id ?? "-"}</td>
                <td className="mono">{b.at}</td>
              </tr>
            ))}
            {!bucket.length && (
              <tr>
                <td colSpan={9}>无对撞记录</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <div className="panel">
        <h3>未关闭账 · {accounts.filter((a) => a.status === "挂账").length} 笔挂着</h3>
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>板</th>
              <th>缺</th>
              <th>窗</th>
              <th>状态</th>
              <th>开立</th>
              <th>核销</th>
            </tr>
          </thead>
          <tbody>
            {accounts.map((a) => (
              <tr key={a.id}>
                <td className="mono">{a.id}</td>
                <td className="mono">{a.board_id}</td>
                <td className="mono">{a.ledger_id}</td>
                <td className="mono">{a.window_id ?? "-"}</td>
                <td>
                  <span className={`tag ${a.status === "挂账" ? "tripped" : "open"}`}>{a.status}</span>
                </td>
                <td className="mono">{a.opened_at}</td>
                <td className="mono">{a.settled_at || "-"}</td>
              </tr>
            ))}
            {!accounts.length && (
              <tr>
                <td colSpan={7}>无未关闭账</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
