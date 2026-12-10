import { useEffect, useState } from "react";
import Compare from "./Compare.jsx";
import SarImage, { preload } from "./SarImage.jsx";
import Timeline from "./Timeline.jsx";
import { day, fmt, level, pct, verdict } from "./insights.js";

const BASE = `${import.meta.env.BASE_URL}data/images/`;
const SPEEDS = [{ label: "повільно", ms: 1500 }, { label: "звичайно", ms: 800 }, { label: "швидко", ms: 350 }];

function Glossary() {
  const rows = [
    ["дБ (децибел)", "логарифмічна одиниця відношення яскравості. +3 дБ це удвічі більше потужності, +10 дБ у десять разів."],
    ["Шумове дно", "найтемніший рівень сигналу на знімку (10-й перцентиль) в кожній смузі уздовж орбіти. Над морем чи в тіні це рівень шуму приймача."],
    ["Перевищення, дБ", "на скільки шумове дно у смузі вище за спокійний рівень поруч уздовж орбіти. Завада додає потужності, тож дно піднімається, і на знімку з'являються широкі яскраві смуги (червоний шар)."],
    ["Вікно / сцена", "вікно це квадрат 40×40 км навколо точки; сцена це весь знімок супутника, приблизно 250×170 км."],
    ["Частка вікна >3 дБ / >6 дБ", "яка частина вікна має перевищення понад 3 чи 6 дБ, тобто помітну чи сильну завад."],
    ["KL-дивергенція (звіт ESA)", "міра відмінності розподілу шуму в даних від очікуваного. Чим більше число, тим сильніше відхилення. Пороги ESA в документації не знайдені, тож використовуємо лише для порівняння знімків."],
    ["Відношення потужностей у смузі / поза смугою (ESA)", "порівняння потужності всередині робочої смуги радара і поза нею. Завада ззовні піднімає це відношення. Одиниць і порогів у документації теж немає."],
    ["VV", "поляризація знімка (передавання й приймання по вертикалі), яку ми використовуємо."],
    ["S1A / S1C / S1D", "супутники Sentinel-1. Кожен має трохи свій власний шум, тому справедливо порівнювати знімки одного й того ж супутника."],
    ["FIRMS", "NASA: теплові аномалії з супутника (VIIRS), тобто пожежі, вибухи, факели. Потужність у МВт."],
    ["ACLED", "база даних бойових подій із датою, координатами і джерелом. Безкоштовний доступ має затримку 12 місяців."],
  ];
  return (
    <details className="card gloss" open>
      <summary>Що означають терміни</summary>
      <dl>
        {rows.map(([t, d]) => (<div key={t}><dt>{t}</dt><dd>{d}</dd></div>))}
      </dl>
    </details>
  );
}

function Meaning({ children }) {
  return <div className="meaning">Що це означає: {children}</div>;
}

