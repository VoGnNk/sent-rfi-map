import { EN, placeName, tr } from "./i18n.js";
import { useEffect, useMemo, useRef, useState } from "react";
import { DATA } from "./dataUrl.js";
import { useWidth } from "./Timeline.jsx";
import { Term } from "./terms.jsx";
import { KINDS, KIND_KEYS, day, daysN, fmt, hhmm, level, nice, passes, pct, rank, shots } from "./insights.js";

const SW = ["iw1", "iw2", "iw3"];
const PLACES_N = 21; // місць, де записів досить для тренду (TREND_MIN): поправка на кількість перевірок
const TREND_MIN = 30;
const DB = tr("дБ", "dB"), GHZ = tr("ГГц", "GHz");
const ghz = (mhz) => fmt(mhz / 1000, 3);
const KTEXT = {
  noise: tr("Світло всюди, малюнка немає. Схоже на шумове глушіння або на багато слабких сигналів одразу. Окремої частоти тут не виділити.", "Light everywhere, no pattern. It resembles noise jamming or many weak signals at once. No single frequency stands out here."),
  sweep: tr("Зигзаг: передавач безперервно водить частоту туди й назад. Так працюють прості глушники, а також радари безперервного випромінювання.", "A zigzag: the transmitter keeps moving its frequency back and forth. Simple jammers work this way, and so do continuous-wave radars."),
  cw: tr("Рівна лінія: передавач стоїть на одній частоті. Це може бути зв'язок, телеметрія або службовий сигнал.", "A flat line: the transmitter stays on one frequency. It may be communications, telemetry or a service signal."),
  pulse: tr("Окремий сплеск, далі тиша. Саме так випромінює імпульсний радар: наземний, корабельний або погодний.", "A single burst, then silence. This is how a pulsed radar transmits: ground-based, on a ship, or a weather radar."),
};
// Що відомо з відкритих джерел про кандидатів. fit: як форма їхнього сигналу узгоджується з почутим.
const ARMADA = "https://www.armadainternational.com/2024/01/alleged-russian-sentinel-satellite-jamming-electronic-warfare/";
const DFR = "https://medium.com/dfrlab/fortress-crimea-under-the-russian-radar-dome-fca1ee874663";
const CAND = [
  { n: tr("Глушник зі свипом", "Sweeping jammer"), b: tr("залежить від виробу", "depends on the device"), k: "sweep", why: tr("Безперервний зигзаг через усю смугу супутника. Конкретний виріб за цим не назвати.", "A continuous zigzag across the satellite's whole band. This is not enough to name a specific device.") },
  { n: tr("Шумовий глушник", "Noise jammer"), b: tr("залежить від виробу", "depends on the device"), k: "noise", why: tr("Рівна пелена на всіх частотах. Публічно підтвердженого російського комплексу для 5,4 ГГц немає.", "Even haze at all frequencies. There is no publicly confirmed Russian system for 5.4 GHz."), src: ARMADA },
  { n: tr("96Л6, радар огляду для С-400", "96L6, surveillance radar for the S-400"), b: tr("C-діапазон, точної частоти в джерелі немає", "C band, the source gives no exact frequency"), k: "pulse", why: tr("Єдиний наземний радар C-діапазону, який Armada знайшла у російських військ. Його ознакою були б окремі імпульси.", "The only ground-based C-band radar Armada found in Russian service. Separate pulses would be its sign."), src: ARMADA },
  { n: tr("Інші радари C-діапазону: погодні, морські, наукові супутники", "Other C-band radars: weather, marine, science satellites"), b: tr("зазвичай 5,25–5,925 ГГц", "usually 5.25–5.925 GHz"), k: "pulse", why: tr("Законні сусіди за частотою. ESA вважає такі збіги звичайними.", "Legitimate neighbours in frequency. ESA considers such overlaps normal."), src: ARMADA },
  { n: tr("П-18, «Небо-У», П-19", "P-18, Nebo-U, P-19"), b: tr("метрові й дециметрові хвилі, до 0,9 ГГц", "metre and decimetre waves, up to 0.9 GHz"), k: null, why: tr("У Криму є, але працюють на зовсім інших частотах. Супутник їх не чує.", "Present in Crimea, but they work at completely different frequencies. The satellite does not hear them."), src: DFR },
];

function Run({ d }) {
  const [box, W] = useWidth();
  const [hov, setHov] = useState(null);
  const L = 62, R = 12, RH = 62, G = 14, T = 8, H = T + 3 * (RH + G) + 26, top = Math.max(12, d.emax), T1 = d.dur + 0.1;
  const x = (t) => L + (t / T1) * (W - L - R), w = Math.max(1.5, (0.1 / T1) * (W - L - R));
  const strip = new Map(d.strip.map((s) => [s[0], s]));
  const color = (t) => {
    const s = strip.get(t);
    if (!s) return "#c3c8cc";
    const k = KIND_KEYS.map((_, i) => s[i + 1]), m = Math.max(...k);
    return m >= 0.3 ? KINDS[KIND_KEYS[k.indexOf(m)]].color : "#c3c8cc";
  };
  const move = (e) => {
    const r = e.currentTarget.getBoundingClientRect(), t = ((e.clientX - r.left - L) / (W - L - R)) * T1;
    let best = null;
    SW.forEach((iw) => (d.prof[iw] ?? []).forEach(([a, v]) => { if (!best || Math.abs(a - t) < Math.abs(best.t - t)) best = { t: a, v, iw }; }));
    setHov(best && Math.abs(best.t - t) < 0.5 ? best : null);
  };
  return (
    <>
      <div ref={box} className="chartbox">
        <svg width={W} height={H} role="img" aria-label={tr("Рівень завади за секундами прольоту", "Interference level by second of the pass")} onMouseMove={move} onMouseLeave={() => setHov(null)}>
          {SW.map((iw, i) => {
            const y0 = T + i * (RH + G) + RH;
            return (
              <g key={iw}>
                <text x="0" y={y0 - RH / 2 + 4}>{tr("Смуга", "Swath")} {i + 1}</text>
                <line x1={L} x2={W - R} y1={y0} y2={y0} className="base" />
                {(d.prof[iw] ?? []).map(([t, v]) => { const h = Math.max(1, (v / top) * RH); return <rect key={t} x={x(t)} y={y0 - h} width={w} height={h} fill={color(t)} />; })}
              </g>
            );
          })}
          {Array.from({ length: Math.floor(T1 / 5) + 1 }, (_, i) => i * 5).map((t) => <text key={t} x={x(t)} y={H - 6} textAnchor="middle">{t} {tr("с", "s")}</text>)}
          {hov && <line x1={x(hov.t) + w / 2} x2={x(hov.t) + w / 2} y1={T} y2={H - 24} className="cursor" />}
        </svg>
      </div>
      <p className="readout">{hov ? tr(`${fmt(hov.t)} с, смуга ${hov.iw[2]}: шум вище норми на ${fmt(hov.v)} дБ`, `${fmt(hov.t)} s, swath ${hov.iw[2]}: noise ${fmt(hov.v)} dB above normal`) : tr(`Найсильніша мить: +${fmt(d.emax)} дБ над звичним рівнем місця. Наведіть на графік, щоб побачити значення.`, `Strongest moment: +${fmt(d.emax)} dB above the usual level of the place. Hover over the chart to see values.`)}</p>
    </>
  );
}

