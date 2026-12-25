import { tr } from "./i18n.js";
import { useEffect, useRef, useState } from "react";

// Знімок виводиться через canvas: чорні смуги «немає даних» на краях (поза сценою) стають прозорими,
// і на їх місці видно штриховку. 
const MIN_RUN = 6;
const MAX_CACHE = 24; // не тримаємо в пам'яті всі кадри (кожен ≈2,5 МБ), інакше відтворення гальмує
const cache = new Map(); // ключ -> Promise<canvas | image>; порядок вставки = давність використання

function loadImage(src) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.crossOrigin = "anonymous"; // для canvas зі знімків на іншому домені (Hugging Face)
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error("image load failed"));
    img.src = src;
  });
}

function maskNodata(img) {
  const c = document.createElement("canvas");
  c.width = img.naturalWidth;
  c.height = img.naturalHeight;
  const ctx = c.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(img, 0, 0);
  const id = ctx.getImageData(0, 0, c.width, c.height);
  const d = id.data;
  const w = c.width;
  for (let y = 0; y < c.height; y++) {
    const row = y * w * 4;
    let lead = 0;
    while (lead < w && d[row + lead * 4] === 0) lead++;
    let trail = 0;
    while (trail < w - lead && d[row + (w - 1 - trail) * 4] === 0) trail++;
    if (lead >= MIN_RUN) for (let x = 0; x < lead; x++) d[row + x * 4 + 3] = 0;
    if (trail >= MIN_RUN) for (let x = w - trail; x < w; x++) d[row + x * 4 + 3] = 0;
  }
  ctx.putImageData(id, 0, 0);
  return c;
}

function load(src, mask) {
  const key = `${mask ? "m" : "r"}:${src}`;
  let p = cache.get(key);
  if (p) {
    cache.delete(key); // освіжаємо порядок
    cache.set(key, p);
    return p;
  }
  p = loadImage(src).then((img) => (mask ? maskNodata(img) : img));
  p.catch(() => cache.delete(key));
  cache.set(key, p);
  while (cache.size > MAX_CACHE) cache.delete(cache.keys().next().value);
  return p;
}

export function preload(src) {
  load(src, true).catch(() => {});
}

// Коли сторінку востаннє гортали коліщатком (подія дійшла до вікна, тобто знімок її не забрав).
let pageWheel = -1e9;
if (typeof window !== "undefined") window.addEventListener("wheel", (e) => { if (!e.defaultPrevented) pageWheel = performance.now(); }, { passive: true });

export const HOME = { z: 1, x: 0.5, y: 0.5 }; // масштаб і центр вигляду в частках знімка
const clampView = (v) => {
  const z = Math.min(8, Math.max(1, v.z)), h = 0.5 / z;
  return { z, x: Math.min(1 - h, Math.max(h, v.x)), y: Math.min(1 - h, Math.max(h, v.y)) };
};

// onPainted: кадр справді намальовано, тож відтворення може йти далі. view/setView спільні для двох знімків у порівнянні.
export default function SarImage({ src, label, onPainted, view: extView, setView: extSet, km = 40 }) {
  const cv = useRef(null), box = useRef(null);
  const cb = useRef(onPainted);
  cb.current = onPainted;
  const [own, setOwn] = useState(HOME);
  const [failed, setFailed] = useState(false);
  const view = extView ?? own, setView = extSet ?? setOwn;
  const vr = useRef(view);
  vr.current = view;
  const pts = useRef(new Map());
  const lastZoom = useRef(-1e9);
  useEffect(() => {
    let alive = true;
    load(src, true)
      .then((img) => {
        if (!alive || !cv.current) return;
        cv.current.width = img.width; cv.current.height = img.height;
        cv.current.getContext("2d").drawImage(img, 0, 0);
        setFailed(false);
        cb.current?.(src);
      })
      .catch(() => { if (alive) { setFailed(true); cb.current?.(src); } });
    return () => { alive = false; };
  }, [src]);

  const zoomAt = (k, px = 0.5, py = 0.5) => {
    const v = vr.current, z = Math.min(8, Math.max(1, v.z * k));
    setView(clampView({ z, x: v.x + (px - 0.5) * (1 / v.z - 1 / z), y: v.y + (py - 0.5) * (1 / v.z - 1 / z) }));
  };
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
      const r = el.getBoundingClientRect();
      zoomAt(Math.exp(-Math.max(-150, Math.min(150, e.deltaMode ? e.deltaY * 33 : e.deltaY)) * 0.0022), (e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height);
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
    const r = box.current.getBoundingClientRect(), v = vr.current;
    if (p.size === 2) {
      const o = [...p.entries()].find(([id]) => id !== e.pointerId)[1];
      const d0 = Math.hypot(a[0] - o[0], a[1] - o[1]), d1 = Math.hypot(e.clientX - o[0], e.clientY - o[1]);
      if (d0 > 5) zoomAt(d1 / d0, ((e.clientX + o[0]) / 2 - r.left) / r.width, ((e.clientY + o[1]) / 2 - r.top) / r.height);
    } else if (v.z > 1) {
      setView(clampView({ z: v.z, x: v.x - (e.clientX - a[0]) / r.width / v.z, y: v.y - (e.clientY - a[1]) / r.height / v.z }));
    }
    p.set(e.pointerId, [e.clientX, e.clientY]);
  };
  const up = (e) => pts.current.delete(e.pointerId);
  const at = (p, c) => `${((p - c) * view.z + 0.5) * 100}%`;
  const bar = [1, 2, 5, 10].filter((k) => (k * view.z) / km <= 0.3).pop() ?? 1;

  return (
    <div className={`frame${view.z > 1 ? " zoomed" : ""}`} ref={box} onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up}
         onDoubleClick={(e) => { const r = box.current.getBoundingClientRect(); zoomAt(2, (e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height); }}>
      <canvas ref={cv} role="img" aria-label={label}
              style={{ transform: `translate(${(0.5 - view.x) * view.z * 100}%, ${(0.5 - view.y) * view.z * 100}%) scale(${view.z})` }} />
      <div className="cross" style={{ left: at(0.5, view.x), top: at(0.5, view.y) }} />
      {failed && <p className="failed">{tr("Знімок не завантажився. Перевірте з'єднання й виберіть його ще раз.", "The image did not load. Check the connection and select it again.")}</p>}
      <div className="scale" style={{ width: `${((bar * view.z) / km) * 100}%` }}>{bar} {tr("км", "km")}</div>
      <p className="hint">{view.z > 1 ? tr("Тягніть, щоб рухати", "Drag to move") : tr("Коліщатко збільшує", "Scroll to zoom")}</p>
      <div className="zoom">
        <button onClick={() => zoomAt(1.6)} aria-label={tr("Збільшити", "Zoom in")} title={tr("Збільшити", "Zoom in")}>+</button>
        <button onClick={() => zoomAt(1 / 1.6)} disabled={view.z === 1} aria-label={tr("Зменшити", "Zoom out")} title={tr("Зменшити", "Zoom out")}>−</button>
        {view.z > 1 && <button className="reset" onClick={() => setView(HOME)}>{tr("Увесь знімок", "Full image")}</button>}
      </div>
    </div>
  );
}
