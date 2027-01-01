import { tr } from "./i18n.js";
import { useEffect, useRef, useState } from "react";
import { FullButton } from "./useFull.jsx";

// Знімок це звичайний WebP із прозорими краями там, де даних немає. Спершу показуємо малу версію, тоді повну.
const ready = new Map(); // адреса -> Promise, що знімок завантажено й розпаковано
function load(src) {
  if (!ready.has(src)) {
    const img = new Image();
    img.src = src;
    const p = img.decode().then(() => src);
    p.catch(() => ready.delete(src));
    ready.set(src, p);
    while (ready.size > 24) ready.delete(ready.keys().next().value);
  }
  return ready.get(src);
}
export const preload = (src) => { load(src).catch(() => {}); };

// Коли сторінку востаннє гортали коліщатком (подія дійшла до вікна, тобто знімок її не забрав).
let pageWheel = -1e9;
if (typeof window !== "undefined") window.addEventListener("wheel", (e) => { if (!e.defaultPrevented) pageWheel = performance.now(); }, { passive: true });

export const HOME = { z: 1, x: 0.5, y: 0.5 }; // масштаб і центр вигляду в частках знімка
// ax, ay: у скільки разів рамка ширша й вища за квадрат знімка (на весь екран вона не квадратна).
const clampView = (v, ax = 1, ay = 1) => {
  const z = Math.min(8, Math.max(1, v.z)), hx = Math.min(0.5, (0.5 * ax) / z), hy = Math.min(0.5, (0.5 * ay) / z);
  return { z, x: Math.min(1 - hx, Math.max(hx, v.x)), y: Math.min(1 - hy, Math.max(hy, v.y)) };
};
// Квадрат знімка всередині рамки: сторона, лівий і верхній край, пропорції.
const stage = (el) => { const r = el.getBoundingClientRect(), s = Math.min(r.width, r.height) || 1; return { s, left: r.left + (r.width - s) / 2, top: r.top + (r.height - s) / 2, ax: r.width / s, ay: r.height / s }; };

