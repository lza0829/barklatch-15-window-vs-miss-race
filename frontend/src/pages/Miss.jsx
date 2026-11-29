import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Miss() {
  const [rows, setRows] = useState([]);
  const [accounts, setAccounts] = useState([]);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");

  const load = async () => {
    setErr("");
    try {
      setRows(await api.miss());
      setAccounts(await api.unclosedAccounts());
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const close = async (id) => {
    setErr("");
    setMsg("");
    try {
      const res = await api.closeMiss({ ledger_id: id, note: "已补" });
      const 核销 = res.关缺回执?.核销账 || [];
      setMsg(核销.length ? `台账#${id} 已补，同笔核销未关闭账${核销.map((i) => `#${i}`).join("")}` : `台账#${id} 已补`);
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  return (
    <div className="page">
      <h1>漏喂台账</h1>
      <p className="sub">
        待补色即缺口未补。关窗先落时缺口挂未关闭账、露出「关窗未补」；缺口关闭前待补格不清，账不核销。
      </p>
      <div className="panel">
        <div className="row">
          <button className="ghost" onClick={load}>
            刷新
          </button>
        </div>
        {err && <div className="err">{err}</div>}
        {msg && <div className="ok">{msg}</div>}
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>板</th>
              <th>状态</th>
              <th>关窗未补</th>
              <th>详情</th>
              <th>开立</th>
              <th>关闭</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td className="mono">{r.id}</td>
                <td className="mono">{r.board_id}</td>
                <td>
                  <span className={`tag ${r.status === "待补" ? "tripped" : "open"}`}>{r.status}</span>
                </td>
                <td>
                  {r.关窗未补 ? <span className="chip">关窗未补 · 账#{r.未关闭账}</span> : "-"}
                </td>
                <td>{r.detail}</td>
                <td className="mono">{r.opened_at}</td>
                <td className="mono">{r.closed_at || "-"}</td>
                <td>
                  {r.status === "待补" && (
                    <button className="ghost" onClick={() => close(r.id)}>
                      关闭
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="panel">
        <h3>未关闭账 · {accounts.filter((a) => a.status === "挂账").length} 笔待核销</h3>
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>板</th>
              <th>缺</th>
              <th>状态</th>
              <th>缘由</th>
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
                <td>
                  <span className={`tag ${a.status === "挂账" ? "tripped" : "open"}`}>{a.status}</span>
                </td>
                <td>{a.detail}</td>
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