export default function ImageView({ locations }) {
  const [indexes, setIndexes] = useState({});
  const [loc, setLoc] = useState(null);
  const [sel, setSel] = useState(null);
  const [overlay, setOverlay] = useState(true);
  const [opacity, setOpacity] = useState(0.9);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [events, setEvents] = useState(null);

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
    fetch(`${import.meta.env.BASE_URL}data/events/${loc}.json`)
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => alive && setEvents(j && Array.isArray(j.firms_daily) ? j : null))
      .catch(() => {});
    return () => { alive = false; };
  }, [loc]);

  const idx = loc ? indexes[loc] : null;
  const n = idx ? idx.items.length : 0;

  // Відтворення: повзунок сам крокує по знімках у часі.
  useEffect(() => {
    if (!playing || !n) return;
    const t = setInterval(() => setSel((s) => (s === null ? 0 : (s + 1) % n)), SPEEDS[speed].ms);
    return () => clearInterval(t);
  }, [playing, speed, n]);

  // Підвантажуємо наступні кадри наперед, щоб відтворення не смикалось.
  useEffect(() => {
    if (!idx || sel === null) return;
    for (let k = 1; k <= 3; k++) {
      const it = idx.items[(sel + k) % n];
      preload(`${BASE}${idx.location}/${it.image}`);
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
  const maxVal = Math.max(1, ...idx.items.map((i) => i.window.mean_excess ?? 0));
  const lv = level(item.window.mean_excess);
  const esa = item.esa && item.esa.n_noise > 0 ? item.esa : null;

  return (
    <div className="imgview">
      <aside className="side">
        <h1 className="glitch" data-text="Знімки Sentinel-1">Знімки Sentinel-1</h1>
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
        <div className="dates" style={{ maxHeight: 260, overflowY: "auto" }}>
          {idx.items.map((it, i) => {
            const d = day(it);
            const phase = idx.event && d.slice(0, 4) === idx.event.slice(0, 4)
              ? (d < idx.event ? "pre" : d > idx.event ? "post" : "evt") : "other";
            return (
              <button key={it.id} className={`${i === sel ? "on" : ""} ${phase}`}
                      onClick={() => { setPlaying(false); setSel(i); }}
                      title={`${it.sat}: середнє перевищення ${fmt(it.window.mean_excess)} дБ`}>
                {d.slice(5)}<span className="yr">{d.slice(0, 4)} {it.sat}</span>
                <span className="bar" style={{ height: `${((it.window.mean_excess ?? 0) / maxVal) * 100}%` }} />
              </button>
            );
          })}
        </div>
        <p className="muted">Висота стовпчика: середнє перевищення шумового дна у вікні. Синій: до події, оранжевий: після, сірий: інший рік.</p>

        <h2>Шар</h2>
        <label><input type="checkbox" checked={overlay} onChange={(e) => setOverlay(e.target.checked)} /> Показати перевищення шуму</label>
        <label>Прозорість <input type="range" min="0.2" max="1" step="0.05" value={opacity} onChange={(e) => setOpacity(+e.target.value)} /></label>
      </aside>

      <main className="imgmain">
        <SarImage src={`${BASE}${idx.location}/${item.image}`} overSrc={`${BASE}${idx.location}/${item.overlay}`}
                  showOver={overlay} opacity={opacity} label={idx.name} />
        <p className="muted nodata">Штрихування: у цьому місці знімка немає (край сцени). Хрестик: сама точка «{idx.name}».</p>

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
        </div>

        <Timeline items={idx.items} event={idx.event} events={events} sel={sel}
                  onSelect={(k) => { setPlaying(false); setSel(k); }} />
        <Glossary />

        <section className="card analytics">
          <div className="cardhead"><h2>Аналітика: {item.start.slice(0, 16).replace("T", " ")} ({item.sat})</h2></div>
          <ul>
            <li>
              Вікно: <b>{idx.half_km * 2}×{idx.half_km * 2} км</b> навколо «{idx.name}».
              <Meaning>площа, для якої нижче рахуємо числа. Решта знімка (сцена) використовується для порівняння.</Meaning>
            </li>
            <li>
              Середнє перевищення шумового дна у вікні: <b>{fmt(item.window.mean_excess)} дБ</b>, максимум{" "}
              <b>{fmt(item.window.max_excess)} дБ</b>. Частка вікна понад 3 дБ: <b>{pct(item.window.frac3)}</b>, понад 6 дБ:{" "}
              <b>{pct(item.window.frac6)}</b>.
              <Meaning>
                наскільки сильніше за спокійний рівень «шумить» радар біля точки. До 1,5 дБ це звичайний фон (береги, хвилі, кораблі),
                3 дБ і більше це помітні яскраві смуги на знімку. Частка показує, яка частина вікна під смугами.
              </Meaning>
            </li>
            <li>
              Уся сцена: середнє <b>{fmt(item.scene.mean_excess)} дБ</b>, понад 3 дБ: <b>{pct(item.scene.frac3)}</b>.
              <Meaning>
                те саме по всьому знімку (≈250 км). Якщо біля точки значно більше, ніж по сцені, джерело, імовірно, поруч. Якщо
                приблизно однаково, це скоріше загальний ефект знімка.
              </Meaning>
            </li>
            {esa && (
              <li>
                Власний звіт Sentinel-1 про завади (ESA): виявлено у <b>{esa.n_detected}</b> із {esa.n_noise} вимірювань шуму,
                макс. KL-дивергенція <b>{fmt(esa.max_kl, 0)}</b>, макс. відношення потужностей у смузі до поза смугою{" "}
                <b>{fmt(esa.ratio_max)}</b>.
                <Meaning>
                  це незалежна оцінка самого супутника, яку він записує під час зйомки. Більше виявлень і більше відношення означає
                  сильніші завади в сцені. Пороги ESA нам невідомі, тому цифри корисні лише для порівняння зі знімками цієї ж
                  точки та з нашим методом (збіг двох незалежних способів підсилює висновок).
                </Meaning>
              </li>
            )}
          </ul>
          <p className="muted">Геоприв'язка (RMS): {fmt(item.geo_rms_px, 2)} px. Різні супутники мають різний власний шум, порівнюй знімки одного.</p>
        </section>

        <section className="card verdictcard">
          <div className="cardhead"><h2>Висновок щодо цього знімка</h2></div>
          {verdict(item, idx.items).map((t, k) => <p key={k}>{t}</p>)}
          <p className="muted">Рівні («спокійно», «помірно», «підвищено», «сильно») умовні й не калібровані, це орієнтир за знімками цієї роботи.</p>
        </section>

        <Compare idx={idx} sel={sel} onPick={(k) => { setPlaying(false); setSel(k); window.scrollTo?.(0, 0); }} />
      </main>
    </div>
  );
}
