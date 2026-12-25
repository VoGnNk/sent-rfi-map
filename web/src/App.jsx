import { BRAND, EN, TAGLINE, switchLang, tr } from "./i18n.js";
import { Component, lazy, Suspense, useEffect, useState } from "react";
import { DATA } from "./dataUrl.js";
import ImageView from "./ImageView.jsx";
import Tour from "./Tour.jsx";
import { Glossary } from "./terms.jsx";

const SceneMap = lazy(() => import("./SceneMap.jsx"));
const TABS = [["images", tr("Знімки", "Images")], ["map", tr("Карта", "Map")], ["terms", tr("Словник", "Glossary")]];
const seen = () => { try { return localStorage.getItem("tour") === "1"; } catch { return true; } };

class Guard extends Component {
  state = { bad: false };
  static getDerivedStateFromError() { return { bad: true }; }
  render() { return this.state.bad ? <p className="wait">{tr("Щось зламалося. Оновіть сторінку.", "Something broke. Reload the page.")}</p> : this.props.children; }
}

export default function App() {
  const [tab, setTab] = useState("images");
  const [data, setData] = useState(null);
  const [error, setError] = useState(false);
  const [tour, setTour] = useState(false);
  useEffect(() => {
    fetch(`${DATA}scenes.json`).then((r) => (r.ok ? r.json() : Promise.reject()))
      .then((j) => { if (!Array.isArray(j.points) || !Array.isArray(j.scenes)) throw 0; setData(j); if (!seen()) setTimeout(() => setTour(true), 900); })
      .catch(() => setError(true));
  }, []);
  const endTour = () => { setTour(false); setTab("images"); try { localStorage.setItem("tour", "1"); } catch { /* приватний режим */ } };
  return (
    <Guard>
      <nav className="top">
        <a className="brand" href="/"><img src="/favicon.svg" width="34" height="34" alt="" /><span><b>{BRAND}</b><small>{TAGLINE}</small></span></a>
        <div>{TABS.map(([k, t]) => <button key={k} aria-current={tab === k ? "page" : undefined} onClick={() => setTab(k)}>{t}</button>)}</div>
        <button className="lang" onClick={switchLang} lang={EN ? "uk" : "en"} aria-label={EN ? "Українською" : "In English"}>{EN ? "УКР" : "EN"}</button>
        <button className="how" data-tour="how" onClick={() => { setTab("images"); setTimeout(() => setTour(true), 60); }}>{tr("Як читати", "How to read")}</button>
      </nav>
      <main>
        {error && <p className="wait" role="alert">{tr("Дані не завантажились. Оновіть сторінку за хвилину.", "The data did not load. Reload the page in a minute.")}</p>}
        {!data && !error && <p className="wait">{tr("Завантажую…", "Loading…")}</p>}
        {data && tab === "images" && <ImageView points={data.points} />}
        {data && tab === "map" && <Suspense fallback={<p className="wait">{tr("Завантажую карту…", "Loading the map…")}</p>}><SceneMap data={data} /></Suspense>}
        {tab === "terms" && <Glossary />}
      </main>
      {tab !== "map" && (
        <footer>
          <p>{tr("Дані: Copernicus Sentinel-1 (ESA), NASA FIRMS, погода ERA5 через Open-Meteo, ACLED, відкриті Telegram-канали та медіа.", "Data: Copernicus Sentinel-1 (ESA), NASA FIRMS, ERA5 weather via Open-Meteo, ACLED, open Telegram channels and media.")}</p>
          <p>{tr("Навчальний проєкт. Рівні умовні, це не офіційна оцінка.", "A learning project. The levels are approximate, not an official assessment.")} <a href="https://github.com/VoGnNk/sent-rfi-map" target="_blank" rel="noreferrer">{tr("Код на GitHub", "Code on GitHub")}</a></p>
        </footer>
      )}
      {tour && data && <Tour onClose={endTour} onTab={setTab} />}
    </Guard>
  );
}
