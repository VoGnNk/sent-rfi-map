import { placeName, tr } from "./i18n.js";
import { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

import { DATA } from "./dataUrl.js";
import M from "./mapdata.json";
import { KEY } from "./StoryMap.jsx";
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
const UKRAINE = L.latLngBounds([43.6, 29.5], [50.6, 42.5]);
const HEATBOX = [[43.4, 30.6], [50.4, 43.4]];
// Власні квадрати 512 на 512. На звичайному екрані кладемо їх 1:1 (учетверо менше запитів), на екрані з подвійними пікселями стискаємо вдвічі, щоб було чітко.
const HD = L.Browser.retina;
const tiles = (dir, top, extra) => L.tileLayer(`/map/${dir}/{z}/{x}_{y}.webp`, { pane: "base", bounds: M.sheets.overview, noWrap: true, keepBuffer: 1, updateWhenZooming: false, tileSize: HD ? 256 : 512, zoomOffset: HD ? 0 : -1, minNativeZoom: HD ? 5 : 6, maxNativeZoom: HD ? top : top + 1, ...extra });
const DEEP = M.deep.map((b) => L.latLngBounds(b)); // тут є найдокладніші квадрати
// Підпис міста без власного шару: звичайний текст поверх карти.
const label = (c, cls) => { const e = document.createElement("span"); e.textContent = tr(c.uk, c.en); return L.marker([c.lat, c.lon], { interactive: false, keyboard: false, pane: cls === "under" ? "under" : "markerPane", icon: L.divIcon({ className: `town ${cls}`, html: e, iconSize: [0, 0] }) }); };

function Heat({ reg }) {
  if (reg === null) return <p>{tr("Завантажую…", "Loading…")}</p>;
  if (reg === false) return <p role="alert">{tr("Дані не завантажились. Оновіть сторінку за хвилину.", "The data did not load. Reload the page in a minute.")}</p>;
  const a = reg.azov, dn = reg.donetsk, ro = reg.rostov, far = Object.entries(reg.far), vo = reg.volgograd, ku = reg.kursk, loud = far.filter(([, v]) => v.loud), name = (id) => (id === "control" ? tr("Захід Ірландії", "Western Ireland") : placeName(id, M.points.find((p) => p.id === id)?.name ?? id));
  const top = Math.max(...reg.places.map((p) => p.sweep));
  return (
    <div className="heat">
      <p>{tr("Що яскравіше, то частіше супутник чув сигнал із бігучою частотою, коли дивився сюди. Лінії це рівень 5, 10 і 20% часу. Наведіть на карту, щоб побачити число.", "The brighter it is, the more often the satellite heard a sweeping signal while looking here. Lines mark 5, 10 and 20% of the time. Point at the map to see the number.")}</p>
<ul className="heatkey">{KEY.map(([n, c]) => <li key={n}><i style={{ background: c }} />{n}</li>)}<li><i className="nodata" />{tr("мало прольотів", "too few passes")}</li></ul>
      <h2>{tr("Що видно", "What stands out")}</h2>
      <ul className="finds">
        <li><b>{tr("Дві головні зони.", "Two main zones.")}</b> {tr("Біля Керчі та на заході Криму, і у 2025, і у 2026 році. Далі на північ сигнал слабшає.", "Near Kerch and in western Crimea, both in 2025 and in 2026. Further north the signal fades.")}</li>
        <li><b>{tr("Скрізь ті самі чотири типи сигналу.", "The same four signal types everywhere.")}</b> {tr("Вони різняться швидкістю, з якою біжить частота. Графік є в повній аналітиці, вкладка «Усі знімки».", "They differ in how fast the frequency climbs. The chart is in the full analysis, under “All images”.")}</li>
        <li><b>{tr("Північ Азовського моря.", "Northern Sea of Azov.")}</b> {tr(`До серпня 2026 сигнал чули понад 20% часу на ${a.before[0]} з ${a.before[1]} прольотів, відтоді на ${a.after[0]} з ${a.after[1]}. Це сильний натяк на зміну, але ще не доказ.`, `Before August 2026 the signal was heard over 20% of the time in ${a.before[0]} of ${a.before[1]} passes, since then in ${a.after[0]} of ${a.after[1]}. A strong hint of a change, but not yet proof.`)}</li>
        <li><b>{tr("Донецьк.", "Donetsk.")}</b> {tr(`На знімках із Донецьком сигнал чути частіше: ${pct(dn["2025"])} часу у 2025 році, ${pct(dn["2026"])} у 2026. Зростання видно окремо на двох супутниках. Форма сигналу теж часто інша, ніж у Криму, але таких прольотів лише 7.`, `In images covering Donetsk the signal is heard more often: ${pct(dn["2025"])} of the time in 2025, ${pct(dn["2026"])} in 2026. Two satellites show the rise separately. The shape of the signal also often differs from Crimea, but only 7 passes show it.`)}</li>
        <li><b>{tr("Ростов.", "Rostov.")}</b> {tr(`Коли супутник дивився прямо сюди, сигнал чули ${pct(ro.rostov.sweep, 0)} часу. За ті самі місяці біля Саків ${pct(ro.saky.sweep, 0)}, біля Кримського мосту ${pct(ro.kerch_bridge.sweep, 0)}, біля Севастополя ${pct(ro.sevastopol.sweep, 0)}. Отже, це трохи менше, ніж у Криму, але того самого порядку. Усього прольотів ${ro.rostov.n}.`, `When the satellite looked right here, the signal was heard ${pct(ro.rostov.sweep, 0)} of the time. Over the same months it was ${pct(ro.saky.sweep, 0)} near Saky, ${pct(ro.kerch_bridge.sweep, 0)} near the Crimean Bridge and ${pct(ro.sevastopol.sweep, 0)} near Sevastopol. That is somewhat less than in Crimea but of the same order, based on ${passes(ro.rostov.n)}.`)}</li>
        <li><b>{tr("Глибше в Росії переважно тихо.", "Deeper inside Russia it is mostly quiet.")}</b> {far.map(([id, v]) => `${name(id)} ${pct(v.sweep)}`).join(", ")}. {tr("Це частка часу за цілими знімками.", "This is the share of time over full images.")}{loud.length > 0 && tr(` Гучніші знімки, від 3% часу: ${loud.map(([id, v]) => `${name(id)} ${v.loud} з ${v.n}, найбільше ${pct(v.top, 0)}`).join("; ")}.`, ` Louder images, 3% of the time or more: ${loud.map(([id, v]) => `${name(id)} ${v.loud} of ${v.n}, at most ${pct(v.top, 0)}`).join("; ")}.`)}</li>
        <li><b>{tr("Курськ.", "Kursk.")}</b> {tr(`До кінця травня 2025 сигнал чули від 3% часу на ${ku.before[0]} з ${ku.before[1]} знімків, після того на ${ku.after[0]} з ${ku.after[1]}. Різницю видно і на знімках одного супутника. Але гучних знімків мало, тому це натяк, а не доказ.`, `Until the end of May 2025 the signal was heard 3% of the time or more in ${ku.before[0]} of ${ku.before[1]} images, since then in ${ku.after[0]} of ${ku.after[1]}. A single satellite shows the difference too. But there are few loud images, so this is a hint, not proof.`)}</li>
        <li><b>{tr("Волгоград.", "Volgograd.")}</b> {tr(`До середини липня 2026 слабкий сигнал був помітний на ${vo.before[0]} з ${vo.before[1]} знімків, відтоді на ${vo.after[0]} з ${vo.after[1]}. Але тоді ж змінився набір супутників, а гучніші знімки траплялися і навесні та влітку 2025. Тому зміну не підтверджено.`, `Until mid-July 2026 a weak signal was noticeable in ${vo.before[0]} of ${vo.before[1]} images, since then in ${vo.after[0]} of ${vo.after[1]}. But the set of satellites changed at the same time, and there were louder images in spring and summer 2025 too, so the change is not confirmed.`)}</li>
      </ul>
      <h2>{tr("Скільки часу чути сигнал", "How much of the time the signal is heard")}</h2>
      <p className="sub">{tr("Рахуємо лише ті миті, коли супутник дивився на саме місце.", "Only the moments when the satellite looked at the place itself are counted.")}</p>
      <div className="hbars swp">{reg.places.map((p) => <div key={p.id}><span>{name(p.id)}<small>{p.id === "control" ? shots(p.n) : passes(p.n)}{p.since && tr(`, з ${month(p.since)}`, `, since ${month(p.since)}`)}</small></span><div><i style={{ width: `${(p.sweep / top) * 100}%` }} /></div><b>{p.sweep < 0.0005 ? "0%" : pct(p.sweep, p.sweep < 0.01 ? 1 : 0)}</b></div>)}</div>
      {reg.few.length > 0 && <p className="sub">{tr(`${reg.few.map(name).join(", ")}: прольотів прямо над місцем замало, тому числа немає.`, `${reg.few.map(name).join(", ")}: too few passes looked right at the place, so there is no number.`)}</p>}
      <p>{tr("Ірландія тут для перевірки: там такого сигналу бути не повинно, і його справді немає. Отже, це не помилка супутника.", "Ireland is here as a check: no such signal is expected there, and indeed there is none. So this is not a satellite fault.")}</p>
      <p className="sub">{tr(`Карта показує, куди дивився супутник, з точністю до 80 км, а не де стоїть передавач. ${shots(reg.n)} за ${passes(reg.passes)}, ${nice(reg.first)} – ${nice(reg.last)}. Майже всі зроблено рано-вранці, увечері лише ${reg.evening}. Темне: менше 5 прольотів.`, `The map shows where the satellite was looking, to within 80 km, not where a transmitter stands. ${shots(reg.n)} from ${passes(reg.passes)}, ${nice(reg.first)} – ${nice(reg.last)}. Almost all were taken early in the morning, only ${reg.evening} in the evening. Dark: fewer than 5 passes.`)}</p>
    </div>
  );
}

const points = M.points;
export default function SceneMap({ open }) {
  const [scenes, setScenes] = useState(null); // контури всіх знімків: великий файл, потрібен лише режиму «Знімки цілком»
  const [satOn, setSatOn] = useState({ S1A: true, S1C: true, S1D: true });
  const [point, setPoint] = useState(points[0].id);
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

  const sats = ["S1A", "S1C", "S1D"];

  const visible = useMemo(
    () => (scenes ?? []).filter((s) => satOn[s.sat] && (point === "all" || s.points.includes(point))),
    [scenes, satOn, point]
  );

  const countByPoint = useMemo(() => {
    const m = {};
    for (const p of points) m[p.id] = (scenes ?? []).filter((s) => s.points.includes(p.id)).length;
    return m;
  }, [scenes]);
  useEffect(() => {
    if (mode !== "full" || scenes) return;
    let ok = true;
    fetch(`${DATA}scenes.json`).then((r) => (r.ok ? r.json() : Promise.reject())).then((j) => ok && setScenes(j.scenes)).catch(() => ok && setScenes([]));
    return () => { ok = false; };
  }, [mode]); // eslint-disable-line

  // Карта: ініціалізація один раз.
  useEffect(() => {
    // Фокус: Україна і південний захід Росії (до Москви й Волгограда), без решти світу.
    const map = L.map(mapEl.current, { maxBounds: L.latLngBounds(M.sheets.overview), maxBoundsViscosity: 1.0, maxZoom: 11, zoomSnap: 0.5, attributionControl: false });
    L.control.attribution({ prefix: false }).addAttribution("© OpenStreetMap, OpenMapTiles, Mapzen").addTo(map);
    map.fitBounds(UKRAINE);
    map.setMinZoom(map.getBoundsZoom(M.sheets.overview, true)); // карта завжди закриває все вікно
    map.createPane("base").style.zIndex = 150;
    map.createPane("under").style.zIndex = 340; // підписи поруч зі знімком, але не поверх нього
    sceneLayer.current = L.layerGroup().addTo(map);
    pointLayer.current = L.layerGroup().addTo(map);
    map.createPane("shot").style.zIndex = 350; // знімок під контурами й точками
    mapRef.current = map;
    return () => map.remove();
  }, []);

  // Власна карта: готові квадрати, браузер бере лише видимі.
  useEffect(() => {
    const map = mapRef.current, g = L.layerGroup().addTo(map), dark = mode === "heat";
    if (dark) tiles("h", 8).addTo(g);
    else { tiles("t", 9).addTo(g); DEEP.forEach((b) => tiles("t", 10, { bounds: b, minZoom: HD ? 10 : 10.5, minNativeZoom: HD ? 10 : 11, zIndex: 2 }).addTo(g)); }
    // Наближаємо рівно доти, доки карта лишається чіткою: біля наших місць далі, ніж деінде.
    const cap = () => { map.options.maxZoom = dark ? 9 : Math.max(map.getZoom(), DEEP.some((b) => b.contains(map.getCenter())) ? 11 : 10); map.fire("zoomlevelschange"); };
    cap(); map.on("moveend", cap);
    const names = M.cities.map((c) => [c, label(c, dark ? "dark" : ""), points.some((p) => Math.hypot(p.lat - c.lat, p.lon - c.lon) < 0.2)]).sort((a, b) => b[2] - a[2]);
    const far = L.layerGroup(), near = L.layerGroup((M.near[point] ?? []).map((c) => label(c, "under")));
    const pick = () => { const close = map.getZoom() >= 9 && mode === "area" && point !== "all"; map.removeLayer(close ? far : near); (close ? near : far).addTo(map);
      // Назви не налізають одна на одну: спершу наші місця, решта лише там, де лишилось місце.
      const busy = [];
      far.clearLayers();
      names.forEach(([c, m]) => {
        const p = map.project([c.lat, c.lon]), w = tr(c.uk, c.en).length * 3.8 + 3;
        if (busy.some(([x, y, v]) => Math.abs(x - p.x) < v + w && Math.abs(y - p.y) < 17)) return;
        busy.push([p.x, p.y, w]); far.addLayer(m);
      });
    };
    pick(); map.on("zoomend", pick);
    return () => { map.off("moveend", cap); map.off("zoomend", pick); g.remove(); far.remove(); near.remove(); };
  }, [mode, point]);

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
    points.forEach((p) => L.rectangle(area(p), { color: point === p.id ? "#d7261e" : "#101416", weight: point === p.id ? 3 : 1.2, fillOpacity: 0, interactive: false }).addTo(g));
    return () => g.remove();
  }, [point, mode]);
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
    M.lines.forEach((l) => L.polyline(l.p, { pane: "shot", color: "#fff", weight: l.v === 20 ? 2.2 : l.v === 10 ? 1.5 : 1, opacity: l.v === 5 ? 0.55 : 0.85, interactive: false, smoothFactor: 1.5 }).addTo(g));
    const map = mapRef.current, at = new Map(reg.cells.map(([y, x, v, n]) => [`${Math.round(y * 10)}:${Math.round(x * 10)}`, [v, n]])), [y0, x0] = reg.cells.reduce((m, c) => [Math.min(m[0], c[0]), Math.min(m[1], c[1])], [99, 99]);
    const tt = L.tooltip({ direction: "top", offset: [0, -8], opacity: 1 });
    const over = (e) => {
      const y = y0 + Math.floor((e.latlng.lat - y0) / reg.dlat + 1e-6) * reg.dlat, x = x0 + Math.floor((e.latlng.lng - x0) / reg.dlon + 1e-6) * reg.dlon, c = at.get(`${Math.round(y * 10)}:${Math.round(x * 10)}`);
      if (!c) { tt.remove(); return; }
      tt.setLatLng(e.latlng).setContent(tip([tr(`Сигнал чути ${pct(c[0])} часу`, `Signal heard ${pct(c[0])} of the time`), passes(c[1])])).addTo(map);
    };
    const out = () => tt.remove();
    map.on("mousemove click", over); map.on("mouseout", out);
    return () => { map.off("mousemove click", over); map.off("mouseout", out); tt.remove(); g.remove(); };
  }, [mode, reg]);

  // Масштаб: у режимі ділянки під рамку, у режимі контурів ширше.
  useEffect(() => {
    const p = points.find((x) => x.id === point), map = mapRef.current;
    if (mode === "heat") { map.fitBounds(HEATBOX); return; }
    map.options.maxZoom = 11; // після переходу обмеження поставить шар карти
    if (!p) map.fitBounds(UKRAINE); else if (mode === "area") map.fitBounds(area(p).pad(0.06)); else map.setView([p.lat, p.lon], 7);
  }, [point, mode]);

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
    points.forEach((p) => {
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
  }, [point, mode]);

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
        {mode === "heat" ? <Heat reg={reg} /> : (<>
        <p>{mode === "area" ? tr("Рамка це ділянка 40 на 40 км, яку ми вирізаємо зі знімка й перевіряємо. У червоній рамці лежить знімок вибраного дня.", "The frame is the 40 by 40 km area we cut out of the image and check. The red frame holds the image for the selected day.") : tr("Кожен контур це один знімок цілком, приблизно 250 на 170 км. Кружечок це місце, яке ми перевіряємо.", "Each outline is one full image, about 250 by 170 km. The dot is the place we check.")}</p>
        <label>{tr("Місце", "Place")}
          <select value={point} onChange={(e) => setPoint(e.target.value)}>
            <option value="all">{tr("Усі місця", "All places")}</option>
            {points.map((p) => <option key={p.id} value={p.id}>{placeName(p.id, p.name)}{mode === "full" && ` (${countByPoint[p.id]})`}</option>)}
          </select>
        </label>
        {mode === "area" && point === "all" ? (
          <ul className="scenelist" data-tour="maplist">
            {points.map((p) => <li key={p.id}><button onClick={() => setPoint(p.id)}>{placeName(p.id, p.name)}</button></li>)}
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
        <h2>{mode === "full" && !scenes ? tr("Завантажую…", "Loading…") : `${tr("Знімків", "Images")}: ${list.length}`}</h2>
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
      <div className={`mapbox${mode === "heat" ? " dark" : ""}`} data-tour="map"><div className="map" ref={mapEl} />{shot && <button className="maplabel" onClick={() => open(point, picked.start.slice(0, 10))}>{nice(picked.start.slice(0, 10))}, {picked.sat}<u>{tr("відкрити", "open")}</u></button>}</div>
    </div>
  );
}
