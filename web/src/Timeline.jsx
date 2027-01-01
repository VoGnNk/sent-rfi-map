import { EN, tr } from "./i18n.js";
import { useEffect, useRef, useState } from "react";
import { SAT_COLOR, day, fmt, nice, strikeNear } from "./insights.js";
import { Term } from "./terms.jsx";
import { FullButton, useFull } from "./useFull.jsx";

const MON = EN ? ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"] : ["січ", "лют", "бер", "кві", "тра", "чер", "лип", "сер", "вер", "жов", "лис", "гру"];
const DAY = 864e5;

// Ширина елемента в пікселях: графік малюється в ній, тож підписи не стискаються.
export function useWidth(fallback = 800) {
  const ref = useRef(null);
  const [w, setW] = useState(fallback), [h, setH] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const f = () => { setW(Math.max(280, Math.floor(el.clientWidth))); setH(Math.floor(el.clientHeight)); };
    const ro = new ResizeObserver(f);
    ro.observe(el); f();
    return () => ro.disconnect();
  }, []);
  return [ref, w, h];
}

export function months(t0, t1, pxPerMonth, need = 40) {
  const step = [1, 2, 3, 6, 12].find((s) => s * pxPerMonth >= need) ?? 12, out = [];
  const d = new Date(t0);
  let y = d.getUTCFullYear(), m = d.getUTCMonth();
  for (;;) {
    const t = Date.UTC(y, m, 1);
    if (t > t1) return out;
    if (t >= t0 && m % step === 0) out.push({ t, label: m === 0 || !out.length ? `${MON[m]} ${y}` : MON[m], year: m === 0 });
    if (++m > 11) { m = 0; y++; }
  }
}

