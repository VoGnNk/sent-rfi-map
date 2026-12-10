import { useEffect, useRef } from "react";

// Знімок виводиться через canvas: чорні смуги «немає даних» на краях (поза сценою) стають прозорими,
// і на їх місці видно штриховку. Інакше косі чорні клини виглядають як перекошена картинка.
const cache = new Map(); // src -> Promise<HTMLCanvasElement>
const MIN_RUN = 6;

function load(src) {
  if (!cache.has(src)) {
    cache.set(
      src,
      new Promise((resolve, reject) => {
        const img = new Image();
        img.onload = () => {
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
          resolve(c);
        };
        img.onerror = () => {
          cache.delete(src);
          reject(new Error("не вдалося завантажити знімок"));
        };
        img.src = src;
      })
    );
  }
  return cache.get(src);
}

export function preload(src) {
  load(src).catch(() => {});
}

export default function SarImage({ src, overSrc, showOver, opacity, label }) {
  const ref = useRef(null);
  useEffect(() => {
    let alive = true;
    load(src)
      .then((c) => {
        const cv = ref.current;
        if (!alive || !cv) return;
        cv.width = c.width;
        cv.height = c.height;
        const ctx = cv.getContext("2d");
        ctx.clearRect(0, 0, cv.width, cv.height);
        ctx.drawImage(c, 0, 0);
      })
      .catch(() => {});
    return () => { alive = false; };
  }, [src]);
  return (
    <div className="frame" aria-label={label}>
      <canvas ref={ref} className="base" />
      {showOver && overSrc && <img className="over" style={{ opacity }} src={overSrc} alt="" />}
      <div className="scan" />
      <div className="cross" title={label} />
    </div>
  );
}
