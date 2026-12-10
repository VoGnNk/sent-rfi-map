import { useEffect, useMemo, useState } from "react";

const BASE = `${import.meta.env.BASE_URL}data/images/`;

function mean(a) {
  return a.length ? a.reduce((x, y) => x + y, 0) / a.length : null;
}

function fmt(v, d = 1) {
  return v === null || v === undefined ? "н/д" : v.toFixed(d);
}

function pct(v) {
  return v === null || v === undefined ? "н/д" : `${(v * 100).toFixed(0)}%`;
}

const SAT_COLOR = { S1A: "#2060c0", S1C: "#2e8b57", S1D: "#8a3ab9", S1B: "#888" };

// Ряд у часі: середнє перевищення шумового дна у вікні для кожного знімка.
function Timeline({ items, event, events, sel, onSelect }) {
  if (items.length < 2) return null;
  const W = 720, H = 190, L = 38, R = 10, T = 12, B = 30;
  const ts = items.map((i) => Date.parse(i.start));
  const t0 = Math.min(...ts), t1 = Math.max(...ts);
  const vmax = Math.max(1, ...items.map((i) => i.window.mean_excess ?? 0)) * 1.1;
  const x = (t) => L + (t1 > t0 ? ((t - t0) / (t1 - t0)) * (W - L - R) : 0);
  const y = (v) => H - B - (v / vmax) * (H - T - B);
  const ev = event ? Date.parse(event) : null;
  const months = [];
  const d0 = new Date(t0);
  let cur = new Date(Date.UTC(d0.getUTCFullYear(), d0.getUTCMonth() + 1, 1));
  while (cur.getTime() < t1) {
    if (cur.getUTCMonth() % 3 === 0) months.push(new Date(cur));
    cur = new Date(Date.UTC(cur.getUTCFullYear(), cur.getUTCMonth() + 1, 1));
  }
  const ticks = [0, 2, 4, 6, 8].filter((v) => v <= vmax);
  return (
    <div>
      <h2>Ряд у часі</h2>
      <svg viewBox={`0 0 ${W} ${H}`} className="chart" role="img" aria-label="Перевищення шуму у часі">
        {ticks.map((v) => (
          <g key={v}>
            <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} stroke="#e3e3e3" />
            <text x={L - 4} y={y(v) + 3} fontSize="10" textAnchor="end">{v}</text>
          </g>
        ))}
        {months.map((m) => (
          <g key={m.toISOString()}>
            <line x1={x(m.getTime())} x2={x(m.getTime())} y1={T} y2={H - B} stroke="#eee" />
            <text x={x(m.getTime())} y={H - B + 14} fontSize="10" textAnchor="middle">
              {m.toISOString().slice(0, 7)}
            </text>
          </g>
        ))}
        {ev !== null && ev >= t0 && ev <= t1 && (
          <g>
            <line x1={x(ev)} x2={x(ev)} y1={T} y2={H - B} stroke="#d33" strokeDasharray="4 3" />
            <text x={x(ev) - 3} y={T + 9} fontSize="10" textAnchor="end" fill="#d33">подія {event}</text>
          </g>
        )}
        {/* Події зі сторонніх джерел: FIRMS (помаранчеві, нижня смужка) і ACLED (чорні, верхня) */}
        {(events?.firms_daily ?? []).map((d) => {
          const t = Date.parse(d.date);
          return t >= t0 && t <= t1 ? (
            <line key={`f${d.date}`} x1={x(t)} x2={x(t)} y1={H - B - 8} y2={H - B} stroke="#f08a00" strokeWidth="1.5">
              <title>{`FIRMS ${d.date}: детекцій ${d.n}, макс. ${d.frp_max} МВт`}</title>
            </line>
          ) : null;
        })}
        {(events?.acled ?? []).map((e) => {
          const t = Date.parse(e.date);
          return t >= t0 && t <= t1 ? (
            <path key={`a${e.id}`} d={`M${x(t) - 3},${T + 14} L${x(t) + 3},${T + 14} L${x(t)},${T + 8} Z`} fill="#222">
              <title>{`ACLED ${e.date}: ${e.type} / ${e.sub}, ${e.dist_km} км від точки`}</title>
            </path>
          ) : null;
        })}
        <polyline
          fill="none" stroke="#bbb" strokeWidth="1"
          points={items.map((i, k) => `${x(ts[k])},${y(i.window.mean_excess ?? 0)}`).join(" ")}
        />
        {items.map((i, k) => (
          <circle
            key={i.id} cx={x(ts[k])} cy={y(i.window.mean_excess ?? 0)} r={k === sel ? 6 : 4}
            fill={SAT_COLOR[i.sat] ?? "#555"} stroke={k === sel ? "#000" : "#fff"} strokeWidth="1.5"
            style={{ cursor: "pointer" }} onClick={() => onSelect(k)}
          >
            <title>{`${i.start.slice(0, 10)} ${i.sat}: ${fmt(i.window.mean_excess)} дБ`}</title>
          </circle>
        ))}
        <text x="2" y="10" fontSize="10">дБ</text>
      </svg>
      <p className="muted">
        Кожна точка це знімок. Колір:{" "}
        {Object.entries(SAT_COLOR).filter(([s]) => s !== "S1B").map(([s, c]) => (
          <span key={s} style={{ color: c, marginRight: 8 }}>● {s}</span>
        ))}
        Клік по точці відкриває знімок.
        {events && (
          <>
            {" "}<span style={{ color: "#f08a00" }}>| NASA FIRMS</span>: дні з тепловими аномаліями в радіусі{" "}
            {events.firms_radius_km} км (VIIRS).{" "}
            <span style={{ color: "#222" }}>▲ ACLED</span>: бойові події в радіусі {events.acled_radius_km} км.{" "}
            {events.acled_note}
          </>
        )}
      </p>
    </div>
  );
}