// Доріжки: кожен сигнал окремо, зафарбовано ті миті, коли його було чути.
function Lanes({ d, all }) {
  const [hov, setHov] = useState(null);
  const T1 = d.dur + 0.1, secs = (v) => `${fmt(v, v < 1 ? 2 : 1)} ${tr("с", "s")}`;
  const runs = (k) => d.strip.filter((s) => s[KIND_KEYS.indexOf(k) + 1] >= 0.25).reduce((o, [t]) => {
    const last = o[o.length - 1];
    if (last && t - last[1] < 0.15) last[1] = t + 0.1; else o.push([t, t + 0.1]);
    return o;
  }, []);
  const ch = [...d.ch].sort((p, q) => q.sec - p.sec);
  const rows = ch.slice(0, 4).map((c) => ({ key: c.f, name: `${ghz(c.f)} ${GHZ}`, what: `${tr("стоїть на місці", "stays in place")}, ${secs(c.sec)}`, kind: "cw", on: d.cw.filter((e) => Math.abs(e[2] - c.f) < 0.2).map((e) => [e[0], e[0] + e[1]]) }));
  if (d.sweep && d.share.sweep >= 0.005) rows.push({ key: "s", name: `${ghz(d.sweep.lo)}–${ghz(d.sweep.hi)} ${GHZ}`, what: `${tr("зигзаг туди й назад", "zigzag back and forth")}, ${secs(d.share.sweep * d.dur)}`, kind: "sweep", on: runs("sweep") });
  if (d.pulse.length) rows.push({ key: "p", name: `${ghz(d.pulse[0][1])} ${GHZ}`, what: tr("радарний імпульс", "radar pulse") + (d.pulse.length > 1 ? tr(`, ${d.pulse.length} шт.`, `, ${d.pulse.length} in total`) : ""), kind: "pulse", on: d.pulse.map((p) => [p[0], p[0]]) });
  if (d.share.noise >= 0.005) rows.push({ key: "n", name: tr("Усі частоти разом", "All frequencies together"), what: `${tr("суцільний шум", "broadband noise")}, ${secs(d.share.noise * d.dur)}`, kind: "noise", on: runs("noise") });
  const now = hov === null ? [] : rows.filter((r) => r.on.some(([a, b]) => a - 0.1 <= hov && hov <= b + 0.1));
  const move = (e) => { const r = e.currentTarget.getBoundingClientRect(); setHov(Math.max(0, Math.min(T1, ((e.clientX - r.left) / r.width) * T1))); };
  const top = ch[0], other = top ? (all?.channels.find((k) => k.f === Math.round(top.f))?.days ?? 1) - 1 : 0;
  return (
    <>
      <div className="lanes">
        {rows.map((r) => (
          <div key={r.key}><p><b>{r.name}</b><span>{r.what}</span></p>
            <div className="lane" onPointerMove={move} onPointerLeave={() => setHov(null)}>
              {r.on.map(([a, b], i) => <i key={i} style={{ left: `${(a / T1) * 100}%`, width: `${((b - a) / T1) * 100}%`, background: KINDS[r.kind].color }} />)}
              {hov !== null && <u style={{ left: `${(hov / T1) * 100}%` }} />}
            </div></div>))}
        <div className="laneax"><p /><div>{Array.from({ length: Math.floor(T1 / 10) + 1 }, (_, i) => i * 10).map((t) => <span key={t} style={{ left: `${(t / T1) * 100}%` }}>{t} {tr("с", "s")}</span>)}</div></div>
      </div>
      <p className="readout">{hov === null ? tr("Наведіть на доріжку, щоб побачити, хто працював у цю мить.", "Hover over a track to see who was active at that moment.") : `${fmt(hov)} ${tr("с", "s")}: ${now.length ? now.map((r) => r.name).join(", ") : tr("нічого виразного", "nothing distinct")}`}</p>
      {ch.length > 4 && <p className="sub">{tr(`Показано чотири найдовші сталі частоти з ${ch.length}.`, `Showing the four longest steady frequencies out of ${ch.length}.`)}</p>}
      {other > 0 && <p className="sub">{EN ? `${ghz(top.f)} GHz was also heard on ${other} other ${other === 1 ? "day" : "days"}${other >= 3 ? ", so it is probably not a random signal" : ""}.` : <>{ghz(top.f)} ГГц чули ще в {other} {other === 1 || (other % 10 === 1 && other % 100 !== 11) ? "дні" : "днях"}{other >= 3 && ", тож це, схоже, не випадковий сигнал"}.</>}</p>}
    </>
  );
}

