import { useEffect, useRef } from "react";

// Знімок виводиться через canvas: чорні смуги «немає даних» на краях (поза сценою) стають прозорими,
// і на їх місці видно штриховку. Основний знімок і червоний шар завантажуються РАЗОМ і міняються
// одночасно, тому старий червоний шар не лишається на новому знімку.
const MIN_RUN = 6;
const MAX_CACHE = 24; // не тримаємо в пам'яті всі кадри (кожен ≈2,5 МБ), інакше відтворення гальмує
const cache = new Map(); // ключ -> Promise<canvas | image>; порядок вставки = давність використання

function loadImage(src) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.crossOrigin = "anonymous"; // для canvas зі знімків на іншому домені (Hugging Face)
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error("не вдалося завантажити знімок"));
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

export function preload(src, overSrc) {
  load(src, true).catch(() => {});
  if (overSrc) load(overSrc, false).catch(() => {});
}

function paint(cv, source) {
  if (!cv) return;
  if (!source) {
    cv.getContext("2d").clearRect(0, 0, cv.width, cv.height);
    return;
  }
  const w = source.naturalWidth || source.width;
  const h = source.naturalHeight || source.height;
  cv.width = w;
  cv.height = h;
  const ctx = cv.getContext("2d");
  ctx.clearRect(0, 0, w, h);
  ctx.drawImage(source, 0, 0);
}

// onPainted викликається, коли кадр справді показано (або не вдалося завантажити): за цим сигналом
// відтворення переходить до наступного знімка, тому воно не «застрягає» і не перескакує недозавантажене.
export default function SarImage({ src, overSrc, showOver, opacity, label, onPainted }) {
  const baseRef = useRef(null);
  const overRef = useRef(null);
  const cb = useRef(onPainted);
  cb.current = onPainted;
  useEffect(() => {
    let alive = true;
    Promise.all([load(src, true), showOver && overSrc ? load(overSrc, false) : Promise.resolve(null)])
      .then(([base, over]) => {
        if (!alive) return;
        paint(baseRef.current, base); // обидва шари малюються в одному кадрі
        paint(overRef.current, over);
        cb.current?.(src);
      })
      .catch(() => { if (alive) cb.current?.(src); });
    return () => { alive = false; };
  }, [src, overSrc, showOver]);
  return (
    <div className="frame" aria-label={label}>
      <canvas ref={baseRef} className="base" />
      <canvas ref={overRef} className="over" style={{ opacity, display: showOver ? "block" : "none" }} />
      <div className="cross" title={label} />
    </div>
  );
}
