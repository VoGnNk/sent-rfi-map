import { DATA } from "./dataUrl.js";
import { useEffect, useState } from "react";
import ImageView from "./ImageView.jsx";
import SceneMap from "./SceneMap.jsx";
import Analysis from "./Analysis.jsx";

export default function App() {
  const [tab, setTab] = useState("images");
  const [data, setData] = useState(null); // {points, scenes, generated}
  const [error, setError] = useState("");

  useEffect(() => {
    fetch(`${DATA}scenes.json`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((j) => {
        if (!Array.isArray(j.points) || !Array.isArray(j.scenes)) throw new Error("Невірний формат даних");
        setData(j);
      })
      .catch((e) => setError(`Дані ще не завантажились. Оновіть сторінку за хвилину. (${e.message})`));
  }, []);

  return (
    <div className="shell">
      <nav className="tabs">
        <span className="logo">RFI//PROBE</span>
        <button className={tab === "images" ? "on" : ""} onClick={() => setTab("images")}>Знімки</button>
        <button className={tab === "scenes" ? "on" : ""} onClick={() => setTab("scenes")}>Карта сцен</button>
        <button className={tab === "analysis" ? "on" : ""} onClick={() => setTab("analysis")}>Аналіз завад</button>
      </nav>
      {error && <p role="alert" style={{ padding: 14 }}>{error}</p>}
      {data && tab === "images" && <ImageView locations={data.points} />}
      {data && tab === "scenes" && <SceneMap data={data} />}
      {tab === "analysis" && <Analysis />}
    </div>
  );
}