// Водоспад: частота зліва направо, час згори вниз, яскравість це рівень над нормою.
const RAMP = [[0, 10, 16, 30], [0.3, 22, 66, 128], [0.55, 40, 140, 190], [0.78, 245, 184, 50], [1, 255, 250, 225]];
const shade = (v) => { const i = Math.max(1, RAMP.findIndex((r) => r[0] >= v)), a = RAMP[i - 1], b = RAMP[i], k = (v - a[0]) / (b[0] - a[0]); return [1, 2, 3].map((j) => Math.round(a[j] + (b[j] - a[j]) * k)); };
function Waterfall({ d }) {
  const w = d.wf, cv = useRef(null);
  const [hov, setHov] = useState(null);
  const [box, W] = useWidth();
  const px = useMemo(() => Uint8Array.from(atob(w.b), (c) => c.charCodeAt(0)), [w]);
  const max = useMemo(() => { const v = [...px].filter((x) => x < 255).sort((a, b) => a - b); return Math.max(10, Math.ceil(v[Math.floor(v.length * 0.998)] / 5)); }, [px]);
  useEffect(() => {
    const c = cv.current, g = c.getContext("2d"), im = g.createImageData(w.nf, w.nt);
    px.forEach((v, i) => im.data.set(v === 255 ? [221, 226, 229, 255] : [...shade(Math.min(1, v / 5 / max)), 255], i * 4));
    c.width = w.nf; c.height = w.nt; g.putImageData(im, 0, 0);
  }, [w, px, max]);
  const L = 44, f1 = w.f0 + w.nf * w.df, fx = (f) => `${((f - w.f0) / (f1 - w.f0)) * 100}%`, ty = (t) => `${(t / (w.nt * w.dt)) * 100}%`;
  const move = (e) => {
    const r = e.currentTarget.getBoundingClientRect(), i = Math.floor(((e.clientX - r.left) / r.width) * w.nf), j = Math.floor(((e.clientY - r.top) / r.height) * w.nt);
    setHov(i >= 0 && j >= 0 && i < w.nf && j < w.nt ? { f: w.f0 + (i + 0.5) * w.df, t: j * w.dt, v: px[j * w.nf + i] } : null);
  };
  return (
    <div ref={box} className="wf">
      <div className="wfp" style={{ marginLeft: L }} onPointerMove={move} onPointerLeave={() => setHov(null)}>
        <canvas ref={cv} role="img" aria-label={tr("Водоспад: рівень завади за часом і частотою", "Waterfall: interference level by time and frequency")} />
        {Array.from({ length: Math.floor((w.nt * w.dt) / 5) + 1 }, (_, i) => i * 5).map((t) => <span key={t} className="wt" style={{ top: ty(t) }}>{t} {tr("с", "s")}</span>)}
        {[5380, 5390, 5400, 5410, 5420, 5430].filter((f) => W > 480 || f % 20 === 0).map((f) => <span key={f} className="wx" style={{ left: fx(f) }}>{fmt(f / 1000, 2)}</span>)}
        {hov && <><u style={{ left: fx(hov.f) }} /><s style={{ top: ty(hov.t) }} /></>}
      </div>
      <div className="wfl"><span>{tr("0 дБ", "0 dB")}</span><i style={{ background: `linear-gradient(90deg, ${RAMP.map((r) => `rgb(${r.slice(1)}) ${r[0] * 100}%`).join(", ")})` }} /><span>+{max} {tr("дБ над нормою", "dB above normal")}</span><i className="off" /><span>{tr("тут не слухав", "not listening here")}</span></div>
      <p className="readout">{hov ? `${fmt(hov.t)} ${tr("с", "s")}, ${ghz(hov.f)} ${GHZ}: ${hov.v === 255 ? tr("супутник цю частоту тоді не слухав", "the satellite was not listening to this frequency then") : `+${fmt(hov.v / 5)} ${DB}`}` : tr("Наведіть на водоспад, щоб побачити час, частоту й рівень.", "Hover over the waterfall to see time, frequency and level.")}</p>
    </div>
  );
}

// Де ці частоти серед звичних речей.
function Neighbours() {
  const a = 5.1, b = 5.95, p = (f) => `${((f - a) / (b - a)) * 100}%`;
  const rows = [[tr("Домашній Wi-Fi", "Home Wi-Fi"), [[5.15, 5.35], [5.47, 5.725]], "wifi"], [tr("Радари C-діапазону", "C-band radars"), [[5.25, 5.925]], "rad"], [tr("Чує супутник", "The satellite hears"), [[5.38, 5.43]], "us"]];
  return (
    <div className="near">
      {rows.map(([n, rs, c]) => <div key={n}><span>{n}</span><div>{rs.map(([x, y]) => <i key={x} className={c} style={{ left: p(x), width: `${((y - x) / (b - a)) * 100}%` }} />)}</div></div>)}
      <div className="nearax"><span /><div>{[5.2, 5.4, 5.6, 5.8].map((f) => <b key={f} style={{ left: p(f) }}>{fmt(f)}</b>)}</div></div>
    </div>
  );
}

