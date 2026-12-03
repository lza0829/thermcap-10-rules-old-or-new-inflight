import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Cool() {
  const [data, setData] = useState(null);
  const [report, setReport] = useState(null);
  const [sec, setSec] = useState(5);
  const [err, setErr] = useState("");
  const load = () =>
    Promise.all([api("/冷却").then(setData), api("/对拍").then((d) => setReport(d.对拍))]).catch(
      (e) => setErr(String(e.message || e))
    );
  useEffect(() => { load(); }, []);
  const tick = async () => {
    setErr("");
    try {
      await api("/冷却/滴答", { method: "POST", body: JSON.stringify({ seconds: Number(sec) }) });
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };
  const c = data?.冷却 || {};
  return (
    <div>
      <h1>冷却</h1>
      <p className="lead">冷却剩余秒走完，且温度够低时，才可能自动回到全速。</p>
      {err && <div className="err">{err}</div>}
      <div className="grid">
        <div className="card"><h2>剩余秒</h2><div className="metric" data-testid="remain">{c.remain_sec ?? "-"}</div></div>
        <div className="card"><h2>急冷标记</h2><div className="metric">{c.forced ?? "-"}</div></div>
        <div className="card"><h2>风扇</h2><div className="metric">{c.fan ?? "-"}</div></div>
        <div className="card"><h2>升档阈听法</h2><div className="metric" data-testid="voice">{report?.听法 ?? "-"}</div></div>
      </div>
      <div className="row">
        <input type="number" value={sec} onChange={(e) => setSec(e.target.value)} />
        <button className="primary" onClick={tick}>冷却滴答</button>
        <button onClick={load}>刷新</button>
      </div>
    </div>
  );
}