export default function ImageView({ locations }) {
  const [indexes, setIndexes] = useState({}); // locId -> index.json
  const [loc, setLoc] = useState(null);
  const [sel, setSel] = useState(null); // індекс елемента
  const [overlay, setOverlay] = useState(true);
  const [opacity, setOpacity] = useState(0.9);

  // Підвантажуємо index.json для кожної локації; відсутні (404) тихо пропускаємо.
  useEffect(() => {
    let alive = true;
    (async () => {
      const found = {};
      for (const l of locations) {
        try {
          const r = await fetch(`${BASE}${l.id}/index.json`);
          if (!r.ok) continue;
          const j = await r.json();
          if (Array.isArray(j.items) && j.items.length) found[l.id] = j;
        } catch {
          /* немає даних для локації */
        }
      }
      if (!alive) return;
      setIndexes(found);
      const first = Object.keys(found)[0];
      if (first) {
        setLoc(first);
        setSel(found[first].items.length - 1);
      }
    })();
    return () => { alive = false; };
  }, [locations]);

  const [events, setEvents] = useState(null);
  useEffect(() => {
    setEvents(null);
    if (!loc) return;
    let alive = true;
    fetch(`${import.meta.env.BASE_URL}data/events/${loc}.json`)
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => alive && setEvents(j && Array.isArray(j.firms_daily) ? j : null))
      .catch(() => {});
    return () => { alive = false; };
  }, [loc]);

  const idx = loc ? indexes[loc] : null;
  const item = idx && sel !== null ? idx.items[sel] : null;

  // Порівнюємо до/після лише в межах ТОГО Ж року, що й подія, плюс рік раніше (контроль).
  const stats = useMemo(() => {
    if (!idx || !idx.event) return null;
    const ev = idx.event;
    const year = ev.slice(0, 4);
    const prevYear = String(Number(year) - 1);
    const val = (i) => i.window.mean_excess;
    const ok = (a) => a.filter((i) => val(i) !== null && val(i) !== undefined);
    const before = ok(idx.items.filter((i) => i.start.slice(0, 4) === year && i.start.slice(0, 10) < ev));
    const after = ok(idx.items.filter((i) => i.start.slice(0, 4) === year && i.start.slice(0, 10) > ev));
    const prev = ok(idx.items.filter((i) => i.start.slice(0, 4) === prevYear));
    const f3 = (a) => mean(a.map((i) => i.window.frac3 ?? 0));
    return {
      ev, year, prevYear,
      nb: before.length, na: after.length, np: prev.length,
      mb: mean(before.map(val)), ma: mean(after.map(val)), mp: mean(prev.map(val)),
      fb: f3(before), fa: f3(after), fp: f3(prev),
    };
  }, [idx]);

  const maxVal = idx ? Math.max(1, ...idx.items.map((i) => i.window.mean_excess ?? 0)) : 1;

  if (!idx) {
    return (
      <div className="imgview">
        <p className="muted" style={{ padding: 14 }}>
          Немає знімків. Згенеруй їх командою <code>rfi-probe run-all</code> (див. README).
        </p>
      </div>
    );
  }

  return (
    <div className="imgview">
      <aside className="side">
        <h1>Знімки Sentinel-1</h1>
        <p className="warn">
          ПРОТОТИП. Червоний шар показує, наскільки «шумове дно» радара вище за норму (дБ) уздовж смуг
          знімка. Це ознака сторонніх радіовипромінювань у C-діапазоні, але вона не доводить РЕБ і не каже,
          чиє джерело. Також можливі інструментальні ефекти конкретного супутника.
        </p>

        <h2>Область</h2>
        <select
          value={loc}
          onChange={(e) => { setLoc(e.target.value); setSel(indexes[e.target.value].items.length - 1); }}
        >
          {Object.values(indexes).map((j) => <option key={j.location} value={j.location}>{j.name}</option>)}
        </select>

        <h2>Дата зйомки</h2>
        <div className="dates" style={{ maxHeight: 220, overflowY: "auto" }}>
          {idx.items.map((it, i) => {
            const d = it.start.slice(0, 10);
            const phase = idx.event && d.slice(0, 4) === idx.event.slice(0, 4)
              ? (d < idx.event ? "pre" : d > idx.event ? "post" : "evt") : "other";
            return (
              <button
                key={it.id}
                className={`${i === sel ? "on" : ""} ${phase}`}
                onClick={() => setSel(i)}
                title={`${it.sat}: середнє перевищення ${fmt(it.window.mean_excess)} дБ`}
              >
                {d.slice(5)}<span className="yr">{d.slice(0, 4)} {it.sat}</span>
                <span className="bar" style={{ height: `${((it.window.mean_excess ?? 0) / maxVal) * 100}%` }} />
              </button>
            );
          })}
        </div>
        <p className="muted">
          Висота стовпчика: середнє перевищення шумового дна у вікні. Колір: синій до події, оранжевий після, сірий інший рік.
        </p>

        <h2>Шар</h2>
        <label><input type="checkbox" checked={overlay} onChange={(e) => setOverlay(e.target.checked)} /> Показати перевищення шуму</label>
        <label>Прозорість <input type="range" min="0.2" max="1" step="0.05" value={opacity} onChange={(e) => setOpacity(+e.target.value)} /></label>
      </aside>

      <main className="imgmain">
        <div className="frame">
          <img src={`${BASE}${idx.location}/${item.image}`} alt="Знімок Sentinel-1" />
          {overlay && (
            <img className="over" style={{ opacity }} src={`${BASE}${idx.location}/${item.overlay}`} alt="Перевищення шуму" />
          )}
          <div className="cross" title={idx.name} />
        </div>
        <Timeline items={idx.items} event={idx.event} events={events} sel={sel} onSelect={setSel} />
        <div className="analytics">
          <h2>Аналітика: {item.start.slice(0, 16).replace("T", " ")} ({item.sat})</h2>
          <ul>
            <li>Вікно: {idx.half_km * 2}×{idx.half_km * 2} км навколо «{idx.name}».</li>
            <li>
              Середнє перевищення шумового дна у вікні: <b>{fmt(item.window.mean_excess)} дБ</b>, максимум{" "}
              <b>{fmt(item.window.max_excess)} дБ</b>. Частка вікна з перевищенням понад 3 дБ: <b>{pct(item.window.frac3)}</b>,
              понад 6 дБ: <b>{pct(item.window.frac6)}</b>.
            </li>
            <li>
              Уся сцена: середнє <b>{fmt(item.scene.mean_excess)} дБ</b>, понад 3 дБ: <b>{pct(item.scene.frac3)}</b>.
            </li>
            {item.esa && item.esa.n_noise > 0 && (
              <li>
                Власний звіт Sentinel-1 про завади (ESA): виявлено в <b>{item.esa.n_detected}</b> із {item.esa.n_noise}{" "}
                вимірювань шуму, макс. KL-дивергенція <b>{fmt(item.esa.max_kl)}</b>, макс. відношення потужностей у смузі до
                поза смугою <b>{fmt(item.esa.ratio_max)}</b>. Пороги й одиниці в документації не знайдені, тож ці числа
                корисні лише для порівняння знімків між собою і з нашим методом.
              </li>
            )}
          </ul>
          {stats && (
            <p>
              <b>Порівняння, подія {stats.ev}.</b>{" "}
              До неї ({stats.year}, знімків {stats.nb}): середнє {fmt(stats.mb)} дБ, понад 3 дБ у {pct(stats.fb)} вікна.{" "}
              Після (знімків {stats.na}): {fmt(stats.ma)} дБ, {pct(stats.fa)}.{" "}
              Рік раніше ({stats.prevYear}, знімків {stats.np}): {fmt(stats.mp)} дБ, {pct(stats.fp)}.
            </p>
          )}
          <p className="muted">
            Різні супутники (S1A, S1C, S1D) можуть мати різний власний шум; порівнюй знімки того самого супутника.
            Геоприв'язка (RMS): {fmt(item.geo_rms_px, 2)} px.
          </p>
        </div>
      </main>
    </div>
  );
}
