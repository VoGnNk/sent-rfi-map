import { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

// Метрики з RFI-анотацій Sentinel-1. Пороги «норма/завада» невідомі, тому шкала відносна.
const METRICS = {
  det: {
    label: "Частка спрацювань RFI",
    get: (p) => p.det_fraction,
    fmt: (v) => `${(v * 100).toFixed(0)}%`,
  },
  ratio: {
    label: "Співвідношення потужностей (медіана)",
    get: (p) => p.ratio_median,
    fmt: (v) => v.toFixed(2),
  },
  kl: {
    label: "Макс. KL-дивергенція (log10)",
    get: (p) => (p.max_kl > 0 ? Math.log10(p.max_kl) : null),
    fmt: (v) => `10^${v.toFixed(1)}`,
  },
};

function valueOf(scene, metric, pol) {
  const p = scene.pol?.[pol];
  if (!p) return null;
  const v = METRICS[metric].get(p);
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}

function colorOf(v, lo, hi) {
  if (v === null) return "#999";
  const t = hi > lo ? (v - lo) / (hi - lo) : 0;
  const c = Math.min(1, Math.max(0, t));
  return `hsl(${48 - 48 * c} 90% ${62 - 28 * c}%)`;
}

function tip(lines) {
  // textContent замість HTML: дані ніколи не інтерпретуються як розмітка.
  const el = document.createElement("div");
  el.textContent = lines.join(" | ");
  return el;
}

function Chart({ points, fmt }) {
  if (points.length < 2) {
    return <p className="muted">Для графіка треба хоча б 2 сцени над цією локацією.</p>;
  }
  const W = 320, H = 130, P = 28;
  const ts = points.map((p) => Date.parse(p.start));
  const vs = points.map((p) => p.v);
  const t0 = Math.min(...ts), t1 = Math.max(...ts);
  const v0 = Math.min(...vs), v1 = Math.max(...vs);
  const x = (t) => P + (t1 > t0 ? ((t - t0) / (t1 - t0)) * (W - 2 * P) : 0);
  const y = (v) => H - P - (v1 > v0 ? ((v - v0) / (v1 - v0)) * (H - 2 * P) : 0);
  const d = points.map((p, i) => `${i ? "L" : "M"}${x(ts[i])},${y(p.v)}`).join(" ");
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Графік у часі">
      <path d={d} fill="none" stroke="#2060c0" strokeWidth="1.5" />
      {points.map((p, i) => (
        <circle key={p.id} cx={x(ts[i])} cy={y(p.v)} r="3.5" fill="#2060c0">
          <title>{`${p.start.slice(0, 10)}: ${fmt(p.v)}`}</title>
        </circle>
      ))}
      <text x="4" y={y(v1) + 4} fontSize="10">{fmt(v1)}</text>
      <text x="4" y={y(v0) + 4} fontSize="10">{fmt(v0)}</text>
      <text x={P} y={H - 6} fontSize="10">{new Date(t0).toISOString().slice(0, 10)}</text>
      <text x={W - P} y={H - 6} fontSize="10" textAnchor="end">
        {new Date(t1).toISOString().slice(0, 10)}
      </text>
    </svg>
  );
}

