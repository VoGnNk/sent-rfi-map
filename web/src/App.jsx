import { BRAND, EN, TAGLINE, switchLang, tr } from "./i18n.js";
import { Component, lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";

// Кожна сторінка вантажиться лише тоді, коли її відкрили.
const Story = lazy(() => import("./Story.jsx"));
const ImageView = lazy(() => import("./ImageView.jsx"));
const SceneMap = lazy(() => import("./SceneMap.jsx"));
const Glossary = lazy(() => import("./terms.jsx").then((m) => ({ default: m.Glossary })));
const Tour = lazy(() => import("./Tour.jsx"));
const TABS = [["story", tr("Історія", "Story")], ["images", tr("Знімки", "Images")], ["map", tr("Карта", "Map")], ["terms", tr("Словник", "Glossary")]];
const seen = () => { try { return localStorage.getItem("tour") === "1"; } catch { return true; } };

class Guard extends Component {
  state = { bad: false };
  static getDerivedStateFromError() { return { bad: true }; }
  render() { return this.state.bad ? <p className="wait">{tr("Щось зламалося. Оновіть сторінку.", "Something broke. Reload the page.")}</p> : this.props.children; }
}

// Адреса: #images/rostov/2026-11-05. Тож посиланням на конкретний знімок можна поділитися.
const read = () => {
  const [tab, place, date] = window.location.hash.replace(/^#\/?/, "").split("/");
  return { tab: TABS.some(([k]) => k === tab) ? tab : "story", place: /^[a-z_]+$/.test(place ?? "") ? place : null, date: /^\d{4}-\d\d-\d\d$/.test(date ?? "") ? date : null };
};

export default function App() {
  const [at, setAt] = useState(read);
  const [tour, setTour] = useState(null); // null, "all" (з кнопки) або "images" (саме під час першого візиту)
  const home = useRef("story"); // куди повернутися після підказок
  const { tab } = at, last = useRef([]); // останній відкритий знімок: до нього повертає вкладка «Знімки»
  useEffect(() => {
    const f = () => setAt(read());
    window.addEventListener("popstate", f); window.addEventListener("hashchange", f);
    return () => { window.removeEventListener("popstate", f); window.removeEventListener("hashchange", f); };
  }, []);
  const go = useCallback((t, place, date) => {
    const h = `#${[t, place, date].filter(Boolean).join("/")}`;
    if (h !== window.location.hash) window.history.pushState(null, "", h);
    setAt(read()); window.scrollTo(0, 0);
  }, []);
  // Гортання знімків оновлює адресу без нових кроків у кнопці «Назад».
  const mark = useCallback((place, date) => { last.current = [place, date]; window.history.replaceState(null, "", `#images/${place}/${date}`); }, []);
  // Підказки перемикають сторінки самі, тому в історію браузера їх не пишемо.
  const show = useCallback((t) => { if (read().tab === t) return; window.history.replaceState(null, "", `#${[t, ...(t === "images" ? last.current : [])].join("/")}`); setAt(read()); window.scrollTo(0, 0); }, []);
  const setTab = useCallback((t) => { if (read().tab !== t) go(t, ...(t === "images" ? last.current : [])); }, [go]);
  // Перше відкриття знімків: показуємо підказки один раз.
  useEffect(() => {
    if (tab !== "images" || seen()) return;
    const id = setTimeout(() => { home.current = "images"; setTour("images"); }, 1200);
    return () => clearTimeout(id);
  }, [tab]);
  const endTour = () => { setTour(null); show(home.current); try { localStorage.setItem("tour", "1"); } catch { /* приватний режим */ } };
  return (
    <Guard>
      <nav className="top">
        <a className="brand" href="#story"><img src="/favicon.svg" width="34" height="34" alt="" /><span><b>{BRAND}</b><small>{TAGLINE}</small></span></a>
        <div data-tour="tabs">{TABS.map(([k, t]) => <button key={k} aria-current={tab === k ? "page" : undefined} onClick={() => setTab(k)}>{t}</button>)}</div>
        <button className="lang" onClick={switchLang} lang={EN ? "uk" : "en"} aria-label={EN ? "Українською" : "In English"}>{EN ? "УКР" : "EN"}</button>
        <button className="how" data-tour="how" onClick={() => { home.current = tab; setTour("all"); }}>{tr("Як читати", "How to read")}</button>
      </nav>
      <main>
        <Suspense fallback={<p className="wait">{tr("Завантажую…", "Loading…")}</p>}>
          {tab === "story" && <Story open={(place, date) => go("images", place, date)} goMap={() => go("map")} />}
          {tab === "images" && <ImageView place={at.place} date={at.date} onPick={mark} />}
          {tab === "map" && <SceneMap open={(place, date) => go("images", place, date)} />}
          {tab === "terms" && <Glossary />}
        </Suspense>
      </main>
      {tab !== "map" && (
        <footer>
          <p>{tr("Дані: Copernicus Sentinel-1 (ESA), NASA FIRMS, погода ERA5 через Open-Meteo, ACLED, відкриті Telegram-канали та медіа. Карта: © OpenStreetMap, OpenMapTiles, OpenFreeMap; рельєф Mapzen.", "Data: Copernicus Sentinel-1 (ESA), NASA FIRMS, ERA5 weather via Open-Meteo, ACLED, open Telegram channels and media. Map: © OpenStreetMap, OpenMapTiles, OpenFreeMap; relief by Mapzen.")}</p>
          <p>{tr("Навчальний проєкт. Рівні умовні, це не офіційна оцінка.", "A learning project. The levels are approximate, not an official assessment.")} <a href="https://github.com/VoGnNk/sent-rfi-map" target="_blank" rel="noreferrer">{tr("Код на GitHub", "Code on GitHub")}</a></p>
        </footer>
      )}
      {tour && <Suspense fallback={null}><Tour onClose={endTour} onTab={show} home={home.current} part={tour} /></Suspense>}
    </Guard>
  );
}
