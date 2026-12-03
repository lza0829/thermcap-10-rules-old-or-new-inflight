import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Trail() {
  const [data, setData] = useState(null);
  const [report, setReport] = useState(null);
  const [err, setErr] = useState("");
  const load = () =>
    Promise.all([api("/烫迹").then(setData), api("/对拍").then((d) => setReport(d.对拍))]).catch(
      (e) => setErr(String(e.message || e))
    );
  useEffect(() => { load(); }, []);
  return (
    <div>
      <h1>烫迹</h1>
      <p className="lead">升档、降档、许写、加压、急冷事件流水。</p>
      {err && <div className="err">{err}</div>}
      {report && (
        <div className="card" style={{ marginBottom: 12 }}>
          <h2>改规/改档旁证</h2>
          <div className="muted" data-testid="voice">听法 {report.听法}</div>
          {(report.旁证 || []).map((c, i) => (
            <div key={i} className={c.成 ? "ok" : "bad"}>
              旁证：{c.项} — {c.成 ? "支" : "缺"}
            </div>
          ))}
          {(report.红 || []).length > 0 && <div className="bad">红：{report.红.join("；")}</div>}
        </div>
      )}
      <div className="card">
        <table>
          <thead><tr><th>种类</th><th>详情</th><th>时间</th></tr></thead>
          <tbody>
            {(data?.事件 || []).map((r) => (
              <tr key={r.id}><td>{r.kind}</td><td>{r.detail}</td><td>{r.at}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="row"><button onClick={load}>刷新</button></div>
    </div>
  );
}
