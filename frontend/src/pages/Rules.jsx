import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Rules() {
  const [rows, setRows] = useState([]);
  const [events, setEvents] = useState([]);
  const [key, setKey] = useState("reset_window_sec");
  const [value, setValue] = useState("20");
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");

  const load = async () => {
    setErr("");
    try {
      setRows(await api.settings());
      setEvents(await api.events());
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const save = async () => {
    setErr("");
    setMsg("");
    try {
      await api.setSetting({ key, value });
      setMsg("板规已写");
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  const 碰撞规则 = rows.find((r) => r.key === "窗缺碰撞规则")?.value || "关窗优先";
  const 切规则 = async (rule) => {
    setErr("");
    setMsg("");
    try {
      await api.setSetting({ key: "窗缺碰撞规则", value: rule });
      setMsg(`窗缺碰撞规则 → ${rule}`);
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  return (
    <div className="page">
      <h1>板规</h1>
      <p className="sub">默认超时、复位窗长、漏喂是否自动开立。窗缺碰撞规则钉死默认「关窗优先」，可切对侧臂验另一套结论。</p>
      <div className="panel">
        <h3>窗缺碰撞规则 · 当前 {碰撞规则}</h3>
        <div className="row">
          <button className={碰撞规则 === "关窗优先" ? "" : "ghost"} onClick={() => 切规则("关窗优先")}>
            关窗优先 · 挂未关闭账
          </button>
          <button className={碰撞规则 === "关缺优先" ? "" : "ghost"} onClick={() => 切规则("关缺优先")}>
            关缺优先 · 打回关窗
          </button>
        </div>
        <p className="sub" style={{ margin: 0 }}>
          关窗优先：关窗落成，缺口挂未关闭账，待补格不清。关缺优先：关窗回执失败、窗保持开窗，碰撞桶记打回不记双成。
        </p>
      </div>
      <div className="panel">
        <div className="row">
          <input value={key} onChange={(e) => setKey(e.target.value)} />
          <input value={value} onChange={(e) => setValue(e.target.value)} />
          <button onClick={save}>写入</button>
          <button className="ghost" onClick={load}>
            刷新
          </button>
        </div>
        {err && <div className="err">{err}</div>}
        {msg && <div className="ok">{msg}</div>}
        <table>
          <thead>
            <tr>
              <th>键</th>
              <th>值</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.key}>
                <td className="mono">{r.key}</td>
                <td className="mono">{r.value}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="panel">
        <h3>事件旁读</h3>
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>类型</th>
              <th>详情</th>
              <th>时间</th>
            </tr>
          </thead>
          <tbody>
            {events.map((e) => (
              <tr key={e.id}>
                <td className="mono">{e.id}</td>
                <td>{e.kind}</td>
                <td>{e.detail}</td>
                <td className="mono">{e.at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