// onPainted: кадр справді намальовано, тож відтворення може йти далі. view/setView спільні для двох знімків у порівнянні.
export default function SarImage({ src, small, label, onPainted, view: extView, setView: extSet, km = 40, full }) {
  const box = useRef(null);
  const cb = useRef(onPainted);
  cb.current = onPainted;
  const [own, setOwn] = useState(HOME);
  const [failed, setFailed] = useState(false);
  const [pic, setPic] = useState(null);
  const view = extView ?? own, setView = extSet ?? setOwn;
  const vr = useRef(view);
  vr.current = view;
  const pts = useRef(new Map());
  const lastZoom = useRef(-1e9);
  useEffect(() => {
    let alive = true, full = false;
    setFailed(false);
    if (small) load(small).then(() => alive && !full && setPic(small)).catch(() => {});
    load(src).then(() => { if (alive) { full = true; setPic(src); cb.current?.(src); } })
      .catch(() => { if (alive) { setFailed(true); cb.current?.(src); } });
    return () => { alive = false; };
  }, [src, small]);

  const zoomAt = (k, px = 0.5, py = 0.5) => {
    const v = vr.current, z = Math.min(8, Math.max(1, v.z * k));
    const g = stage(box.current);
    setView(clampView({ z, x: v.x + (px - 0.5) * (1 / v.z - 1 / z), y: v.y + (py - 0.5) * (1 / v.z - 1 / z) }, g.ax, g.ay));
  };
  // Рамка змінила розмір (відкрили чи закрили повний екран): повертаємо вигляд у межі знімка.
  const sv = useRef(setView);
  sv.current = setView;
  useEffect(() => {
    const ro = new ResizeObserver(() => {
      if (!box.current) return; // сторінку вже змінили
      const v = vr.current, g = stage(box.current), w = clampView(v, g.ax, g.ay);
      if (Math.abs(w.x - v.x) + Math.abs(w.y - v.y) > 1e-6) sv.current(w);
    });
    ro.observe(box.current);
    return () => ro.disconnect();
  }, []);
  useEffect(() => {
    const el = box.current;
    const wheel = (e) => {
      // Над знімком коліщатко масштабує одразу. Сторінці його лишаємо у двох випадках: вона вже гортається
      // (курсор просто наїхав на знімок) або знімок цілий і зменшувати нікуди.
      const now = performance.now(), idle = now - pageWheel > 350;
      if (!e.ctrlKey && !idle) return;
      if (!e.ctrlKey && vr.current.z === 1 && e.deltaY > 0) {
        if (now - lastZoom.current < 700) e.preventDefault(); // щойно зменшували: не зриваємось у гортання
        return;
      }
      lastZoom.current = now;
      e.stopPropagation();
      e.preventDefault();
      const r = stage(el);
      zoomAt(Math.exp(-Math.max(-150, Math.min(150, e.deltaMode ? e.deltaY * 33 : e.deltaY)) * 0.0022), (e.clientX - r.left) / r.s, (e.clientY - r.top) / r.s);
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
  }); // eslint-disable-line

  const down = (e) => {
    if (e.target.closest("button")) return;
    pts.current.set(e.pointerId, [e.clientX, e.clientY]);
    if (vr.current.z > 1 || pts.current.size > 1) box.current.setPointerCapture(e.pointerId);
  };
  const move = (e) => {
    const p = pts.current, a = p.get(e.pointerId);
    if (!a) return;
    const r = stage(box.current), v = vr.current;
    if (p.size === 2) {
      const o = [...p.entries()].find(([id]) => id !== e.pointerId)[1];
      const d0 = Math.hypot(a[0] - o[0], a[1] - o[1]), d1 = Math.hypot(e.clientX - o[0], e.clientY - o[1]);
      if (d0 > 5) zoomAt(d1 / d0, ((e.clientX + o[0]) / 2 - r.left) / r.s, ((e.clientY + o[1]) / 2 - r.top) / r.s);
    } else if (v.z > 1) {
      setView(clampView({ z: v.z, x: v.x - (e.clientX - a[0]) / r.s / v.z, y: v.y - (e.clientY - a[1]) / r.s / v.z }, r.ax, r.ay));
    }
    p.set(e.pointerId, [e.clientX, e.clientY]);
  };
  const up = (e) => pts.current.delete(e.pointerId);
  const at = (p, c) => `${((p - c) * view.z + 0.5) * 100}%`;
  const bar = [1, 2, 5, 10].filter((k) => (k * view.z) / km <= 0.3).pop() ?? 1;

  return (
    <div className={`frame${view.z > 1 ? " zoomed" : ""}`} ref={box} onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up}
         onDoubleClick={(e) => { if (e.target.closest("button")) return; const r = stage(box.current); zoomAt(2, (e.clientX - r.left) / r.s, (e.clientY - r.top) / r.s); }}>
      <div className="stage">
      {pic && <img src={pic} alt={label} draggable="false"
              style={{ transform: `translate(${(0.5 - view.x) * view.z * 100}%, ${(0.5 - view.y) * view.z * 100}%) scale(${view.z})` }} />}
      <div className="cross" style={{ left: at(0.5, view.x), top: at(0.5, view.y) }} />
      </div>
      {failed && <p className="failed">{tr("Знімок не завантажився. Перевірте з'єднання й виберіть його ще раз.", "The image did not load. Check the connection and select it again.")}</p>}
      <div className="scale" style={{ width: `calc(var(--side) * ${(bar * view.z) / km})` }}>{bar} {tr("км", "km")}</div>
      <p className="hint">{view.z > 1 ? tr("Тягніть, щоб рухати", "Drag to move") : tr("Коліщатко збільшує", "Scroll to zoom")}</p>
      <div className="zoom">
        <button onClick={() => zoomAt(1.6)} aria-label={tr("Збільшити", "Zoom in")} title={tr("Збільшити", "Zoom in")}>+</button>
        <button onClick={() => zoomAt(1 / 1.6)} disabled={view.z === 1} aria-label={tr("Зменшити", "Zoom out")} title={tr("Зменшити", "Zoom out")}>−</button>
        {view.z > 1 && <button className="reset" onClick={() => setView(HOME)}>{tr("Скинути", "Reset")}</button>}
        {full && !full.on && <FullButton onClick={full.open} />}
      </div>
    </div>
  );
}
