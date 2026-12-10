import { useEffect, useState } from "react";
import { SAT_COLOR, fmt } from "./insights.js";

// Ряд у часі. Клік по порожньому місцю графіка (чи кнопка «збільшити») відкриває його на весь екран;
// клік по точці вибирає знімок.
function Chart({ items, event, events, sel, onSelect, W, H, fs, onBackgroundClick }) {
  const L = 46, R = 14, T = 30, B = 58;
  const ts = items.map((i) => Date.parse(i.start));
  const t0 = Math.min(...ts), t1 = Math.max(...ts);
  const vmax = Math.max(1, ...items.map((i) => i.window.mean_excess ?? 0)) * 1.1;
  const x = (t) => L + (t1 > t0 ? ((t - t0) / (t1 - t0)) * (W - L - R) : 0);
  const y = (v) => H - B - (v / vmax) * (H - T - B);
  const ev = event ? Date.parse(event) : null;
  const months = [];
  let cur = new Date(Date.UTC(new Date(t0).getUTCFullYear(), new Date(t0).getUTCMonth() + 1, 1));
  while (cur.getTime() < t1) {
    months.push(new Date(cur));
    cur = new Date(Date.UTC(cur.getUTCFullYear(), cur.getUTCMonth() + 1, 1));
  }
  const labelEvery = W > 1100 ? 1 : 3;
  const ticks = [0, 2, 4, 6, 8, 10].filter((v) => v <= vmax);
  const bw = Math.max(3, ((W - L - R) / Math.max((t1 - t0) / 86400000, 1)) * 1.4);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="chart" role="img" aria-label="Перевищення шуму у часі" onClick={onBackgroundClick}>
      {ticks.map((v) => (
        <g key={v}>
          <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} className="gridl" />
          <text x={L - 6} y={y(v) + 4} fontSize={fs} textAnchor="end" className="axis">{v}</text>
        </g>
      ))}
      {months.map((m, k) => (
        <g key={m.toISOString()}>
          <line x1={x(m.getTime())} x2={x(m.getTime())} y1={T} y2={H - B} className="gridm" />
          {(m.getUTCMonth() % labelEvery === 0 || labelEvery === 1) && (
            <text x={x(m.getTime())} y={H - B + 34} fontSize={fs} textAnchor="middle" className="axis">
              {m.toISOString().slice(0, 7)}
            </text>
          )}
        </g>
      ))}
      {ev !== null && ev >= t0 && ev <= t1 && (
        <g>
          <line x1={x(ev)} x2={x(ev)} y1={T - 8} y2={H - B} stroke="#ff3860" strokeWidth="1.5" strokeDasharray="5 4" />
          <text x={x(ev) - 5} y={T + 6} fontSize={fs} textAnchor="end" fill="#ff3860">подія {event}</text>
        </g>
      )}
      {/* смуга FIRMS (оранжеві прямокутники) під графіком */}
      <text x={L - 6} y={H - B + 16} fontSize={fs - 1} textAnchor="end" fill="#ff9d2e">FIRMS</text>
      {(events?.firms_daily ?? []).map((d) => {
        const t = Date.parse(d.date);
        return t >= t0 && t <= t1 ? (
          <rect key={`f${d.date}`} x={x(t) - bw / 2} y={H - B + 4} width={bw} height={18} fill="#ff9d2e" opacity={d.frp_max > 50 ? 1 : 0.7}>
            <title>{`FIRMS ${d.date}: детекцій ${d.n}, макс. потужність ${d.frp_max} МВт`}</title>
          </rect>
        ) : null;
      })}
      {/* ACLED (трикутники) угорі */}
      {(events?.acled ?? []).length > 0 && <text x={L - 6} y={T - 12} fontSize={fs - 1} textAnchor="end" fill="#e8f1f2">ACLED</text>}
      {(events?.acled ?? []).map((e) => {
        const t = Date.parse(e.date);
        return t >= t0 && t <= t1 ? (
          <path key={`a${e.id}`} d={`M${x(t) - 6},${T - 6} L${x(t) + 6},${T - 6} L${x(t)},${T - 18} Z`} fill="#e8f1f2">
            <title>{`ACLED ${e.date}: ${e.type} / ${e.sub}, ${e.dist_km} км від точки`}</title>
          </path>
        ) : null;
      })}
      <polyline fill="none" stroke="#51606a" strokeWidth="1.2" points={items.map((i, k) => `${x(ts[k])},${y(i.window.mean_excess ?? 0)}`).join(" ")} />
      {items.map((i, k) => (
        <circle
          key={i.id} cx={x(ts[k])} cy={y(i.window.mean_excess ?? 0)} r={k === sel ? 8 : 5}
          fill={SAT_COLOR[i.sat] ?? "#999"} stroke={k === sel ? "#fff" : "#06080b"} strokeWidth="2"
          style={{ cursor: "pointer" }}
          onClick={(e) => { e.stopPropagation(); onSelect(k); }}
        >
          <title>{`${i.start.slice(0, 10)} ${i.sat}: ${fmt(i.window.mean_excess)} дБ`}</title>
        </circle>
      ))}
      <text x="4" y={T - 12} fontSize={fs} className="axis">дБ</text>
    </svg>
  );
}

export default function Timeline({ items, event, events, sel, onSelect }) {
  const [big, setBig] = useState(false);
  useEffect(() => {
    if (!big) return;
    const onKey = (e) => e.key === "Escape" && setBig(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [big]);
  if (items.length < 2) return null;
  const legend = (
    <p className="muted legend">
      {["S1A", "S1C", "S1D"].map((s) => <span key={s} style={{ color: SAT_COLOR[s] }}>● {s}</span>)}
      {events && (
        <>
          <span style={{ color: "#ff9d2e" }}>▮ NASA FIRMS: дні з тепловими аномаліями в радіусі {events.firms_radius_km} км</span>
          <span style={{ color: "#e8f1f2" }}>▲ ACLED: бойові події в радіусі {events.acled_radius_km} км</span>
        </>
      )}
    </p>
  );
  return (
    <section className="card">
      <div className="cardhead">
        <h2>Ряд у часі</h2>
        <button className="ghost" onClick={() => setBig(true)} title="Відкрити на весь екран">⤢ збільшити</button>
      </div>
      <Chart items={items} event={event} events={events} sel={sel} onSelect={onSelect} W={960} H={300} fs={12}
             onBackgroundClick={() => setBig(true)} />
      {legend}
      <p className="muted">Клік по точці відкриває знімок, клік по порожньому місцю збільшує графік. {events?.acled_note}</p>
      {big && (
        <div className="modal" onClick={() => setBig(false)}>
          <div className="modalbody" onClick={(e) => e.stopPropagation()}>
            <div className="cardhead">
              <h2>Ряд у часі</h2>
              <button className="ghost" onClick={() => setBig(false)}>✕ закрити (Esc)</button>
            </div>
            <Chart items={items} event={event} events={events} sel={sel} onSelect={onSelect} W={1500} H={620} fs={15}
                   onBackgroundClick={() => {}} />
            {legend}
          </div>
        </div>
      )}
    </section>
  );
}