function Rank({ scenes, cur }) {
  const [box, W] = useWidth();
  const [hov, setHov] = useState(null);
  const H = 190, L = 40, R = 10, T = 22, B = 26, max = Math.max(...scenes.map((s) => s.wide), 0.1) * 1.08;
  const bw = (W - L - R) / scenes.length, y = (v) => H - B - (v / max) * (H - T - B), i0 = scenes.findIndex((s) => s.d === cur);
  const k = hov ?? i0, s = scenes[k];
  return (
    <div ref={box} className="chartbox">
      <svg width={W} height={H} role="img" aria-label={tr("Частка часу з чужим сигналом на всіх знімках", "Share of time with an outside signal in all images")} onMouseLeave={() => setHov(null)}
           onMouseMove={(e) => setHov(Math.max(0, Math.min(scenes.length - 1, Math.floor((e.clientX - e.currentTarget.getBoundingClientRect().left - L) / bw))))}>
        {[0, 0.2, 0.4].filter((v) => v < max).map((v) => <g key={v}><line x1={L} x2={W - R} y1={y(v)} y2={y(v)} className={v ? "grid" : "base"} /><text x={L - 6} y={y(v) + 4} textAnchor="end">{v * 100}%</text></g>)}
        {scenes.map((c, i) => <rect key={c.d} x={L + i * bw + 0.75} width={Math.max(1.5, bw - 1.5)} y={y(c.wide)} height={Math.max(1, H - B - y(c.wide))} fill={i === i0 ? "#111" : i === hov ? "#6d767d" : "#b4bbc0"} />)}
        <text x={L} y={H - 7}>{nice(scenes[0].d)}</text><text x={W - R} y={H - 7} textAnchor="end">{nice(scenes[scenes.length - 1].d)}</text>
        {s && <text className="lab" x={Math.min(W - R - 95, Math.max(L + 95, L + (k + 0.5) * bw))} y={14} textAnchor="middle">{nice(s.d)}: {pct(s.wide, 0)}</text>}
      </svg>
    </div>
  );
}

// Чотири типи бігучої частоти: скільки сплесків мають яку швидкість росту частоти.
const RATE = tr("МГц/мкс", "MHz/µs");
function TypesChart({ t }) {
  const [box, W] = useWidth();
  const [hov, setHov] = useState(null);
  const H = 220, L = 40, R = 10, T = 30, B = 30, max = Math.max(...t.hist), n = t.hist.length, bw = (W - L - R) / n;
  const y = (v) => H - B - (v / max) * (H - T - B), x = (r) => L + ((r - t.lo) / t.step) * bw, mid = (i) => t.lo + (i + 0.5) * t.step;
  const typeOf = (r) => t.types.findIndex((q) => Math.abs(r / q.rate - 1) <= 0.06), k = hov === null ? -1 : typeOf(mid(hov));
  return (
    <>
      <div ref={box} className="chartbox">
        <svg width={W} height={H} role="img" aria-label={tr("Скільки сплесків має яку швидкість росту частоти: чотири окремі піки", "How many bursts have each rate of frequency climb: four separate peaks")} onMouseLeave={() => setHov(null)}
             onMouseMove={(e) => setHov(Math.max(0, Math.min(n - 1, Math.floor((e.clientX - e.currentTarget.getBoundingClientRect().left - L) / bw))))}>
          {[0, 100, 200].filter((v) => v <= max).map((v) => <g key={v}><line x1={L} x2={W - R} y1={y(v)} y2={y(v)} className={v ? "grid" : "base"} /><text x={L - 6} y={y(v) + 4} textAnchor="end">{v}</text></g>)}
          {t.hist.map((v, i) => <rect key={i} x={L + i * bw + 0.75} width={Math.max(1.5, bw - 1.5)} y={y(v)} height={H - B - y(v)} fill={i === hov ? "#111" : typeOf(mid(i)) >= 0 ? KINDS.sweep.color : "#b4bbc0"} />)}
          {t.types.map((q, i) => <text key={q.rate} className="lab" x={x(q.rate)} y={y(Math.max(...t.hist.filter((_, j) => typeOf(mid(j)) === i))) - 8} textAnchor="middle">{tr("Тип", "Type")} {i + 1}</text>)}
          {[0.3, 0.4, 0.5, 0.6].map((v) => <text key={v} x={x(v)} y={H - 9} textAnchor={v === 0.6 ? "end" : "middle"}>{fmt(v)}</text>)}
        </svg>
      </div>
      <p className="readout">{hov === null ? tr("Наведіть на графік, щоб побачити значення.", "Hover over the chart to see values.") : `${fmt(mid(hov), 2)} ${RATE}: ${tr("сплесків", "bursts")} ${t.hist[hov]}, ${k >= 0 ? `${tr("тип", "type")} ${k + 1}` : tr("поза типами", "outside the types")}`}</p>
    </>
  );
}

function SignalTypes({ g }) {
  const [t, setT] = useState(null);
  useEffect(() => {
    let ok = true;
    fetch(`${DATA}types.json`).then((r) => (r.ok ? r.json() : null)).then((j) => ok && setT(j)).catch(() => {});
    return () => { ok = false; };
  }, []);
  if (!t || !g.types) return null;
  return (
    <section>
      <h2>{tr("Чотири типи сигналу", "Four types of signal")}</h2>
      <p>{tr(<>У сигналу з <Term k="sweep">бігучою частотою</Term> є своя прикмета: швидкість, з якою частота росте. Якщо взяти всі місця разом, {pct((t.n - t.other) / t.n, 0)} сплесків збираються в чотири групи, а між ними їх мало.</>, <>A <Term k="sweep">sweeping signal</Term> has a telltale feature: how fast its frequency climbs. Across all 21 places, {pct((t.n - t.other) / t.n, 0)} of bursts fall into four groups with few in between.</>)}</p>
      <p className="sub">{tr(`Знизу швидкість у ${RATE}, збоку кількість сплесків. Усього ${t.n}, усі місця разом.`, `Rate in ${RATE} along the bottom, number of bursts up the side. ${t.n} in total, all places together.`)}</p>
      <TypesChart t={t} />
      <h3 className="h3">{tr("На скількох знімках цього місця чути кожен тип", "How many images of this place contain each type")}</h3>
      <div className="hbars swp">{t.types.map((q, i) => <div key={q.rate}><span>{tr("Тип", "Type")} {i + 1}<small>{fmt(q.rate, 2)} {RATE}</small></span><div><i style={{ width: `${(g.types[i] / g.n) * 100}%` }} /></div><b>{g.types[i]} {tr("з", "of")} {g.n}</b></div>)}</div>
      <p>{tr("Ті самі типи чути в різних районах, на всіх трьох супутниках і в обох роках. Схоже, скрізь працює подібна техніка з одним набором режимів, але це наше припущення. Модель, власника чи окрему установку за типом не визначити.", "The same types are heard in different regions, by all three satellites and in both years. It looks as if similar equipment with one set of modes works everywhere, but that is our guess. A type does not reveal the model, the owner or a particular unit.")}</p>
    </section>
  );
}