export default function App() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [metric, setMetric] = useState("ratio");
  const [pol, setPol] = useState("VV");
  const [day, setDay] = useState("all");
  const [selected, setSelected] = useState(null);

  const mapEl = useRef(null);
  const mapRef = useRef(null);
  const layerRef = useRef(null);

  useEffect(() => {
    fetch(`${import.meta.env.BASE_URL}data/rfi.json`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((j) => {
        if (!Array.isArray(j.scenes) || !Array.isArray(j.locations)) throw new Error("Невірний формат даних");
        setData(j);
      })
      .catch((e) => setError(`Не вдалося завантажити дані: ${e.message}`));
  }, []);

  const days = useMemo(
    () => (data ? [...new Set(data.scenes.map((s) => s.start.slice(0, 10)))].sort() : []),
    [data]
  );

  const visible = useMemo(
    () => (data ? data.scenes.filter((s) => day === "all" || s.start.startsWith(day)) : []),
    [data, day]
  );

  // Шкала кольору рахується по всіх сценах, щоб при зміні дати кольори були порівнянні.
  const range = useMemo(() => {
    if (!data) return [0, 1];
    const vs = data.scenes.map((s) => valueOf(s, metric, pol)).filter((v) => v !== null);
    return vs.length ? [Math.min(...vs), Math.max(...vs)] : [0, 1];
  }, [data, metric, pol]);

  // Ініціалізація карти (один раз).
  useEffect(() => {
    const map = L.map(mapEl.current).setView([45.2, 34.0], 6);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18,
      attribution: "© OpenStreetMap contributors",
    }).addTo(map);
    layerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;
    return () => map.remove();
  }, []);

  // Перемальовування шарів при зміні даних/метрики/вибору.
  useEffect(() => {
    const group = layerRef.current;
    if (!group || !data) return;
    group.clearLayers();
    const fmt = METRICS[metric].fmt;
    visible.forEach((s) => {
      const v = valueOf(s, metric, pol);
      L.polygon(s.ring, {
        color: colorOf(v, range[0], range[1]),
        weight: 1,
        fillColor: colorOf(v, range[0], range[1]),
        fillOpacity: 0.3,
      })
        .bindTooltip(tip([s.start.slice(0, 16).replace("T", " "), `${pol}: ${v === null ? "немає даних" : fmt(v)}`]), { sticky: true })
        .addTo(group);
    });
    data.locations.forEach((loc) => {
      const isSel = selected === loc.id;
      L.circleMarker([loc.lat, loc.lon], {
        radius: isSel ? 9 : 6,
        color: "#fff",
        weight: 2,
        fillColor: loc.kind === "target" ? "#c0392b" : "#2e7d32",
        fillOpacity: 1,
      })
        .bindTooltip(tip([loc.name]))
        .on("click", () => setSelected(loc.id))
        .addTo(group);
    });
  }, [data, visible, metric, pol, range, selected]);

  const selLoc = data?.locations.find((l) => l.id === selected) ?? null;
  const points = useMemo(() => {
    if (!data || !selected) return [];
    return data.scenes
      .filter((s) => s.locations.includes(selected))
      .map((s) => ({ id: s.id, start: s.start, v: valueOf(s, metric, pol) }))
      .filter((p) => p.v !== null);
  }, [data, selected, metric, pol]);

  function focusLocation(loc) {
    setSelected(loc.id);
    mapRef.current?.setView([loc.lat, loc.lon], 8);
  }

  const fmt = METRICS[metric].fmt;
  return (
    <div className="app">
      <aside className="side">
        <h1>Радіозавади Sentinel-1</h1>
        <p className="warn">{data?.disclaimer ?? "Завантаження…"}</p>
        {error && <p role="alert">{error}</p>}

        <h2>Що малювати</h2>
        <label>
          Метрика
          <select value={metric} onChange={(e) => setMetric(e.target.value)}>
            {Object.entries(METRICS).map(([k, m]) => (
              <option key={k} value={k}>{m.label}</option>
            ))}
          </select>
        </label>
        <label>
          Поляризація
          <select value={pol} onChange={(e) => setPol(e.target.value)}>
            <option value="VV">VV</option>
            <option value="VH">VH</option>
          </select>
        </label>
        <label>
          Дата зйомки
          <select value={day} onChange={(e) => setDay(e.target.value)}>
            <option value="all">Усі ({data?.scenes.length ?? 0})</option>
            {days.map((d) => <option key={d} value={d}>{d}</option>)}
          </select>
        </label>
        <div className="legend">
          <span>{fmt(range[0])}</span><div className="bar" /><span>{fmt(range[1])}</span>
        </div>
        <p className="muted">Колір: відносно найменшої/найбільшої сцени в наборі, не за порогом «завада».</p>

        <h2>Локації</h2>
        <ul className="locs">
          {data?.locations.map((l) => (
            <li key={l.id}>
              <button className={selected === l.id ? "on" : ""} onClick={() => focusLocation(l)}>
                {l.name}
                <span className={`badge ${l.kind}`}>{l.kind === "target" ? "ціль" : "контроль"}</span>
              </button>
            </li>
          ))}
        </ul>

        {selLoc && (
          <>
            <h2>{selLoc.name}</h2>
            {selLoc.note && <p className="muted">{selLoc.note}</p>}
            <Chart points={points} fmt={fmt} />
          </>
        )}
        <p className="muted">Згенеровано: {data?.generated ?? "—"}</p>
      </aside>
      <div className="map" ref={mapEl} />
    </div>
  );
}
