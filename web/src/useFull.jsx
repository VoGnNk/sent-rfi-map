import { tr } from "./i18n.js";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

// Блок на весь екран. Сам елемент лишається тим самим, тож збільшення й вибраний день не губляться.
// Де справжнього повного екрана немає (iPhone), блок просто накриває всю сторінку.
export function useFull() {
  const ref = useRef(null), y = useRef(null), after = useRef(null);
  const [on, setOn] = useState(false);
  const open = useCallback(() => { y.current = window.scrollY; setOn(true); ref.current?.requestFullscreen?.()?.catch(() => {}); }, []);
  const close = useCallback((then) => {
    after.current = typeof then === "function" ? then : null;
    setOn(false);
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  }, []);
  useEffect(() => {
    if (!on) return;
    const fs = () => { if (!document.fullscreenElement) setOn(false); };
    const key = (e) => { if (e.key === "Escape") close(); };
    document.addEventListener("fullscreenchange", fs); window.addEventListener("keydown", key);
    document.body.style.overflow = "hidden";
    return () => { document.removeEventListener("fullscreenchange", fs); window.removeEventListener("keydown", key); document.body.style.overflow = ""; };
  }, [on, close]);
  // Сторінка повертається туди, де була.
  useLayoutEffect(() => {
    if (on || y.current === null) return;
    window.scrollTo(0, y.current); y.current = null;
    const f = after.current; after.current = null;
    if (f) setTimeout(f, 200);
  }, [on]);
  return { ref, on, open, close };
}

export const FullButton = ({ onClick }) => (
  <button className="fsbtn" onClick={onClick} aria-label={tr("На весь екран", "Full screen")} title={tr("На весь екран", "Full screen")}>
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M1 6V1h5M10 1h5v5M15 10v5h-5M6 15H1v-5" fill="none" stroke="currentColor" strokeWidth="2" /></svg>
    <span>{tr("На весь екран", "Full screen")}</span>
  </button>
);
