import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Align() {
  const [data, setData] = useState(null);
  const [events, setEvents] = useState([]);
  const [err, setErr] = useState("");

  const load = async () => {
    setErr("");
    try {
      setData(await api.align());
      setEvents(await api.events());
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="page">
      <h1>对读屏</h1>
      <p className="sub">板卡闩态、开窗投影、待补漏喂、碰撞桶、未关闭账与事件痕同屏互证；只读已落定状态。</p>
      <div className="panel">
        <div className="row">
          <button className="ghost" onClick={load}>
            刷新对读
          </button>
        </div>
        {err && <div className="err">{err}</div>}
      </div>
      {data && (
        <>
          <div className="panel">
            <h3>板卡投影</h3>
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>名称</th>
                  <th>闩态</th>
                  <th>世代</th>
                  <th>开窗</th>
                  <th>待补</th>
                  <th>挂账</th>
                </tr>
              </thead>
              <tbody>
                {data.板卡投影?.map((b) => (
                  <tr key={b.id}>
                    <td className="mono">{b.id}</td>
                    <td>{b.name}</td>
                    <td>
                      <span className={`tag ${b.latch_state === "开闩" ? "open" : "tripped"}`}>{b.latch_state}</span>
                    </td>
                    <td className="mono">{b.feed_generation}</td>
                    <td className="mono">{b.开窗数 ?? "-"}</td>
                    <td className="mono">{b.待补数 ?? "-"}</td>
                    <td className="mono">{b.挂账数 ?? "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="panel">
            <h3>开窗投影 · {data.开窗投影?.length || 0}</h3>
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>板</th>
                  <th>禁写</th>
                  <th>开窗</th>
                </tr>
              </thead>
              <tbody>
                {(data.开窗投影 || []).map((w) => (
                  <tr key={w.id}>
                    <td className="mono">{w.id}</td>
                    <td className="mono">{w.board_id}</td>
                    <td className="mono">{w.forbid_write ? "是" : "否"}</td>
                    <td className="mono">{w.opened_at}</td>
                  </tr>
                ))}
                {!data.开窗投影?.length && (
                  <tr>
                    <td colSpan={4}>无开窗</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <div className="panel">
            <h3>待补漏喂 · {data.待补漏喂?.length || 0}</h3>
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>板</th>
                  <th>详情</th>
                </tr>
              </thead>
              <tbody>
                {(data.待补漏喂 || []).map((m) => (
                  <tr key={m.id}>
                    <td className="mono">{m.id}</td>
                    <td className="mono">{m.board_id}</td>
                    <td>{m.detail}</td>
                  </tr>
                ))}
                {!data.待补漏喂?.length && (
                  <tr>
                    <td colSpan={3}>无待补</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <div className="panel">
            <h3>碰撞桶投影 · {data.碰撞桶投影?.length || 0}</h3>
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>板</th>
                  <th>规则</th>
                  <th>胜</th>
                  <th>负方回执</th>
                  <th>账</th>
                  <th>时间</th>
                </tr>
              </thead>
              <tbody>
                {(data.碰撞桶投影 || []).map((b) => (
                  <tr key={b.id}>
                    <td className="mono">{b.id}</td>
                    <td className="mono">{b.board_id}</td>
                    <td>{b.rule}</td>
                    <td>{b.winner}</td>
                    <td>{b.loser_receipt}</td>
                    <td className="mono">{b.account_id ?? "-"}</td>
                    <td className="mono">{b.at}</td>
                  </tr>
                ))}
                {!data.碰撞桶投影?.length && (
                  <tr>
                    <td colSpan={7}>无对撞</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <div className="panel">
            <h3>未关闭账投影 · {data.未关闭账投影?.length || 0}</h3>
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>板</th>
                  <th>缺</th>
                  <th>开立</th>
                </tr>
              </thead>
              <tbody>
                {(data.未关闭账投影 || []).map((a) => (
                  <tr key={a.id}>
                    <td className="mono">{a.id}</td>
                    <td className="mono">{a.board_id}</td>
                    <td className="mono">{a.ledger_id}</td>
                    <td className="mono">{a.opened_at}</td>
                  </tr>
                ))}
                {!data.未关闭账投影?.length && (
                  <tr>
                    <td colSpan={4}>无挂账</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <div className="panel">
            <h3>事件痕 · 窗缺交错</h3>
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>类型</th>
                  <th>引用</th>
                  <th>详情</th>
                  <th>时间</th>
                </tr>
              </thead>
              <tbody>
                {events.map((e) => (
                  <tr key={e.id}>
                    <td className="mono">{e.id}</td>
                    <td>{e.kind}</td>
                    <td className="mono">{e.ref || "-"}</td>
                    <td>{e.detail}</td>
                    <td className="mono">{e.at}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
