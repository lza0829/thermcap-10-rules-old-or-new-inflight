import React, { useEffect, useState } from "react";
import { api } from "../api";

const TIERS = ["全速", "降频", "只读", "停写"];

export default function Tier() {
  const [tier, setTier] = useState("");
  const [report, setReport] = useState(null);
  const [err, setErr] = useState("");
  const load = () =>
    Promise.all([api("/档位").then((d) => setTier(d.档位)), api("/对拍").then((d) => setReport(d.对拍))])
      .catch((e) => setErr(String(e.message || e)));
  useEffect(() => { load(); }, []);
  const setManual = async (t) => {
    setErr("");
    try {
      await api("/档位/手动", { method: "POST", body: JSON.stringify({ tier: t }) });
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };
  return (
    <div>
      <h1>档位</h1>
      <p className="lead">全速、降频、只读、停写。手动改档在温规未冻结时可做。</p>
      {err && <div className="err">{err}</div>}
      <div className="card">
        <h2>当前档位</h2>
        <div className="metric" data-testid="tier">{tier || "-"}</div>
        <div className="muted" style={{ marginTop: 8 }} data-testid="voice">
          听法 {report?.听法 ?? "-"} · 冷却剩余 {report?.改后?.剩余秒 ?? "-"}s · 最高 {report?.改后?.最高?.toFixed?.(1) ?? "-"}℃ · 升档阈 {report?.改后?.升档阈 ?? "-"}
        </div>
      </div>
      <div className="row">
        {TIERS.map((t) => (
          <button key={t} className={t === tier ? "primary" : ""} onClick={() => setManual(t)}>{t}</button>
        ))}
        <button onClick={load}>刷新</button>
      </div>
    </div>
  );
}
