import { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

export const SAT_COLOR = { S1A: "#2060c0", S1C: "#2e8b57", S1D: "#8a3ab9", S1B: "#888" };

function tip(lines) {
  // textContent замість HTML: дані ніколи не інтерпретуються як розмітка.
  const el = document.createElement("div");
  el.textContent = lines.join(" | ");
  return el;
}

export default function SceneMap({ data }) {
  const [satOn, setSatOn] = useState({}); // sat -> true, якщо увімкнено (типово не вибрано жоден)
  const [point, setPoint] = useState("all");
  const [hover, setHover] = useState(null);

  const mapEl = useRef(null);
  const mapRef = useRef(null);
  const sceneLayer = useRef(null);
  const pointLayer = useRef(null);
  const polys = useRef({}); // id -> L.polygon

  const sats = useMemo(() => [...new Set(data.scenes.map((s) => s.sat))].sort(), [data]);

  const visible = useMemo(
    () => data.scenes.filter((s) => satOn[s.sat] && (point === "all" || s.points.includes(point))),
    [data, satOn, point]
  );

  const totalGb = visible.reduce((a, s) => a + s.size_gb, 0);
  const countByPoint = useMemo(() => {
    const m = {};
    for (const p of data.points) m[p.id] = data.scenes.filter((s) => s.points.includes(p.id)).length;
    return m;
  }, [data]);

  // Карта: ініціалізація один раз.
  useEffect(() => {
    // Фокус: Україна і південний захід Росії (до Москви й Волгограда), без решти світу.
    const ukraine = L.latLngBounds([43.0, 22.0], [56.5, 48.0]);
    const map = L.map(mapEl.current, { maxBounds: ukraine.pad(0.05), maxBoundsViscosity: 1.0 });
    map.fitBounds(ukraine);
    map.setMinZoom(map.getZoom()); // далі за цей масштаб віддалятись не можна
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18,
      attribution: "© OpenStreetMap contributors",
    }).addTo(map);
    sceneLayer.current = L.layerGroup().addTo(map);
    pointLayer.current = L.layerGroup().addTo(map);
    mapRef.current = map;
    return () => map.remove();
  }, []);

  // Контури сцен.
  useEffect(() => {
    const g = sceneLayer.current;
    if (!g) return;
    g.clearLayers();
    polys.current = {};
    visible.forEach((s) => {
      const poly = L.polygon(s.ring, {
        color: SAT_COLOR[s.sat] ?? "#555",
        weight: 1.2,
        fillColor: SAT_COLOR[s.sat] ?? "#555",
        fillOpacity: 0.03,
      })
        .bindTooltip(tip([s.start.slice(0, 16).replace("T", " "), s.sat, s.pass, `${s.size_gb} ГБ`]), { sticky: true })
        .on("mouseover", () => setHover(s.id))
        .on("mouseout", () => setHover(null))
        .addTo(g);
      polys.current[s.id] = poly;
    });
  }, [visible]);

  // Підсвічування сцени, на яку навели у списку чи на карті.
  useEffect(() => {
    Object.entries(polys.current).forEach(([id, poly]) => {
      const on = id === hover;
      poly.setStyle({ weight: on ? 3 : 1.2, fillOpacity: on ? 0.22 : 0.03 });
      if (on) poly.bringToFront();
    });
  }, [hover, visible]);

  // Точки.
  useEffect(() => {
    const g = pointLayer.current;
    if (!g) return;
    g.clearLayers();
    data.points.forEach((p) => {
      L.circleMarker([p.lat, p.lon], {
        radius: point === p.id ? 10 : 7,
        color: "#fff",
        weight: 2,
        fillColor: p.kind === "target" ? "#c0392b" : "#2e7d32",
        fillOpacity: 1,
      })
        .bindTooltip(tip([p.name, `сцен: ${countByPoint[p.id]}`]), { permanent: false })
        .on("click", () => setPoint(p.id))
        .addTo(g);
    });
  }, [data, point, countByPoint]);

  function focusScene(s) {
    const poly = polys.current[s.id];
    if (poly && mapRef.current) mapRef.current.fitBounds(poly.getBounds(), { maxZoom: 9 });
  }

  function focusPoint(id) {
    setPoint(id);
    const p = data.points.find((x) => x.id === id);
    if (p && mapRef.current) mapRef.current.setView([p.lat, p.lon], 8);
  }

  return (
    <div className="app">
      <aside className="side">
        <h1>Які знімки ми взяли</h1>
        <p className="muted">
          Кожен контур це одна сцена Sentinel-1 (~250×170 км, ≈0,8 ГБ). Показані ті, що завантажені для наших
          точок. «Оброблено» означає, що великий файл після аналізу видалено, лишились картинки й числа.
        </p>

        <h2>Супутник</h2>
        {!sats.some((s) => satOn[s]) && <p className="muted">Познач супутник, щоб побачити його сцени.</p>}
        {sats.map((s) => {
          const n = data.scenes.filter((x) => x.sat === s).length;
          return (
            <label key={s}>
              <input
                type="checkbox"
                checked={!!satOn[s]}
                onChange={(e) => setSatOn({ ...satOn, [s]: e.target.checked })}
              />{" "}
              <span style={{ color: SAT_COLOR[s] ?? "#555" }}>●</span> {s} <span className="muted">({n})</span>
            </label>
          );
        })}

        <h2>Точка перевірки</h2>
        <select value={point} onChange={(e) => (e.target.value === "all" ? setPoint("all") : focusPoint(e.target.value))}>
          <option value="all">Усі точки</option>
          {data.points.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} ({countByPoint[p.id]})
            </option>
          ))}
        </select>
        <p className="muted">Червоні кружечки: наші точки перевірки. Клік по точці на карті вибирає її.</p>

        <h2>
          Сцени: {visible.length}, {totalGb.toFixed(1)} ГБ
        </h2>
        <ul className="scenelist">
          {[...visible].reverse().map((s) => (
            <li
              key={s.id}
              className={s.id === hover ? "on" : ""}
              onMouseEnter={() => setHover(s.id)}
              onMouseLeave={() => setHover(null)}
              onClick={() => focusScene(s)}
            >
              <span style={{ color: SAT_COLOR[s.sat] ?? "#555" }}>●</span> {s.start.slice(0, 10)} {s.start.slice(11, 16)}{" "}
              <b>{s.sat}</b> <span className="muted">{s.pass} · {s.size_gb} ГБ{s.on_disk ? "" : " · оброблено"}</span>
            </li>
          ))}
        </ul>
        <p className="muted">Оновлено: {data.generated}</p>
      </aside>
      <div className="map" ref={mapEl} />
    </div>
  );
}