function headline(d) {
  if (!d) return null;
  const main = KIND_KEYS.filter((k) => d.share[k] >= 0.005).sort((a, b) => d.share[b] - d.share[a]);
  if (!main.length) return tr("Антена майже не чула чужих сигналів", "The antenna heard almost no outside signals");
  const a = tr(`Чужий сигнал чути ${pct(d.wide, 0)} часу прольоту`, `An outside signal is heard for ${pct(d.wide, 0)} of the pass`);
  const what = { noise: tr("переважає суцільний шум", "mostly broadband noise"), sweep: tr("переважає сигнал із бігучою частотою", "mostly a sweeping signal"), cw: tr("чути передавач на сталій частоті", "a steady-frequency transmitter is heard"), pulse: tr("чути радарні імпульси", "radar pulses are heard") }[main[0]];
  return `${a}, ${what}`;
}

function Test({ t, unit }) {
  if (!t) return null;
  const f = unit === "dB" ? (v) => `${fmt(v)} ${DB}` : (v) => pct(v, 0);
  return <><td>{f(t.mean)}</td><td>{f(t.other)}</td><td>{t.p < 0.05 ? tr("помітна", "noticeable") : tr("у межах випадковості", "within chance")} (p = {fmt(t.p, 2)})</td></>;
}

function Whole({ raw }) {
  const g = raw.all, c = g.compare;
  const chan = g.channels.filter((x) => x.days >= 2).slice(0, 8), mx = Math.max(...chan.map((x) => x.days), 1), q = g.quarters, qm = Math.max(...q.map((x) => x.wide));
  return (
    <div className="fa-body">
      <h1>{tr(`Що видно за всіма сирими записами (${g.n})`, `What all ${g.n} raw recordings show`)}</h1>
      {g.near && <section>
        <h2>{tr("Коли супутник дивився саме сюди", "When the satellite looked right here")}</h2>
        <p>{tr(`Бігучу частоту чути ${pct(g.near.sweep)} часу. Прольотів, де вона займала понад 5% часу: ${pct(g.near.days, 0)} з ${g.near.n}.`, `A sweeping signal is heard ${pct(g.near.sweep)} of the time. It took more than 5% of the time in ${pct(g.near.days, 0)} of ${passes(g.near.n)}.`)}</p>
        <p className="sub">{tr("Усе нижче рахується за цілими знімками, а це сотні кілометрів навколо. Тому в сусідніх місць числа бувають майже однакові: це ті самі знімки.", "Everything below is counted over full images, hundreds of kilometres across. That is why neighbouring places can have almost the same numbers: they share images.")}</p>
      </section>}
      {c.hit && <section>
        <h2>{tr("Чи сильніша завада в ночі ударів", "Is interference stronger on strike nights")}</h2>
        <p className="sub">{tr("Знімок рахується «біля удару», якщо зроблений від 12 годин до півночі UTC тієї ночі до 36 годин після неї.", "An image counts as “near a strike” if taken between 12 hours before midnight UTC of that night and 36 hours after it.")}</p>
        <div className="scrollx"><table>
          <thead><tr><th>{tr("Що порівнюємо", "What we compare")}</th><th>{tr("Біля удару", "Near a strike")}</th><th>{tr("Інші дні", "Other days")}</th><th><Term k="pval">{tr("Різниця", "Difference")}</Term></th></tr></thead>
          <tbody>
            {[["hit", tr("Удари по мосту", "Strikes on the bridge")], ["all", tr("Усі атаки в районі", "All attacks in the area")]].flatMap(([k, n]) => [["wide", tr("час із чужим сигналом", "time with an outside signal"), "%"], ["sweep", tr("бігуча частота", "sweeping frequency"), "%"], ["grd", tr("перевищення на знімку", "excess in the image"), "dB"]].map(([m, nn, u]) => c[k]?.[m] && (
              <tr key={k + m}><th scope="row">{n}: {nn} <small>({shots(c[k][m].n)})</small></th><Test t={c[k][m]} unit={u} /></tr>
            )))}
          </tbody>
        </table></div>
        <p>{tr("Супутник пролітає раз на кілька днів і о тій самій годині, а удари тривають хвилини. Тому це не доводить, що удари й завади не пов'язані: знімків замало, щоб сказати напевно.", "The satellite passes once every few days at the same hour, while strikes last minutes. So this does not prove that strikes and interference are unrelated: there are too few images to tell.")}</p>
      </section>}
      <section>
        <h2>{tr("Чи стає завад більше", "Is there more interference over time")}</h2>
        <p className="sub">{tr("Середня частка часу з чужим сигналом за кварталами.", "Average share of time with an outside signal by quarter.")}</p>
        <div className="hbars">{q.map((x) => <div key={x.q}><span>{x.q}<small>{shots(x.n)}</small></span><div><i style={{ width: `${(x.wide / qm) * 100}%` }} /></div><b>{pct(x.wide, qm < 0.1 ? 1 : 0)}</b></div>)}</div>
        {g.n < TREND_MIN ? <p>{tr("Записів ще замало, щоб судити про зміни в часі.", "There are too few recordings yet to judge changes over time.")}</p> : g.trend && <p>{g.trend.p < 0.05 / PLACES_N ? (g.trend.rho > 0 ? tr("Так, з часом сигналу чути більше", "Yes, the signal is heard more over time") : tr("Ні, з часом сигналу чути менше", "No, the signal is heard less over time")) : g.trend.p < 0.05 ? tr(`Є слабкий натяк, що сигналу стає ${g.trend.rho > 0 ? "більше" : "менше"}. Ми перевіряли ${PLACES_N} місць, тож один такий збіг міг вийти й випадково`, `There is a weak hint that the signal is heard ${g.trend.rho > 0 ? "more" : "less"}. We checked ${PLACES_N} places, so one such match could happen by chance`) : tr("Надійного тренду немає: квартали різняться, але не більше, ніж могло б вийти випадково", "There is no reliable trend: quarters differ, but no more than chance would allow")} (p {g.trend.p < 0.005 ? `< ${fmt(0.005, 3)}` : `= ${fmt(g.trend.p, 2)}`}).</p>}
        <p className="sub">{tr("Звичайне відлуння суші ми відняли: над берегом приймач завжди чує більше, ніж над морем, і це не завада.", "We subtracted the ordinary echo from land: the receiver always hears more over the coast than over the sea, and that is not interference.")}{g.no_ref > 0 && tr(` Для ${g.no_ref} записів ще нема з чим порівняти, тому суцільний шум у них не рахуємо.`, ` For ${g.no_ref} recordings there is nothing to compare with yet, so broadband noise is not counted in them.`)}</p>
      </section>
      <SignalTypes g={g} />
      {chan.length > 0 && <section>
        <h2>{tr("Частоти, що повертаються", "Frequencies that come back")}</h2>
        <p className="sub">{tr("У скількох різних днях чули цю сталу частоту. Показано ті, що траплялися щонайменше двічі.", "On how many different days this steady frequency was heard. Only those seen at least twice are shown.")}</p>
        <div className="hbars cw">{chan.map((x) => <div key={x.f}><span>{ghz(x.f)} {GHZ}</span><div><i style={{ width: `${(x.days / mx) * 100}%` }} /></div><b>{daysN(x.days)}</b></div>)}</div>
        {g.channels_total >= 20 && g.near_integer > 0.2 && <p>{tr(`${pct(g.near_integer, 0)} частот стоять рівно на цілих мегагерцах, випадково було б близько 10%.${g.near_integer > 0.5 ? " Отже, це техніка з кроком частоти 1 МГц, а не природний шум." : " Тож принаймні частина з них це техніка з кроком частоти 1 МГц."}`, `${pct(g.near_integer, 0)} of the frequencies sit exactly on whole megahertz; by chance it would be about 10%.${g.near_integer > 0.5 ? " So this is equipment tuned in 1 MHz steps, not natural noise." : " So at least some of them come from equipment tuned in 1 MHz steps."}`)}</p>}
      </section>}
      <section>
        <h2>{tr("Чого ці дані не скажуть", "What this data cannot tell")}</h2>
        <p>{tr("Координат передавача, його власника й назви. Супутник чує суміш сигналів із території в сотні кілометрів, тож частина з них може бути далеко від цього місця.", "The transmitter's coordinates, owner or name. The satellite hears a mix of signals from an area hundreds of kilometres across, so some may be far from this place.")}</p>
      </section>
    </div>
  );
}

