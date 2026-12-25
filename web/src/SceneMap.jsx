import { placeName, tr } from "./i18n.js";
import { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

import { DATA } from "./dataUrl.js";
import { SAT_COLOR, nice } from "./insights.js";

function tip(lines) {
  // textContent замість HTML: дані ніколи не інтерпретуються як розмітка.
  const el = document.createElement("div");
  el.textContent = lines.join(" | ");
  return el;
}

const HALF_KM = 20; // ділянка, яку вирізаємо зі знімка: 40 на 40 км навколо точки
const area = (p) => {
  const a = HALF_KM / 111.32, b = a / Math.cos((p.lat * Math.PI) / 180);
  return L.latLngBounds([p.lat - a, p.lon - b], [p.lat + a, p.lon + b]);
};
const UKRAINE = L.latLngBounds([43.0, 22.0], [56.5, 48.0]);

export default function SceneMap({ data }) {
  const [satOn, setSatOn] = useState({ S1A: true, S1C: true, S1D: true });
  const [point, setPoint] = useState(data.points[0].id);
  const [hover, setHover] = useState(null);
  const [mode, setMode] = useState("area"); // area: наша ділянка зі знімком усередині, full: контури знімків цілком
  const [pick, setPick] = useState(null);
  const [index, setIndex] = useState(null);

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

  const countByPoint = useMemo(() => {
    const m = {};
    for (const p of data.points) m[p.id] = data.scenes.filter((s) => s.points.includes(p.id)).length;
    return m;
  }, [data]);

  // Карта: ініціалізація один раз.
  useEffect(() => {
    // Фокус: Україна і південний захід Росії (до Москви й Волгограда), без решти світу.
    const map = L.map(mapEl.current, { maxBounds: UKRAINE.pad(0.05), maxBoundsViscosity: 1.0 });
    map.fitBounds(UKRAINE);
    map.setMinZoom(map.getZoom()); // далі за цей масштаб віддалятись не можна
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18,
      attribution: "© OpenStreetMap contributors",
    }).addTo(map);
    sceneLayer.current = L.layerGroup().addTo(map);
    pointLayer.current = L.layerGroup().addTo(map);
    map.createPane("shot").style.zIndex = 350; // знімок під контурами й точками
    mapRef.current = map;
    return () => map.remove();
  }, []);

  // Контури сцен.
  useEffect(() => {
    const g = sceneLayer.current;
    if (!g) return;
    g.clearLayers();
    polys.current = {};
    if (mode === "area") return;
    visible.forEach((s) => {
      const poly = L.polygon(s.ring, {
        color: SAT_COLOR[s.sat] ?? "#555",
        weight: 1.2,
        fillColor: SAT_COLOR[s.sat] ?? "#555",
        fillOpacity: 0,
      })
        .bindTooltip(tip([s.start.slice(0, 16).replace("T", " ") + " UTC", s.sat, s.pass === "AM" ? tr("ранок", "morning") : tr("вечір", "evening")]), { sticky: true })
        .on("mouseover", () => setHover(s.id))
        .on("mouseout", () => setHover(null))
        .addTo(g);
      polys.current[s.id] = poly;
    });
  }, [visible, mode]);

  // Перелік вирізаних знімків вибраного місця.
  useEffect(() => {
    setIndex(null);
    if (point === "all") return;
    let ok = true;
    fetch(`${DATA}images/${point}/index.json`).then((r) => (r.ok ? r.json() : null)).then((j) => ok && setIndex(j)).catch(() => {});
    return () => { ok = false; };
  }, [point]);

  // У режимі ділянки показуємо лише дні, для яких вирізано знімок.
  const cut = useMemo(() => (mode === "area" && index?.location === point ? new Map(index.items.map((i) => [i.id, i])) : null), [mode, index, point]);
  const list = useMemo(() => (mode === "full" ? visible : cut ? [...cut.values()].filter((i) => satOn[i.sat]) : []), [mode, cut, visible, satOn]);
  const picked = list.find((s) => s.id === pick) ?? list[list.length - 1];
  const shot = (picked && cut?.get(picked.id)) || null;

  // Наша ділянка: рамка навколо кожного місця, у вибраній лежить сам знімок.
  useEffect(() => {
    if (mode !== "area" || !mapRef.current) return;
    const g = L.layerGroup().addTo(mapRef.current);
    data.points.forEach((p) => L.rectangle(area(p), { color: point === p.id ? "#d7261e" : "#101416", weight: point === p.id ? 3 : 1.2, fillOpacity: 0, interactive: false }).addTo(g));
    return () => g.remove();
  }, [data, point, mode]);
  useEffect(() => {
    if (!shot) return;
    const o = L.imageOverlay(`${DATA}images/${point}/${shot.image}`, [shot.bounds.slice(0, 2), shot.bounds.slice(2)], { pane: "shot", opacity: 0.92, alt: tr("Знімок супутника", "Satellite image"), crossOrigin: "anonymous" }).addTo(mapRef.current);
    return () => o.remove();
  }, [shot, point]);

  // Масштаб: у режимі ділянки під рамку, у режимі контурів ширше.
  useEffect(() => {
    const p = data.points.find((x) => x.id === point), map = mapRef.current;
    if (!p) map.fitBounds(UKRAINE); else if (mode === "area") map.fitBounds(area(p).pad(0.12)); else map.setView([p.lat, p.lon], 7);
  }, [data, point, mode]);

  // Підсвічування сцени, на яку навели у списку чи на карті.
  useEffect(() => {
    Object.entries(polys.current).forEach(([id, poly]) => {
      const on = id === hover;
      poly.setStyle({ weight: on ? 3 : 1.2, fillOpacity: on ? 0.22 : 0 });
      if (on) poly.bringToFront();
    });
  }, [hover, visible, mode]);

  // Точки.
  useEffect(() => {
    const g = pointLayer.current;
    if (!g) return;
    g.clearLayers();
    data.points.forEach((p) => {
      L.circleMarker([p.lat, p.lon], {
        radius: point === p.id ? 10 : 7,
        color: mode === "area" && point === p.id ? "#d7261e" : "#fff",
        weight: 2,
        fillColor: point === p.id ? "#d7261e" : "#111",
        fillOpacity: mode === "area" && point === p.id ? 0 : 1,
      })
        .bindTooltip(tip([placeName(p.id, p.name)]), { permanent: false })
        .on("click", () => setPoint(p.id))
        .addTo(g);
    });
  }, [data, point, mode]);

  function focusScene(s) {
    const poly = polys.current[s.id];
    if (poly && mapRef.current) mapRef.current.fitBounds(poly.getBounds(), { maxZoom: 9 });
  }

  return (
    <div className="mapview">
      <aside>
        <h1>{tr("Де літав супутник", "Where the satellite flew")}</h1>
        <div className="seg" role="group" aria-label={tr("Що показувати на карті", "What to show on the map")} data-tour="mapmode">
          <button aria-pressed={mode === "area"} onClick={() => setMode("area")}>{tr("Наша ділянка", "Our area")}</button>
          <button aria-pressed={mode === "full"} onClick={() => setMode("full")}>{tr("Знімки цілком", "Full images")}</button>
        </div>
        <p>{mode === "area" ? tr("Рамка це ділянка 40 на 40 км, яку ми вирізаємо зі знімка й перевіряємо. У червоній рамці лежить знімок вибраного дня.", "The frame is the 40 by 40 km area we cut out of the image and check. The red frame holds the image for the selected day.") : tr("Кожен контур це один знімок цілком, приблизно 250 на 170 км. Кружечок це місце, яке ми перевіряємо.", "Each outline is one full image, about 250 by 170 km. The dot is the place we check.")}</p>
        <label>{tr("Місце", "Place")}
          <select value={point} onChange={(e) => setPoint(e.target.value)}>
            <option value="all">{tr("Усі місця", "All places")}</option>
            {data.points.map((p) => <option key={p.id} value={p.id}>{placeName(p.id, p.name)}{mode === "full" && ` (${countByPoint[p.id]})`}</option>)}
          </select>
        </label>
        {mode === "area" && point === "all" ? (
          <ul className="scenelist" data-tour="maplist">
            {data.points.map((p) => <li key={p.id}><button onClick={() => setPoint(p.id)}>{placeName(p.id, p.name)}</button></li>)}
          </ul>
        ) : (<>
        <fieldset>
          <legend>{tr("Супутники", "Satellites")}</legend>
          {sats.map((s) => (
            <label key={s} className="check">
              <input type="checkbox" checked={!!satOn[s]} onChange={(e) => setSatOn({ ...satOn, [s]: e.target.checked })} />
              <i className="dotk" style={{ background: SAT_COLOR[s] ?? "#555" }} />{s}
            </label>
          ))}
        </fieldset>
        <h2>{tr("Знімків", "Images")}: {list.length}</h2>
        <ul className="scenelist" data-tour="maplist">
          {[...list].reverse().map((s) => (
            <li key={s.id}>
              <button className={s.id === hover || (mode === "area" && point !== "all" && s.id === picked?.id) ? "on" : ""} onMouseEnter={() => setHover(s.id)} onMouseLeave={() => setHover(null)} onFocus={() => setHover(s.id)} onBlur={() => setHover(null)} aria-pressed={mode === "area" ? s.id === picked?.id : undefined} onClick={() => { setPick(s.id); if (mode === "full") focusScene(s); }}>
                <i className="dotk" style={{ background: SAT_COLOR[s.sat] ?? "#555" }} />{nice(s.start.slice(0, 10))}<span>{s.sat}</span>
              </button>
            </li>
          ))}
        </ul>
        </>)}
      </aside>
      <div className="mapbox" data-tour="map"><div className="map" ref={mapEl} />{shot && <p className="maplabel">{nice(picked.start.slice(0, 10))}, {picked.sat}</p>}</div>
    </div>
  );
}