export default function Timeline({ items, events, strikes, sel, onSelect, thumb, onOpen }) {
  const [box, boxW, boxH] = useWidth(), full = useFull(), W = full.on ? Math.max(900, boxW) : boxW; // на телефоні повний графік ширший за екран і гортається вбік
  const [hov, setHov] = useState(null);
  useEffect(() => { const el = box.current; if (full.on && el) el.scrollLeft = (el.scrollWidth * sel) / items.length - el.clientWidth / 2; }, [full.on]); // eslint-disable-line
  if (items.length < 2) return null;
  const H = full.on ? Math.max(220, boxH) : 300, L = 34, R = 14, T = 34, B = 64;
  const ts = items.map((i) => Date.parse(i.start)), t0 = ts[0] - 6 * DAY, t1 = Math.max(ts[ts.length - 1], ...(strikes ?? []).map((s) => Date.parse(s.night))) + 6 * DAY;
  const vmax = Math.max(5, ...items.map((i) => i.window.mean_excess ?? 0)) * 1.08;
  const x = (t) => L + ((t - t0) / (t1 - t0)) * (W - L - R), y = (v) => H - B - (v / vmax) * (H - T - B);
  const mo = months(t0, t1, (W - L - R) / ((t1 - t0) / (30.44 * DAY)), 46);
  const nearest = (e) => {
    const r = e.currentTarget.getBoundingClientRect(), px = e.clientX - r.left;
    let k = 0;
    ts.forEach((t, i) => { if (Math.abs(x(t) - px) < Math.abs(x(ts[k]) - px)) k = i; });
    return k;
  };
  const show = hov ?? sel, it = items[show], cx = x(ts[show]), cy = y(it.window.mean_excess ?? 0);
  const label = `${nice(day(it))}, ${it.sat}: ${fmt(it.window.mean_excess)} ${tr("дБ", "dB")}`;
  const near = strikeNear(it, strikes);
  const acled = strikes?.length ? [] : (events?.acled ?? []).filter((e) => Date.parse(e.date) >= t0 && Date.parse(e.date) <= t1);
  return (
    <section className={`block${full.on ? " fsview tlfull" : ""}`} data-tour="timeline" ref={full.ref}>
      <div className="tlhead"><div>
      <h2>{tr("Як змінювалося перевищення", "How the excess changed")}</h2>
      <p className="sub">{tr("Кожна точка це один знімок. Що вище точка, то сильніше засвічено ділянку. Натисніть, щоб відкрити знімок.", "Each dot is one image. The higher the dot, the more the area is lit up. Click to open the image.")}</p>
      <p className="readout">{label}{near && `. ${near.hit ? tr("Удар по мосту", "Strike on the bridge") : tr("Атака поруч", "Attack nearby")}, ${tr("ніч на", "night into")} ${nice(near.night)}`}</p></div>
        {full.on ? <div className="tlside">
          <img src={thumb(it)} alt={`${tr("Знімок", "Image")} ${nice(day(it))}`} width="120" height="120" />
          <div><button className="close" onClick={() => full.close()}>{tr("Закрити", "Close")}</button><button className="fsbtn" onClick={() => full.close(onOpen)}>{tr("До знімка", "Go to image")}</button></div>
        </div> : <FullButton onClick={full.open} />}
      </div>
      <div ref={box} className="chartbox">
        <svg width={W} height={H} role="img" aria-label={tr("Перевищення на кожному знімку в часі", "Excess in each image over time")}
             onMouseMove={(e) => setHov(nearest(e))} onMouseLeave={() => setHov(null)} onClick={(e) => onSelect(nearest(e))} style={{ cursor: "pointer" }}>
          {[0, 2, 4, 6, 8, 10, 15].filter((v) => v < vmax).map((v) => (
            <g key={v}><line x1={L} x2={W - R} y1={y(v)} y2={y(v)} className={v ? "grid" : "base"} /><text x={L - 7} y={y(v) + 4} textAnchor="end">{v}</text></g>
          ))}
          <text x={2} y={T - 16}>{tr("дБ", "dB")}</text>
          {mo.map((m) => <g key={m.t}><line x1={x(m.t)} x2={x(m.t)} y1={H - B} y2={H - B + 6} className="base" /><text x={x(m.t)} y={H - B + 20} textAnchor="middle" fontWeight={m.year ? 700 : 400}>{m.label}</text></g>)}
          {(strikes ?? []).map((s) => {
            const sx = x(Date.parse(s.night));
            return (
              <g key={s.night} className={s.hit ? "strike hit" : "strike"}>
                <line x1={sx} x2={sx} y1={T - 8} y2={H - B} />
                <path d={`M${sx - 5},${T - 18}h10l-5,10z`} />
              </g>
            );
          })}
          {acled.map((e) => { const ax = x(Date.parse(e.date)); return <path key={e.id} d={`M${ax - 5},${T - 18}h10l-5,10z`} fill="#7d8990"><title>{`${nice(e.date)}, ${fmt(e.dist_km, 0)} ${tr("км від місця", "km from the place")}`}</title></path>; })}
          {(events?.firms_daily ?? []).map((d) => {
            const t = Date.parse(d.date);
            return t >= t0 && t <= t1 ? <rect key={d.date} x={x(t) - 1.5} y={H - 24} width="3" height="14" className="fire"><title>{`${nice(d.date)}: ${tr("теплових точок", "heat points")} ${d.n}`}</title></rect> : null;
          })}
          <polyline className="trend" points={items.map((i, k) => `${x(ts[k])},${y(i.window.mean_excess ?? 0)}`).join(" ")} />
          {items.map((i, k) => <circle key={i.id} cx={x(ts[k])} cy={y(i.window.mean_excess ?? 0)} r={(k === sel ? 7 : 4.5) * (full.on ? 1.3 : 1)} fill={SAT_COLOR[i.sat] ?? "#777"} className={k === sel ? "cur" : "dot"} />)}
          {hov !== null && hov !== sel && <circle cx={cx} cy={cy} r={full.on ? 10 : 8} className="ring" />}
        </svg>
      </div>
      <ul className="legend">
        {[...new Set(items.map((i) => i.sat))].sort().map((s) => <li key={s}><i className="dotk" style={{ background: SAT_COLOR[s] }} />{s}</li>)}
        {strikes?.length > 0 && <><li><i className="trik hit" />{tr("удар по мосту підтверджено", "confirmed strike on the bridge")}</li><li><i className="trik" />{tr("атака поруч", "attack nearby")}</li></>}
        {events && <li><i className="firek" /><Term k="firms">{tr("теплові точки NASA", "NASA heat points")}</Term>&nbsp;{tr("до", "within")} {events.firms_radius_km} {tr("км", "km")}</li>}
        {acled.length > 0 && <li><i className="trik" /><Term k="acled">{tr("воєнні події ACLED", "ACLED conflict events")}</Term></li>}
      </ul>
    </section>
  );
}
