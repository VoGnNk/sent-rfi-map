import { DATA } from "./dataUrl.js";
import { useEffect, useMemo, useState } from "react";
import Compare from "./Compare.jsx";
import SarImage, { preload } from "./SarImage.jsx";
import Timeline from "./Timeline.jsx";
import { Glossary, Term, Tip } from "./terms.jsx";
import { day, fmt, level, pct, verdict } from "./insights.js";

const BASE = `${DATA}images/`;
const SPEEDS = [{ label: "повільно", ms: 1600 }, { label: "звичайно", ms: 900 }, { label: "швидко", ms: 450 }];

export default function ImageView({ locations }) {
  const [indexes, setIndexes] = useState({});
  const [loc, setLoc] = useState(null);
  const [sel, setSel] = useState(null);
  const [overlay, setOverlay] = useState(true);
  const [opacity, setOpacity] = useState(0.9);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [events, setEvents] = useState(null);
  const [shown, setShown] = useState(null); // id знімка, який зараз справді намальовано
  const [mode, setMode] = useState("raw"); // raw = сирий надлишок, clean = мінус статика треку
  const [weather, setWeather] = useState(null);

  useEffect(() => {
    let alive = true;
    (async () => {
      const found = {};
      for (const l of locations) {
        try {
          const r = await fetch(`${BASE}${l.id}/index.json`);
          if (!r.ok) continue;
          const j = await r.json();
          if (Array.isArray(j.items) && j.items.length) found[l.id] = j;
        } catch {
          /* немає даних для точки */
        }
      }
      if (!alive) return;
      setIndexes(found);
      const first = Object.keys(found)[0];
      if (first) {
        setLoc(first);
        setSel(found[first].items.length - 1);
      }
    })();
    return () => { alive = false; };
  }, [locations]);

  useEffect(() => {
    setEvents(null);
    if (!loc) return;
    let alive = true;
    fetch(`${DATA}events/${loc}.json`)
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => alive && setEvents(j && Array.isArray(j.firms_daily) ? j : null))
      .catch(() => {});
    return () => { alive = false; };
  }, [loc]);

  useEffect(() => {
    setWeather(null);
    if (!loc) return;
    let alive = true;
    fetch(`${DATA}weather/${loc}.json`)
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => alive && setWeather(j && j.by_scene ? j.by_scene : null))
      .catch(() => {});
    return () => { alive = false; };
  }, [loc]);

  const rawIdx = loc ? indexes[loc] : null;
  const hasClean = !!rawIdx && rawIdx.items.some((i) => i.clean);
  // У режимі «очищений» підміняємо метрики й червоний шар; решта сторінки працює без змін.
  const idx = useMemo(() => {
    if (!rawIdx) return null;
    return {
      ...rawIdx,
      items: rawIdx.items.map((i) =>
        mode === "clean" && i.clean
          ? { ...i, rawWindow: i.window, window: { ...i.window, ...i.clean }, overlay: i.overlay_clean }
          : i),
    };
  }, [rawIdx, mode]);
  const n = idx ? idx.items.length : 0;

  // Відтворення: наступний знімок лише після того, як поточний намальовано, і з паузою вибраної довжини.
  const curId = idx && sel !== null ? idx.items[sel].id : null;
  useEffect(() => {
    if (!playing || !n || curId === null || shown !== curId) return;
    const t = setTimeout(() => setSel((s) => (s === null ? 0 : (s + 1) % n)), SPEEDS[speed].ms);
    return () => clearTimeout(t);
  }, [playing, speed, n, shown, curId]);

  // Підвантажуємо наступні кадри наперед (знімок і червоний шар разом).
  useEffect(() => {
    if (!idx || sel === null) return;
    for (let k = 1; k <= 3; k++) {
      const it = idx.items[(sel + k) % n];
      preload(`${BASE}${idx.location}/${it.image}`, `${BASE}${idx.location}/${it.overlay}`);
    }
  }, [idx, sel, n]);

  if (!idx || sel === null) {
    return (
      <div className="imgview">
        <p className="muted" style={{ padding: 14 }}>
          Немає знімків. Згенеруй їх командою <code>rfi-probe run-all</code> (див. README).
        </p>
      </div>
    );
  }

  const item = idx.items[sel];
  // Рівні («спокійно» тощо) відкалібровані під сирий надлишок, для очищеного їх не показуємо.
  const lvl = (v, it = item) => (mode === "clean" ? { name: "очищене", cls: "na" } : level(v, it.detector === "stack"));
  const lv = lvl(item.window.mean_excess);
  const esa = item.esa && item.esa.n_noise > 0 ? item.esa : null;
  const DB = <Term k="db">дБ</Term>;
  const wx = weather ? weather[item.id] : null;
  const cleaned = mode === "clean" && item.rawWindow;

  return (
    <div className="imgview">
      <aside className="side">
        <h1>Знімки Sentinel-1</h1>
        <p className="warn">
          ПРОТОТИП. Червоний шар показує, наскільки «шумове дно» радара вище за норму (дБ) уздовж смуг знімка. Це ознака
          сторонніх радіовипромінювань у C-діапазоні, але вона не доводить РЕБ і не каже, чиє джерело. Також можливі
          інструментальні ефекти конкретного супутника.
        </p>

        <h2>Область</h2>
        <select
          value={loc}
          onChange={(e) => { setPlaying(false); setLoc(e.target.value); setSel(indexes[e.target.value].items.length - 1); }}
        >
          {Object.values(indexes).map((j) => <option key={j.location} value={j.location}>{j.name} ({j.items.length})</option>)}
        </select>

        <h2>Дата зйомки</h2>
        <div className="dates">
          {idx.items.map((it, i) => {
            const d = day(it);
            return (
              <button key={it.id} className={`${i === sel ? "on" : ""} ${lvl(it.window.mean_excess, it).cls}`}
                      onClick={() => { setPlaying(false); setSel(i); }}
                      title={`${d} ${it.sat}: перевищення ${fmt(it.window.mean_excess)} дБ (${lvl(it.window.mean_excess, it).name})`}>
                <b>{d.slice(5)}</b>
                <small>{d.slice(0, 4)} {it.sat}</small>
              </button>
            );
          })}
        </div>

        <h2>Шар</h2>
        {!hasClean && (
          <p className="muted">
            Для цієї точки червоний шар рахується <Term k="stack">по стеку знімків</Term>: кожен піксель порівнюється з тим, яким він
            буває на цьому місці при тій самій геометрії зйомки. Окремий «очищений» шар не потрібен.
          </p>
        )}
        {!hasClean && (
          <ul className="legend">
            <li><span className="sw red" /> завада (пройшла перевірку на смугу)</li>
            <li><span className="sw blue" /> відкинуто: море (хвилювання, вітер)</li>
            <li><span className="sw green" /> відкинуто: суша (поля, вегетація, лід)</li>
          </ul>
        )}
        {hasClean && <>
        <label>
          <input type="radio" name="mode" checked={mode === "raw"} onChange={() => setMode("raw")} />{" "}
          <Tip text="Сирий надлишок шумового дна, як він є. Включає і звичайні для місця ефекти (море, суша, геометрія треку).">Сирий</Tip>
        </label>
        <label>
          <input type="radio" name="mode" checked={mode === "clean"} onChange={() => setMode("clean")} />{" "}
          <Tip text="Сирий надлишок мінус звичайне для цього місця й треку (статика). Лишається те, що змінилось саме в цей день. Постійні джерела теж зникають.">Очищений</Tip>
        </label>
        </>}
        <label>
          <input type="checkbox" checked={overlay} onChange={(e) => setOverlay(e.target.checked)} />{" "}
          <Tip text="Червоний шар на знімку: де «шумове дно» радара вище за спокійний рівень. Чим червоніше й щільніше, тим сильніше перевищення.">
            Показати перевищення шуму
          </Tip>
        </label>
        <label>
          <Tip text="Наскільки видно червоний шар: 1 це майже суцільний, менше значення дає змогу бачити знімок під ним.">
            Прозорість
          </Tip>{" "}
          <input type="range" min="0.2" max="1" step="0.05" value={opacity} onChange={(e) => setOpacity(+e.target.value)} />
        </label>
      </aside>

      <main className="imgmain">
        <SarImage src={`${BASE}${idx.location}/${item.image}`} overSrc={`${BASE}${idx.location}/${item.overlay}`}
                  showOver={overlay} opacity={opacity} label={idx.name} onPainted={() => setShown(item.id)} />
        <p className="muted nodata">
          Штрихування: у цьому місці знімка немає (край сцени). Хрестик: сама точка «{idx.name}».
          {item.coverage !== undefined && item.coverage < 0.6 && (
            <> <b>Цей знімок накриває лише {Math.round(item.coverage * 100)}% вікна</b>, тому числа нижче стосуються лише цієї частини.</>
          )}
        </p>

        <div className="player">
          <button className="play" onClick={() => setPlaying((p) => !p)} aria-label={playing ? "Пауза" : "Відтворити"}>
            {playing ? "⏸" : "▶"}
          </button>
          <button className="ghost" onClick={() => { setPlaying(false); setSel((sel + n - 1) % n); }} aria-label="Попередній">◀</button>
          <input type="range" min="0" max={n - 1} value={sel} className="scrub"
                 onChange={(e) => { setPlaying(false); setSel(+e.target.value); }} aria-label="Дата знімка" />
          <button className="ghost" onClick={() => { setPlaying(false); setSel((sel + 1) % n); }} aria-label="Наступний">▶</button>
          <select className="inline" value={speed} onChange={(e) => setSpeed(+e.target.value)} aria-label="Швидкість">
            {SPEEDS.map((s, k) => <option key={s.label} value={k}>{s.label}</option>)}
          </select>
        </div>
        <div className="nowdate">
          <b>{item.start.slice(0, 16).replace("T", " ")} UTC</b> · {item.sat} · {item.pass === "AM" ? "ранковий прохід" : "вечірній прохід"} ·{" "}
          <span className={`lv ${lv.cls}`}>{lv.name}: {fmt(item.window.mean_excess)} дБ</span> · знімок {sel + 1} із {n}
          {wx && <> · <Term k="wind">вітер {fmt(wx.wind)} м/с, опади {fmt(wx.rain3h)} мм</Term></>}
        </div>

        <Timeline items={idx.items} events={events} sel={sel}
                  onSelect={(k) => { setPlaying(false); setSel(k); }} />
        <Glossary />

        <section className="card analytics">
          <div className="cardhead"><h2>Аналітика: {item.start.slice(0, 16).replace("T", " ")} ({item.sat})</h2></div>
          <ul>
            <li>
              <Term k="window">Вікно</Term>: <b>{idx.half_km * 2}×{idx.half_km * 2} км</b> навколо «{idx.name}».
            </li>
            <li>
              Середнє <Term k="excess">перевищення</Term> <Term k="floor">шумового дна</Term> у вікні:{" "}
              <b>{fmt(item.window.mean_excess)} {DB}</b>, максимум <b>{fmt(item.window.max_excess)} {DB}</b>
              {cleaned && (
                <> (<Term k="clean">очищене</Term>: сире було <b>{fmt(item.rawWindow.mean_excess)} {DB}</b>, мінус <Term k="static">статика</Term>{" "}
                <b>{fmt(item.window.static_mean)} {DB}</b>)</>
              )}.{" "}
              <Term k="frac">Частка вікна</Term> понад 3 {DB}: <b>{pct(item.window.frac3)}</b>, понад 6 {DB}:{" "}
              <b>{pct(item.window.frac6)}</b>.
            </li>
            <li>
              Уся <Term k="scene">сцена</Term>: середнє <b>{fmt(item.scene.mean_excess)} {DB}</b>, понад 3 {DB}:{" "}
              <b>{pct(item.scene.frac3)}</b>.
            </li>
            {wx && (
              <li>
                <Term k="wind">Погода</Term> у момент зйомки: вітер <b>{fmt(wx.wind)} м/с</b>, опади за 3 години <b>{fmt(wx.rain3h)} мм</b>.
              </li>
            )}
            {esa && (
              <li>
                Власний <Term k="esa">звіт Sentinel-1 про завади (ESA)</Term>: виявлено у <b>{esa.n_detected}</b> із {esa.n_noise}{" "}
                вимірювань шуму, макс. <Term k="kl">KL-дивергенція</Term> <b>{fmt(esa.max_kl, 0)}</b>, макс.{" "}
                <Term k="ratio">відношення потужностей у смузі до поза смугою</Term> <b>{fmt(esa.ratio_max)}</b>.
              </li>
            )}
          </ul>
          <p className="note">Геоприв'язка (RMS): {fmt(item.geo_rms_px, 2)} px. Різні супутники мають різний власний шум, порівнюй знімки одного.</p>
        </section>

        <section className="card verdictcard">
          <div className="cardhead"><h2>Висновок щодо цього знімка</h2></div>
          {mode === "clean" ? (
            <p>
              Для очищеного шару словесних висновків нема: рівні («спокійно», «помірно» тощо) відкалібровані під сирий надлишок. Дивись число
              і порівняння з іншими датами на графіку. Щоб побачити висновок, перемкни шар на «Сирий».
            </p>
          ) : (
            verdict(item, idx.items).map((t, k) => <p key={k}>{t}</p>)
          )}
          <p className="note">Рівні («спокійно», «помірно», «підвищено», «сильно») умовні й не калібровані, це орієнтир за знімками цієї роботи.</p>
        </section>

        <Compare idx={idx} sel={sel} overlay={overlay} opacity={opacity} onPick={(k) => { setPlaying(false); setSel(k); }} />
      </main>
    </div>
  );
}
