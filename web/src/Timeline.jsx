import { useEffect, useRef, useState } from "react";
import { SAT_COLOR, fmt } from "./insights.js";

const MON = ["січ", "лют", "бер", "кві", "тра", "чер", "лип", "сер", "вер", "жов", "лис", "гру"];
const DAY = 86400000;

// Ширина елемента в реальних пікселях: графік малюється саме в ній, тож шрифти не стискаються разом із вікном.
function useWidth(ref, fallback) {
  const [w, setW] = useState(fallback);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setW(Math.max(320, Math.floor(el.clientWidth))));
    ro.observe(el);
    setW(Math.max(320, Math.floor(el.clientWidth)));
    return () => ro.disconnect();
  }, [ref]);
  return w;
}

// Вісь часу двома окремими рядками: місяці (з кроком, який підбирається під ширину) і роки.
function timeAxis(t0, t1, x, fs, W, L, R) {
  const innerW = W - L - R;
  const pxPerMonth = innerW / Math.max((t1 - t0) / (30.44 * DAY), 0.5);
  const need = fs * 3.4;
  const step = [1, 2, 3, 6, 12].find((s) => s * pxPerMonth >= need) ?? 12;
  const months = [];
  const d0 = new Date(t0);
  let y = d0.getUTCFullYear(), m = d0.getUTCMonth();
  for (;;) {
    const t = Date.UTC(y, m, 1);
    if (t > t1) break;
    if (t >= t0) months.push({ t, y, m, label: m % step === 0 });
    m += 1;
    if (m > 11) { m = 0; y += 1; }
  }
  const years = [];
  for (let yy = d0.getUTCFullYear(); yy <= new Date(t1).getUTCFullYear(); yy++) {
    const a = Math.max(Date.UTC(yy, 0, 1), t0), b = Math.min(Date.UTC(yy + 1, 0, 1), t1);
    years.push({ y: yy, a: x(a), b: x(b), start: Date.UTC(yy, 0, 1) });
  }
  return { months, years };
}

