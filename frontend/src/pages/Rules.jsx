import React, { useEffect, useState } from "react";
import { api } from "../api";

const VOICES = ["冷却钉档", "新阈即时"];

export default function Rules() {
  const [rules, setRules] = useState(null);
  const [report, setReport] = useState(null);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const load = () =>
    api("/温规")
      .then((d) => setRules(d.温规))
      .catch((e) => setErr(String(e.message || e)));
  const loadReport = () =>
    api("/对拍")
      .then((d) => setReport(d.对拍))
      .catch(() => {});
  useEffect(() => {
    load();
    loadReport();
  }, []);
  const save = async () => {
    setErr("");
    setMsg("");
    try {
      const body = {
        up_celsius: Number(rules.up_celsius),
        down_celsius: Number(rules.down_celsius),
        cool_seconds: Number(rules.cool_seconds),
        write_cost: Number(rules.write_cost),
        frozen: rules.frozen,
        up_rule_voice: rules.up_rule_voice,
      };
      const d = await api("/温规", { method: "POST", body: JSON.stringify(body) });
      setRules(d.温规);
      setMsg(
        `改规收档：听法 ${d.听法}｜改前档 ${d.改前?.档名} → 改后档 ${d.改后?.档名}｜剩余 ${d.改后?.剩余秒}s`
      );
      await loadReport();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };
  if (!rules)
    return (
      <div>
        <h1>温规</h1>
        {err && <div className="err">{err}</div>}
      </div>
    );
  return (
    <div>
      <h1>温规</h1>
      <p className="lead">
        升档阈、降档阈、冷却秒、单次写扣点。冷却未满时改升档阈，档位听谁：只听一种。
      </p>
      {err && <div className="err">{err}</div>}
      {msg && <div className="ok">{msg}</div>}
      <div className="grid">
        {[
          ["up_celsius", "升档阈℃"],
          ["down_celsius", "降档阈℃"],
          ["cool_seconds", "冷却秒"],
          ["write_cost", "写扣点"],
        ].map(([k, label]) => (
          <div className="card" key={k}>
            <h2>{label}</h2>
            <input
              value={rules[k]}
              onChange={(e) => setRules({ ...rules, [k]: e.target.value })}
            />
          </div>
        ))}
        <div className="card">
          <h2>冻结</h2>
          <select
            value={rules.frozen}
            onChange={(e) => setRules({ ...rules, frozen: e.target.value })}
          >
            <option value="否">否</option>
            <option value="是">是</option>
          </select>
        </div>
        <div className="card">
          <h2>升档阈听法</h2>
          <select
            data-testid="voice"
            value={rules.up_rule_voice || "冷却钉档"}
            onChange={(e) => setRules({ ...rules, up_rule_voice: e.target.value })}
          >
            {VOICES.map((v) => (
              <option key={v} value={v}>
                {v}
              </option>
            ))}
          </select>
          <div className="muted" style={{ marginTop: 6 }}>
            冷却钉档：剩余&gt;0 档位不松回全速；新阈即时：按最高温与新升档阈即时收档。
          </div>
        </div>
      </div>
      <div className="row">
        <button className="primary" onClick={save}>
          保存温规
        </button>
        <button onClick={() => { load(); loadReport(); }}>刷新</button>
      </div>
      {report && (
        <div className="card" style={{ marginTop: 12 }}>
          <h2>对拍</h2>
          <div className="muted">
            听法 {report.听法} · 冷却在滴 {report.冷却在滴 ? "是" : "否"} ·{" "}
            <span className={report.可核 ? "ok" : "bad"}>
              {report.可核 ? "可核" : "红"}
            </span>
          </div>
          <table>
            <thead>
              <tr>
                <th>格</th>
                <th>升档阈</th>
                <th>档名</th>
                <th>剩余秒</th>
                <th>最高℃</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>改前</td>
                <td>{report.改前?.升档阈}</td>
                <td>{report.改前?.档名}</td>
                <td>{report.改前?.剩余秒}</td>
                <td>{report.改前?.最高?.toFixed?.(1) ?? report.改前?.最高}</td>
              </tr>
              <tr>
                <td>改后</td>
                <td>{report.改后?.升档阈}</td>
                <td>{report.改后?.档名}</td>
                <td>{report.改后?.剩余秒}</td>
                <td>{report.改后?.最高?.toFixed?.(1) ?? report.改后?.最高}</td>
              </tr>
            </tbody>
          </table>
          {(report.旁证 || []).map((c, i) => (
            <div key={i} className={c.成 ? "ok" : "bad"}>
              旁证：{c.项} — {c.成 ? "支" : "缺"}
            </div>
          ))}
          {(report.红 || []).length > 0 && (
            <div className="bad">红：{report.红.join("；")}</div>
          )}
        </div>
      )}
    </div>
  );
}
