import { placeName, tr } from "./i18n.js";
import { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

import { DATA } from "./dataUrl.js";
import { SAT_COLOR, month, nice, passes, pct, shots } from "./insights.js";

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
const HEAT = [[0.02, "#cfe0f3"], [0.05, "#a3c4e6"], [0.1, "#6d9fd3"], [0.2, "#3a74b4"], [1, "#123f78"]]; // верхня межа частки часу, колір
const heat = (v) => HEAT.find(([m]) => v <= m)[1];
const UKRAINE = L.latLngBounds([43.0, 22.0], [56.5, 48.0]);

function Heat({ reg, points }) {
  if (reg === null) return <p>{tr("Завантажую…", "Loading…")}</p>;
  if (reg === false) return <p role="alert">{tr("Дані не завантажились. Оновіть сторінку за хвилину.", "The data did not load. Reload the page in a minute.")}</p>;
  const a = reg.azov, dn = reg.donetsk, ro = reg.rostov, far = Object.entries(reg.far), vo = reg.volgograd, loud = far.filter(([, v]) => v.loud), name = (id) => (id === "control" ? tr("Захід Ірландії", "Western Ireland") : placeName(id, points.find((p) => p.id === id)?.name ?? id));
  const top = Math.max(...reg.places.map((p) => p.sweep)), lim = [0, ...HEAT.map((h) => h[0])];
  return (
    <div className="heat">
      <p>{tr("Що темніша клітинка, то частіше супутник чув сигнал із бігучою частотою, коли дивився сюди.", "The darker the cell, the more often the satellite heard a sweeping signal while looking here.")}</p>
      <ul className="heatkey">{HEAT.map(([, c], i) => <li key={c}><i style={{ background: c }} />{i === HEAT.length - 1 ? tr("понад 20%", "over 20%") : `${lim[i] * 100}–${lim[i + 1] * 100}%`}</li>)}</ul>
      <h2>{tr("Що видно", "What stands out")}</h2>
      <ul className="finds">
        <li><b>{tr("Дві головні зони.", "Two main zones.")}</b> {tr("Біля Керчі та на заході Криму, і у 2025, і у 2026 році. Далі на північ сигнал слабшає.", "Near Kerch and in western Crimea, both in 2025 and in 2026. Further north the signal fades.")}</li>
        <li><b>{tr("Північ Азовського моря.", "Northern Sea of Azov.")}</b> {tr(`До серпня 2026 сигнал чули понад 20% часу на ${a.before[0]} з ${a.before[1]} прольотів, відтоді на ${a.after[0]} з ${a.after[1]}. Це сильний натяк на зміну, але ще не доказ.`, `Before August 2026 the signal was heard over 20% of the time in ${a.before[0]} of ${a.before[1]} passes, since then in ${a.after[0]} of ${a.after[1]}. A strong hint of a change, but not yet proof.`)}</li>
        <li><b>{tr("Донецьк.", "Donetsk.")}</b> {tr(`На знімках із Донецьком сигнал чути частіше: ${pct(dn["2025"])} часу у 2025 році, ${pct(dn["2026"])} у 2026. Зростання видно окремо на двох супутниках. Форма сигналу теж часто інша, ніж у Криму, але таких прольотів лише 7.`, `In images covering Donetsk the signal is heard more often: ${pct(dn["2025"])} of the time in 2025, ${pct(dn["2026"])} in 2026. Two satellites show the rise separately. The shape of the signal also often differs from Crimea, but only 7 passes show it.`)}</li>
        <li><b>{tr("Ростов.", "Rostov.")}</b> {tr(`Коли супутник дивився прямо сюди, сигнал чули ${pct(ro.rostov.sweep, 0)} часу. За ті самі місяці біля Саків ${pct(ro.saky.sweep, 0)}, біля Кримського мосту ${pct(ro.kerch_bridge.sweep, 0)}, біля Севастополя ${pct(ro.sevastopol.sweep, 0)}. Отже, це трохи менше, ніж у Криму, але того самого порядку. Прольотів поки ${ro.rostov.n}.`, `When the satellite looked right here, the signal was heard ${pct(ro.rostov.sweep, 0)} of the time. Over the same months it was ${pct(ro.saky.sweep, 0)} near Saky, ${pct(ro.kerch_bridge.sweep, 0)} near the Crimean Bridge and ${pct(ro.sevastopol.sweep, 0)} near Sevastopol. That is somewhat less than in Crimea but of the same order, based on ${passes(ro.rostov.n)} so far.`)}</li>
        <li><b>{tr("Глибше в Росії переважно тихо.", "Deeper inside Russia it is mostly quiet.")}</b> {far.map(([id, v]) => `${name(id)} ${pct(v.sweep)}`).join(", ")}. {tr("Це частка часу за цілими знімками.", "This is the share of time over full images.")}{loud.length > 0 && tr(` Гучніші знімки, від 3% часу: ${loud.map(([id, v]) => `${name(id)} ${v.loud} з ${v.n}, найбільше ${pct(v.top, 0)}`).join("; ")}.`, ` Louder images, 3% of the time or more: ${loud.map(([id, v]) => `${name(id)} ${v.loud} of ${v.n}, at most ${pct(v.top, 0)}`).join("; ")}.`)}</li>
        <li><b>{tr("Волгоград.", "Volgograd.")}</b> {tr(`До середини липня 2026 слабкий сигнал був помітний на ${vo.before[0]} з ${vo.before[1]} знімків, відтоді на ${vo.after[0]} з ${vo.after[1]}. Але тоді ж змінився набір супутників, а один гучний знімок є і в липні 2025. Тому зміну не підтверджено.`, `Until mid-July 2026 a weak signal was noticeable in ${vo.before[0]} of ${vo.before[1]} images, since then in ${vo.after[0]} of ${vo.after[1]}. But the set of satellites changed at the same time, and there is one loud image in July 2025 too, so the change is not confirmed.`)}</li>
      </ul>
      <h2>{tr("Скільки часу чути сигнал", "How much of the time the signal is heard")}</h2>
      <p className="sub">{tr("Рахуємо лише ті миті, коли супутник дивився на саме місце.", "Only the moments when the satellite looked at the place itself are counted.")}</p>
      <div className="hbars">{reg.places.map((p) => <div key={p.id}><span>{name(p.id)}<small>{p.id === "control" ? shots(p.n) : passes(p.n)}{p.since && tr(`, з ${month(p.since)}`, `, since ${month(p.since)}`)}</small></span><div><i style={{ width: `${(p.sweep / top) * 100}%` }} /></div><b>{p.sweep < 0.0005 ? "0%" : pct(p.sweep, p.sweep < 0.01 ? 1 : 0)}</b></div>)}</div>
      {reg.few.length > 0 && <p className="sub">{tr(`${reg.few.map(name).join(", ")}: прольотів прямо над місцем замало, тому числа немає. Частину записів ще докачуємо.`, `${reg.few.map(name).join(", ")}: too few passes looked right at the place, so there is no number. Some recordings are still being added.`)}</p>}
      <p>{tr("Ірландія тут для перевірки: там такого сигналу бути не повинно, і його справді немає. Отже, це не помилка супутника.", "Ireland is here as a check: no such signal is expected there, and indeed there is none. So this is not a satellite fault.")}</p>
      <p className="sub">{tr(`Карта показує, куди дивився супутник, з точністю до 80 км, а не де стоїть передавач. ${shots(reg.n)} за ${passes(reg.passes)}, ${nice(reg.first)} – ${nice(reg.last)}. Майже всі зроблено рано-вранці, увечері лише ${reg.evening}. Без кольору: менше 5 прольотів.`, `The map shows where the satellite was looking, to within 80 km, not where a transmitter stands. ${shots(reg.n)} from ${passes(reg.passes)}, ${nice(reg.first)} – ${nice(reg.last)}. Almost all were taken early in the morning, only ${reg.evening} in the evening. No colour: fewer than 5 passes.`)}</p>
    </div>
  );
}

export default function SceneMap({ data }) {
  const [satOn, setSatOn] = useState({ S1A: true, S1C: true, S1D: true });
  const [point, setPoint] = useState(data.points[0].id);
  const [hover, setHover] = useState(null);
  const [mode, setMode] = useState("area"); // area: наша ділянка зі знімком усередині, full: контури знімків цілком, heat: де чути заваду
  const [pick, setPick] = useState(null);
  const [index, setIndex] = useState(null);
  const [reg, setReg] = useState(null); // null: ще не питали, false: не завантажилось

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
    if (mode !== "full") return;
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
  const list = useMemo(() => (mode === "full" ? visible : mode === "heat" ? [] : cut ? [...cut.values()].filter((i) => satOn[i.sat]) : []), [mode, cut, visible, satOn]);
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

 // Де чути бігучу частоту: клітинки зі зведення всіх сирих записів.
  useEffect(() => {
    if (mode !== "heat" || reg) return;
    let ok = true;
    fetch(`${DATA}regions.json`).then((r) => (r.ok ? r.json() : Promise.reject())).then((j) => ok && setReg(j)).catch(() => ok && setReg(false));
    return () => { ok = false; };
  }, [mode]); // eslint-disable-line
  useEffect(() => {
    if (mode !== "heat" || !reg) return;
    const g = L.layerGroup().addTo(mapRef.current);
    reg.cells.forEach(([y, x, v, n]) => L.rectangle([[y, x], [y + reg.dlat, x + reg.dlon]], { pane: "shot", stroke: false, fillColor: heat(v), fillOpacity: 0.68 })
      .bindTooltip(tip([tr(`Сигнал чути ${pct(v)} часу`, `Signal heard ${pct(v)} of the time`), passes(n)]), { sticky: true }).addTo(g));
    mapRef.current.fitBounds([[42.9, 31.2], [56.9, 48.9]]);
    return () => g.remove();
  }, [mode, reg]);

  // Масштаб: у режимі ділянки під рамку, у режимі контурів ширше.
  useEffect(() => {
    const p = data.points.find((x) => x.id === point), map = mapRef.current;
    if (mode === "heat") return;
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
        <h1>{mode === "heat" ? tr("Де чути завади", "Where interference is heard") : tr("Де літав супутник", "Where the satellite flew")}</h1>
        <div className="seg" role="group" aria-label={tr("Що показувати на карті", "What to show on the map")} data-tour="mapmode">
          <button aria-pressed={mode === "area"} onClick={() => setMode("area")}>{tr("Наша ділянка", "Our area")}</button>
          <button aria-pressed={mode === "full"} onClick={() => setMode("full")}>{tr("Знімки цілком", "Full images")}</button>
          <button aria-pressed={mode === "heat"} onClick={() => setMode("heat")}>{tr("Де завади", "Interference")}</button>
        </div>
        {mode === "heat" ? <Heat reg={reg} points={data.points} /> : (<>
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
        </>)}
      </aside>
      <div className="mapbox" data-tour="map"><div className="map" ref={mapEl} />{shot && <p className="maplabel">{nice(picked.start.slice(0, 10))}, {picked.sat}</p>}</div>
    </div>
  );
}