// Ряд у часі. Клік по порожньому місцю графіка (чи кнопка «збільшити») відкриває його на весь екран;
// клік по точці вибирає знімок.
function Chart({ items, events, sel, onSelect, H, fs, onBackgroundClick }) {
  const box = useRef(null);
  const W = useWidth(box, 900);
  const L = 50, R = 16, T = 32, B = 84;
  const ts = items.map((i) => Date.parse(i.start));
  const t0 = Math.min(...ts), t1 = Math.max(...ts);
  const vmax = Math.max(1, ...items.map((i) => i.window.mean_excess ?? 0)) * 1.1;
  const x = (t) => L + (t1 > t0 ? ((t - t0) / (t1 - t0)) * (W - L - R) : 0);
  const y = (v) => H - B - (v / vmax) * (H - T - B);
  const { months, years } = timeAxis(t0, t1, x, fs, W, L, R);
  const ticks = [0, 2, 4, 6, 8, 10, 15, 20].filter((v) => v <= vmax);
  const bw = Math.min(10, Math.max(2, ((W - L - R) / Math.max((t1 - t0) / DAY, 1)) * 1.2));
  const yMonth = H - B + 40, yYear = H - B + 64;
  const sk = sel ?? -1;
  return (
    <div ref={box} style={{ width: "100%" }}>
      <svg width={W} height={H} className="chart" role="img" aria-label="Перевищення шуму у часі" onClick={onBackgroundClick}>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} className="gridl" />
            <text x={L - 6} y={y(v) + 4} fontSize={fs} textAnchor="end" className="axis">{v}</text>
          </g>
        ))}
        {months.map((mo) => (
          <g key={mo.t}>
            <line x1={x(mo.t)} x2={x(mo.t)} y1={T} y2={H - B} className={mo.m === 0 ? "gridy" : "gridm"} />
            {mo.label && (
              <>
                <line x1={x(mo.t)} x2={x(mo.t)} y1={H - B + 26} y2={H - B + 31} className="tick" />
                <text x={x(mo.t)} y={yMonth} fontSize={fs} textAnchor="middle" className="axis">{MON[mo.m]}</text>
              </>
            )}
          </g>
        ))}
        {years.map((yr) => (
          <g key={yr.y}>
            <line x1={Math.max(yr.a, L)} x2={Math.max(yr.a, L)} y1={H - B + 46} y2={H - B + 72} className="gridy" />
            {yr.b - yr.a > fs * 3.2 && (
              <text x={(yr.a + yr.b) / 2} y={yYear} fontSize={fs + 1} fontWeight="700" textAnchor="middle" className="axis">{yr.y}</text>
            )}
          </g>
        ))}
        {/* смуга FIRMS (оранжеві прямокутники) під графіком */}
        <text x={L - 6} y={H - B + 17} fontSize={fs - 1} textAnchor="end" fill="#ff9d2e">FIRMS</text>
        {(events?.firms_daily ?? []).map((d) => {
          const t = Date.parse(d.date);
          return t >= t0 && t <= t1 ? (
            <rect key={`f${d.date}`} x={x(t) - bw / 2} y={H - B + 4} width={bw} height={18} fill="#ff9d2e" opacity={d.frp_max > 50 ? 1 : 0.7}>
              <title>{`FIRMS ${d.date}: детекцій ${d.n}, макс. потужність ${d.frp_max} МВт`}</title>
            </rect>
          ) : null;
        })}
        {/* ACLED (трикутники) угорі */}
        {(events?.acled ?? []).length > 0 && <text x={L - 6} y={T - 12} fontSize={fs - 1} textAnchor="end" fill="#222">ACLED</text>}
        {(events?.acled ?? []).map((e) => {
          const t = Date.parse(e.date);
          return t >= t0 && t <= t1 ? (
            <path key={`a${e.id}`} d={`M${x(t) - 6},${T - 6} L${x(t) + 6},${T - 6} L${x(t)},${T - 18} Z`} fill="#222">
              <title>{`ACLED ${e.date}: ${e.type} / ${e.sub}, ${e.dist_km} км від точки`}</title>
            </path>
          ) : null;
        })}
        <polyline fill="none" stroke="#9a9a9a" strokeWidth="1.2" points={items.map((i, k) => `${x(ts[k])},${y(i.window.mean_excess ?? 0)}`).join(" ")} />
        {items.map((i, k) => (
          <circle
            key={i.id} cx={x(ts[k])} cy={y(i.window.mean_excess ?? 0)} r={k === sk ? 8 : 5}
            fill={SAT_COLOR[i.sat] ?? "#999"} stroke={k === sk ? "#000" : "#fff"} strokeWidth="2"
            style={{ cursor: "pointer" }}
            onClick={(e) => { e.stopPropagation(); onSelect(k); }}
          >
            <title>{`${i.start.slice(0, 10)} ${i.sat}: ${fmt(i.window.mean_excess)} дБ`}</title>
          </circle>
        ))}
        {sk >= 0 && items[sk] && (() => {
          const cx = x(ts[sk]);
          const txt = items[sk].start.slice(0, 10);
          const anchor = cx > W - 90 ? "end" : cx < L + 60 ? "start" : "middle";
          return <text x={cx} y={Math.max(T + 4, y(items[sk].window.mean_excess ?? 0) - 14)} fontSize={fs} fontWeight="700" textAnchor={anchor} className="axis">{txt}</text>;
        })()}
        <text x="4" y={T + 12} fontSize={fs} className="axis">дБ</text>
      </svg>
    </div>
  );
}

export default function Timeline({ items, events, sel, onSelect }) {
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
          <span style={{ color: "#222" }}>▲ ACLED: бойові події в радіусі {events.acled_radius_km} км</span>
        </>
      )}
    </p>
  );
  const bigH = Math.max(380, Math.min(620, (typeof window !== "undefined" ? window.innerHeight : 800) - 230));
  return (
    <section className="card">
      <div className="cardhead">
        <h2>Ряд у часі</h2>
        <button className="ghost" onClick={() => setBig(true)} title="Відкрити на весь екран">⤢ збільшити</button>
      </div>
      <Chart items={items} events={events} sel={sel} onSelect={onSelect} H={310} fs={12}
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
            <Chart items={items} events={events} sel={sel} onSelect={onSelect} H={bigH} fs={14}
                   onBackgroundClick={() => {}} />
            {legend}
          </div>
        </div>
      )}
    </section>
  );
}
