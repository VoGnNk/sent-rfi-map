// Карта «Історії»: дві готові картинки, лінії рівня й підписи. Рух робить CSS, тому навантаження на процесор майже немає.
import { placeName, tr } from "./i18n.js";
import { useLayoutEffect, useRef, useState } from "react";
import M from "./mapdata.json";

const W = 2000;
const merc = (lat, lon) => { const s = Math.sin((lat * Math.PI) / 180); return [(lon + 180) / 360, 0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)]; };
const [[S0, W0], [N0, E0]] = M.sheets.overview, [X0, Y0] = merc(N0, W0), [X1, Y1] = merc(S0, E0), K = W / (X1 - X0), H = (Y1 - Y0) * K;
const px = (lat, lon) => { const [x, y] = merc(lat, lon); return [(x - X0) * K, (y - Y0) * K]; };
const [sa, sb] = [px(M.sheets.south[1][0], M.sheets.south[0][1]), px(M.sheets.south[0][0], M.sheets.south[1][1])];
const LINES = M.lines.map((l) => ({ v: l.v, d: "M" + l.p.map(([a, b]) => px(a, b).map((z) => z.toFixed(1)).join(" ")).join("L") }));
export const KEY = [["5%", "#9c4a00"], ["10%", "#e27808"], ["20%", "#ffb02e"], ["30%", "#ffe296"]];

export default function StoryMap({ view, at = [] }) {
  const box = useRef(null), [size, setSize] = useState(null);
  useLayoutEffect(() => {
    const f = () => setSize([box.current.clientWidth, box.current.clientHeight]), ro = new ResizeObserver(f);
    ro.observe(box.current); f(); return () => ro.disconnect();
  }, []);
  let t = null, scale = 1, labels = [];
  if (size) {
    const a = px(view[1][0], view[0][1]), b = px(view[0][0], view[1][1]), wide = size[0] > 700;
    // картка з текстом стоїть ліворуч (на телефоні внизу), тому місце показуємо у вільній частині
    const x0 = wide ? Math.max(20, (size[0] - 1240) / 2) + 440 : 0, h = wide ? size[1] : size[1] * 0.52, s = Math.max(size[0] / W, size[1] / H, Math.min((size[0] - x0) / (b[0] - a[0]), h / (b[1] - a[1])));
    // не виходимо за край картинки
    const tx = Math.min(0, Math.max(size[0] - W * s, (size[0] + x0) / 2 - ((a[0] + b[0]) / 2) * s)), ty = Math.min(0, Math.max(size[1] - H * s, h / 2 - ((a[1] + b[1]) / 2) * s));
    scale = s; t = `translate(${tx}px,${ty}px) scale(${s})`;
    const put = (o, name, hot) => { const [x, y] = px(o.lat, o.lon); return { x: x * s + tx, y: y * s + ty, name, hot }; };
    const all = [...M.points.filter((p) => at.includes(p.id)).map((p) => put(p, placeName(p.id, p.name).replace(/ \(.*/, ""), true)), ...M.cities.map((c) => put(c, tr(c.uk, c.en)))];
    for (const l of all) if (l.x > 30 && l.x < size[0] - 90 && l.y > 24 && l.y < size[1] - 60 && !labels.some((o) => o.name === l.name || (Math.abs(o.y - l.y) < 24 && Math.abs(o.x - l.x) < 110))) labels.push(l);
  }
  return (
    <div className="st-map" ref={box} role="img" aria-label={tr("Карта: де частіше чути бігучу частоту. Найяскравіше біля Керчі та на заході Криму.", "Map: where the sweeping signal is heard more often. Brightest near Kerch and in western Crimea.")}>
      {t && <div className="world" style={{ width: W, height: H, transform: t, "--s": scale }}>
        <img src="/map/overview_heat.webp" alt="" decoding="async" style={{ width: W, height: H }} />
        <img src="/map/south_heat.webp" alt="" decoding="async" loading="lazy" style={{ left: sa[0], top: sa[1], width: sb[0] - sa[0], height: sb[1] - sa[1] }} />
        <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H}>{LINES.map((l, i) => <path key={i} d={l.d} className={`c${l.v}`} />)}</svg>
      </div>}
      <div className="labs" key={`${view}${size}`}>{labels.map((l) => <span key={l.name} className={l.hot ? "hot" : ""} style={{ left: l.x, top: l.y }}>{l.name}</span>)}</div>
      <p className="key"><span>{tr("Сигнал чути, частка часу", "Signal heard, share of time")}</span>{KEY.map(([n, c]) => <span key={n}><i style={{ background: c }} />{n}</span>)}</p>
      <p className="cred">© OpenStreetMap, OpenMapTiles, Mapzen</p>
    </div>
  );
}