export default function FullAnalysis({ idx, item, items, extra, wx, strike, onClose, onStep }) {
  const dlg = useRef(null);
  const [d, setD] = useState(null);
  const [tab, setTab] = useState("one");
  const raw = extra.raw, has = raw?.scenes.some((s) => s.id === item.id);
  useEffect(() => { const el = dlg.current; el.showModal(); document.body.style.overflow = "hidden"; return () => { document.body.style.overflow = ""; }; }, []);
  useEffect(() => {
    setD(null);
    if (!has) return;
    let ok = true;
    fetch(`${DATA}raw/${idx.location}/${day(item).replaceAll("-", "")}.json`).then((r) => (r.ok ? r.json() : null)).then((j) => ok && setD(j ?? false)).catch(() => ok && setD(false));
    return () => { ok = false; };
  }, [item, has, idx]);
  const v = item.window.mean_excess, esa = item.esa?.n_noise ? item.esa : null;
  const r = d && raw ? rank(raw.scenes.map((s) => s.wide), d.wide) : null;
  const heard = d ? KIND_KEYS.filter((k) => d.share[k] >= 0.005) : [];
  return (
    <dialog ref={dlg} className="fa" onClose={onClose} aria-label={tr("Повна аналітика знімка", "Full image analysis")}>
      <div className="fa-top">
        <div className="tabs">
          <button aria-current={tab === "one" ? "page" : undefined} onClick={() => setTab("one")}>{tr("Цей знімок", "This image")}</button>
          {raw && <button aria-current={tab === "all" ? "page" : undefined} onClick={() => setTab("all")}>{tr("Усі знімки", "All images")}</button>}
        </div>
        {tab === "one" && <div className="stepper"><button onClick={() => onStep(-1)} aria-label={tr("Попередній знімок", "Previous image")}>←</button><span>{nice(day(item))}, {item.sat}</span><button onClick={() => onStep(1)} aria-label={tr("Наступний знімок", "Next image")}>→</button></div>}
        <button className="close" onClick={() => { dlg.current.close(); onClose(); }}>{tr("Закрити", "Close")}</button>
      </div>
      {tab === "all" && raw ? <Whole raw={raw} /> : (
        <div className="fa-body">
          <h1>{headline(d) ?? `${level(v).name}: ${tr("перевищення", "excess")} ${fmt(v)} ${DB}`}</h1>
          <p className="lead">{placeName(idx.location, idx.name)}, {nice(day(item))}, {hhmm(item)} UTC, {tr("супутник", "satellite")} {item.sat}.{strike && ` ${strike.hit ? tr("Поруч удар по мосту", "Strike on the bridge nearby in time") : tr("Поруч атака в районі", "Attack in the area nearby in time")}, ${tr("ніч на", "night into")} ${nice(strike.night, false)}.`}</p>
          {!has && <p className="say">{tr("Сирого запису для цього знімка немає, тому частоту й тип сигналу визначити не можна. Нижче те, що видно з самої картинки.", "There is no raw recording for this image, so the frequency and type of signal cannot be determined. Below is what the image itself shows.")}</p>}
          {has && d === null && <p>{tr("Завантажую сирий запис…", "Loading the raw recording…")}</p>}
          {d === false && <p className="say">{tr("Дані сирого запису не завантажились. Закрийте аналітику й відкрийте ще раз.", "The raw recording did not load. Close the analysis and open it again.")}</p>}
          {d && (
            <>
              <section>
                <h2>{tr("Секунда за секундою", "Second by second")}</h2>
                <p className="sub">{tr(<>Супутник по черзі слухає три <Term k="swath">смуги</Term>. Висота стовпчика показує, на скільки рівень вищий за звичний для цього місця, колір показує тип сигналу.</>, <>The satellite listens to three <Term k="swath">swaths</Term> in turn. Bar height shows how far the level is above what is usual for this place, colour shows the type of signal.</>)}</p>
                <p className="sub why">{tr(`Чому лише ${fmt(d.dur, 0)} с? Стільки триває сам знімок: супутник летить приблизно 7 км за секунду і за цей час проходить усю територію. До наступного прольоту він цього місця не чує.`, `Why only ${fmt(d.dur, 0)} seconds? That is how long the image takes: the satellite flies about 7 km per second and crosses the whole area in that time. It does not hear this place again until the next pass.`)}</p>
                <ul className="legend">{KIND_KEYS.map((k) => <li key={k}><i className="sq" style={{ background: KINDS[k].color }} />{KINDS[k].name}</li>)}<li><i className="sq" style={{ background: "#c3c8cc" }} />{tr("нічого виразного", "nothing distinct")}</li></ul>
                <Run d={d} />
              </section>
              <section>
                <h2>{tr("На що схожий сигнал", "What the signal looks like")}</h2>
                <p className="sub">{tr(<>Це <Term k="spectro">спектрограми</Term> найвиразніших миттєвостей цього запису: зліва направо час, знизу вгору частота.</>, <>These are <Term k="spectro">spectrograms</Term> of the clearest moments of this recording: time runs left to right, frequency bottom to top.</>)}</p>
                <div className="kinds">
                  {heard.map((k) => {
                    const e = d.examples.find((q) => q.kind === k);
                    return (
                      <article key={k}>
                        <h3><i className="sq" style={{ background: KINDS[k].color }} />{KINDS[k].name}<b>{pct(d.share[k])} {tr("часу", "of the time")}</b></h3>
                        {e && <figure><img src={`${DATA}signals/${idx.location}/${e.img}`} alt={`${tr("Спектрограма", "Spectrogram")}: ${KINDS[k].name}`} loading="lazy" crossOrigin="anonymous" />
                          <figcaption><span>{ghz(e.f0)}–{ghz(e.f1)} {GHZ}</span><span>{fmt(e.us / 1000, 2)} {tr("мс", "ms")}</span></figcaption></figure>}
                        <p>{KTEXT[k]}</p>
                        {k === "sweep" && d.sweep && <p><b>{ghz(d.sweep.lo)}–{ghz(d.sweep.hi)} {GHZ}</b>{d.sweep.period && tr(`, повтор кожні ${fmt(d.sweep.period[1], 0)} мкс (${fmt(1000 / d.sweep.period[1])} кГц)`, `, repeating every ${fmt(d.sweep.period[1], 0)} µs (${fmt(1000 / d.sweep.period[1])} kHz)`)}. {tr("Супутник чує лише цю смугу, справжній розмах може бути ширшим.", "The satellite hears only this band; the real span may be wider.")}{d.sweep.many > 0.15 && tr(" Часто накладено кілька таких сигналів, тож передавачів, імовірно, більше одного.", " Several such signals often overlap, so there is probably more than one transmitter.")}</p>}
                        {k === "sweep" && d.types?.some(Boolean) && <p>{(() => { const on = d.types.flatMap((v, i) => (v ? [i + 1] : [])); return <><b>{on.length > 1 ? tr("Типи", "Types") : tr("Тип", "Type")} {on.join(", ")}</b> {tr(<>із чотирьох <Term k="stype">типів</Term> за швидкістю зигзагу.</>, <>of the four <Term k="stype">signal types</Term>, by how fast the zigzag climbs.</>)}</>; })()}</p>}
                        {k === "cw" && d.ch.length > 0 && <p><b>{d.ch.slice(0, 3).map((c) => `${ghz(c.f)} ${GHZ}`).join(", ")}</b></p>}
                        {k === "pulse" && d.pulse.length > 0 && <p><b>{ghz(d.pulse[0][1])} {GHZ}</b>{tr(`, тривалість ${fmt(d.pulse[0][2], 0)} мкс, знайдено ${d.pulse.length}.`, `, ${fmt(d.pulse[0][2], 0)} µs long, ${d.pulse.length} found.`)}</p>}
                      </article>
                    );
                  })}
                  {!heard.length && <p>{tr("Жоден сигнал не тривав достатньо довго, щоб визначити його форму.", "No signal lasted long enough to determine its shape.")}</p>}
                </div>
              </section>
              {(heard.length > 0 || d.cw.length > 0 || d.pulse.length > 0) && (
                <section>
                  <h2>{tr("На яких частотах працювали", "Which frequencies were in use")}</h2>
                  <p className="sub">{tr("Кожен рядок це один сигнал. Зафарбовано ті миті, коли його було чути.", "Each row is one signal. The coloured parts are the moments when it was heard.")}</p>
                  <Lanes d={d} all={raw?.all} />
                  {d.wf && <><h3 className="h3">{tr("Детально: водоспад", "In detail: waterfall")}</h3>
                    <p className="sub">{tr("Те саме для тих, хто звик до радіопрограм: частота в ГГц зліва направо, час згори вниз. Вертикальна риска це стала частота, світла пляма на всю ширину це зигзаг або суцільний шум. Ширина стрибає, бо три смуги супутник слухає в різних межах частот. Слабка риска на 5,405 ГГц це центр приймача самого супутника, а не завада.", "The same for those used to radio software: frequency in GHz runs left to right, time top to bottom. A vertical line is a steady frequency; a bright patch across the full width is a zigzag or broadband noise. The width jumps because the satellite listens to each of the three swaths within different frequency limits. The faint line at 5.405 GHz is the centre of the satellite's own receiver, not interference.")}</p>
                    <Waterfall d={d} /></>}
                  <h3 className="h3">{tr("Де це серед звичних речей", "Where this sits among familiar things")}</h3>
                  <Neighbours />
                  <p className="sub">{tr("ГГц. Супутник чує лише вузьку ділянку між двома діапазонами Wi-Fi. Що працює поза нею, він не бачить.", "GHz. The satellite hears only a narrow slice between two Wi-Fi bands. It cannot see anything working outside it.")} <a href="https://en.wikipedia.org/wiki/C_band_(IEEE)" target="_blank" rel="noreferrer">{tr("Межі Wi-Fi", "Wi-Fi limits")}</a>, <a href={ARMADA} target="_blank" rel="noreferrer">{tr("межі радарів", "radar limits")}</a>.</p>
                </section>
              )}
              <section>
                <h2>{tr("Що це може бути", "What it could be")}</h2>
                <p className="sub">{tr("Гіпотеза за формою сигналу. Точну модель радара чи глушника так не встановити. Джерела відкриті й можуть помилятися, перевірити їх незалежно ми не можемо.", "A hypothesis based on the shape of the signal. The exact radar or jammer model cannot be determined this way. The sources are public and may be wrong; we cannot verify them independently.")}</p>
                <div className="scrollx"><table className="cand"><thead><tr><th>{tr("Кандидат", "Candidate")}</th><th>{tr("Частоти", "Frequencies")}</th><th>{tr("Збіг на цьому знімку", "Match in this image")}</th><th>{tr("Чому", "Why")}</th></tr></thead>
                  <tbody>{CAND.map((c) => { const m = c.k && heard.includes(c.k); return (
                    <tr key={c.n}><th scope="row">{c.n}</th><td>{c.b}</td><td><b className={m ? "yes" : "no"}>{m ? tr("форма схожа", "similar shape") : c.k ? tr("такої форми не чути", "no such shape heard") : tr("виключено", "ruled out")}</b></td><td>{c.why} {c.src && <a href={c.src} target="_blank" rel="noreferrer">{tr("Джерело", "Source")}</a>}</td></tr>); })}</tbody></table></div>
              </section>
              <section>
                <h2>{tr("Серед інших днів", "Among other days")}</h2>
                <p className="sub">{tr(`Частка часу, коли чути чужий сигнал. Цей знімок чорний, він сильніший за ${pct(r, 0)} решти.`, `Share of the time when an outside signal is heard. This image is black; it is stronger than ${pct(r, 0)} of the rest.`)}</p>
                {raw && <Rank scenes={raw.scenes} cur={d.d} />}
              </section>
            </>
          )}
          <section>
            <h2>{tr("Числа знімка", "Image numbers")}</h2>
            <dl className="facts">
              <div><dt>{tr(<><Term k="excess">Перевищення</Term> біля місця</>, <><Term k="excess">Excess</Term> near the place</>)}</dt><dd>{fmt(v)} {DB}</dd></div>
              <div><dt>{tr(<>Найбільше в <Term k="window">ділянці</Term></>, <>Highest in the <Term k="window">area</Term></>)}</dt><dd>{fmt(item.window.max_excess)} {DB}</dd></div>
              <div><dt><Term k="share3">{tr("Ділянки понад 3 дБ", "Area above 3 dB")}</Term></dt><dd>{pct(item.window.frac3, 0)}</dd></div>
              <div><dt>{tr("Середнє по всьому знімку", "Average over the full image")}</dt><dd>{fmt(item.scene.mean_excess)} {DB}</dd></div>
              <div><dt><Term k="esa">{tr("Звіт ESA", "ESA report")}</Term>: {tr("завада є", "interference found")}</dt><dd>{esa ? tr(`${esa.n_detected} з ${esa.n_noise} замірів`, `${esa.n_detected} of ${esa.n_noise} measurements`) : tr("звіту немає", "no report")}</dd></div>
              <div><dt><Term k="wind">{tr("Вітер і дощ", "Wind and rain")}</Term></dt><dd>{wx ? `${fmt(wx.wind)} ${tr("м/с", "m/s")}, ${fmt(wx.rain3h)} ${tr("мм", "mm")}` : tr("немає даних", "no data")}</dd></div>
              <div><dt>{tr(`Місце серед ${items.length} знімків`, `Rank among ${items.length} images`)}</dt><dd>{tr("сильніше за", "stronger than")} {pct(rank(items.map((i) => i.window.mean_excess).filter((q) => q !== null), v), 0)}</dd></div>
            </dl>
          </section>
          <p className="caveat">{tr("Сирий запис охоплює всю територію прольоту, а не лише околиці місця. Завада на ньому не доводить РЕБ і не вказує на власника передавача.", "The raw recording covers the whole territory of the pass, not just the surroundings of the place. Interference in it does not prove electronic warfare and does not point to the owner of the transmitter.")}</p>
        </div>
      )}
    </dialog>
  );
}
