import { placeName, strikeKind, tr } from "./i18n.js";
import { useEffect, useMemo, useState } from "react";
import { DATA } from "./dataUrl.js";
import Compare from "./Compare.jsx";
import FullAnalysis from "./FullAnalysis.jsx";
import SarImage, { preload } from "./SarImage.jsx";
import Timeline from "./Timeline.jsx";
import { Term } from "./terms.jsx";
import { KINDS, KIND_KEYS, SAT_COLOR, day, fmt, hhmm, level, nice, pct, rank, shots, strikeNear, times } from "./insights.js";

const FRAME_MS = 1600;
const RAW = ["kerch_bridge", "sevastopol", "belbek", "saky", "dzhankoi", "feodosia", "novorossiysk", "primorsko_akhtarsk", "melitopol", "berdiansk", "mariupol", "donetsk", "luhansk"];
const getJson = (path) => fetch(`${DATA}${path}`).then((r) => (r.ok ? r.json() : null)).catch(() => null);

export default function ImageView({ points }) {
  const [loc, setLoc] = useState(points[0].id);
  const [idx, setIdx] = useState(null);
  const [extra, setExtra] = useState({}); // events, weather, strikes, raw
  const [sel, setSel] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [shown, setShown] = useState(null);
  const [full, setFull] = useState(false);
  const [err, setErr] = useState(false);

  useEffect(() => {
    let alive = true;
    setErr(false); setPlaying(false);
    getJson(`images/${loc}/index.json`).then((j) => {
      if (!alive) return;
      if (!j?.items?.length) { setErr(true); return; }
      setExtra({}); setIdx(j); setSel(j.items.length - 1);
      Promise.all([getJson(`events/${loc}.json`), getJson(`weather/${loc}.json`),
        // перевірені удари є лише для моста, сирий запис для місць із RAW
        loc === "kerch_bridge" ? getJson(`strikes/${loc}.json`) : null, RAW.includes(loc) ? getJson(`raw/${loc}/summary.json`) : null])
        .then(([events, weather, strikes, raw]) => alive && setExtra({ events, weather: weather?.by_scene, strikes: strikes?.items, raw }));
    });
    return () => { alive = false; };
  }, [loc]);

  const items = idx?.items ?? [], n = items.length, item = items[sel];
  const src = (it) => `${DATA}images/${idx.location}/${it.image}`;
  const go = (k) => { setPlaying(false); setSel((k + n) % n); };

  useEffect(() => {
    if (!playing || !item || shown !== item.id) return;
    const t = setTimeout(() => setSel((s) => (s + 1) % n), FRAME_MS);
    return () => clearTimeout(t);
  }, [playing, n, shown, item]);
  useEffect(() => { if (item) for (let k = 1; k <= 3; k++) preload(src(items[(sel + k) % n])); }, [idx, sel]); // eslint-disable-line

  const strike = useMemo(() => (item ? strikeNear(item, extra.strikes) : null), [item, extra]);
  if (err) return <p className="wait">{tr("Знімки цього місця не завантажились. Оновіть сторінку за хвилину.", "The images of this place did not load. Reload the page in a minute.")}</p>;
  if (!item) return <p className="wait">{tr("Завантажую знімки…", "Loading images…")}</p>;

  const v = item.window.mean_excess, lv = level(v);
  const r = rank(items.map((i) => i.window.mean_excess).filter((x) => x !== null), v);
  const wx = extra.weather?.[item.id], rw = extra.raw?.scenes.find((s) => s.id === item.id);
  const top = rw && KIND_KEYS.filter((k) => rw.share[k] >= 0.005).sort((a, b) => rw.share[b] - rw.share[a]);

  return (
    <div className="page">
      <header className="place">
        <label data-tour="place">
          <span className="sr">{tr("Місце", "Place")}</span>
          <select value={loc} onChange={(e) => setLoc(e.target.value)}>{points.map((p) => <option key={p.id} value={p.id}>{placeName(p.id, p.name)}</option>)}</select>
        </label>
        <p>{shots(n)} {tr(<>із супутників <Term k="sat">Sentinel-1</Term></>, <>from <Term k="sat">Sentinel-1</Term> satellites</>)}, {nice(day(items[0]))} – {nice(day(items[n - 1]))}</p>
      </header>

      <div className="hero">
        <div className="shot" data-tour="image">
          <SarImage key={loc} src={src(item)} label={`${placeName(idx.location, idx.name)}, ${nice(day(item))}`} km={idx.half_km * 2} onPainted={() => setShown(item.id)} />
          <div className="player">
            <button className="play" onClick={() => setPlaying((p) => !p)}>{playing ? tr("Стоп", "Stop") : tr("Показ", "Play")}</button>
            <button className="step" onClick={() => go(sel - 1)} aria-label={tr("Попередній знімок", "Previous image")}>←</button>
            <input type="range" min="0" max={n - 1} value={sel} onChange={(e) => go(+e.target.value)} aria-label={tr("Дата знімка", "Image date")} aria-valuetext={nice(day(item))} />
            <button className="step" onClick={() => go(sel + 1)} aria-label={tr("Наступний знімок", "Next image")}>→</button>
          </div>
        </div>

        <aside className="read">
          <div className="when">
            <select value={sel} onChange={(e) => go(+e.target.value)} aria-label={tr("Дата знімка", "Image date")}>
              {items.map((i, k) => <option key={i.id} value={k}>{nice(day(i))}{i.sat ? `, ${i.sat}` : ""}</option>)}
            </select>
            <p><i className="dotk" style={{ background: SAT_COLOR[item.sat] }} />{item.sat}, {hhmm(item)} UTC</p>
          </div>

          <div className="level" data-tour="level">
            <p className={`word ${lv.cls}`}>{lv.name}</p>
            <p className="num">{fmt(v)}<small> {tr("дБ", "dB")}</small></p>
            <div className="meter" aria-hidden="true"><i className="l0" /><i className="l1" /><i className="l2" /><i className="l3" />{v !== null && <b style={{ left: `${Math.min(98.5, (v / 6) * 100)}%` }} />}</div>
            <p>
              {v < 0.3 ? tr(<>Ділянка чиста: <Term k="excess">перевищення</Term> майже немає.</>, <>The area is clean: almost no <Term k="excess">excess</Term>.</>) : tr(<>Темні місця світліші за спокійний рівень у <b>{times(v)}</b>. Це <Term k="excess">перевищення</Term>, ознака <Term k="rfi">радіозавади</Term>.</>, <>Dark spots are <b>{times(v)}</b> as bright as the calm level. This is the <Term k="excess">excess</Term>, a sign of <Term k="rfi">radio interference</Term>.</>)}
              {" "}{tr(`Сильніше, ніж на ${pct(r, 0)} знімків цього місця.`, `Stronger than in ${pct(r, 0)} of the images of this place.`)}
            </p>
            {(item.coverage ?? 1) < 0.6 && <p className="warnline">{tr(`Знімок накриває лише ${pct(item.coverage, 0)} ділянки.`, `The image covers only ${pct(item.coverage, 0)} of the area.`)}</p>}
          </div>

          {strike && (
            <div className={`event${strike.hit ? " hit" : ""}`}>
              <b>{strike.hit ? tr("Удар по мосту", "Strike on the bridge") : tr("Атака поруч", "Attack nearby")}, {tr("ніч на", "night into")} {nice(strike.night, false)}</b>
              <p>{tr("Знімок зроблено", "The image was taken")} {strike.h < 0 ? tr("перед цією ніччю", "before that night") : strike.h < 12 ? tr("того ж ранку", "the same morning") : tr("наступної доби", "within the next day")}. {strikeKind(strike.kind)}.</p>
              <p>{strike.source && <a href={strike.source} target="_blank" rel="noreferrer">{tr("Джерело", "Source")}</a>}{strike.tg_link && <a href={strike.tg_link} target="_blank" rel="noreferrer">{tr("Допис у Telegram", "Telegram post")}</a>}</p>
            </div>
          )}

          {rw && (
            <div className="heard">
              <h2>{tr("Що почула антена", "What the antenna heard")}</h2>
              {top.length ? (
                <ul>{top.map((k) => <li key={k}><i style={{ background: KINDS[k].color }} /><Term k={k}>{KINDS[k].name}</Term><b>{pct(rw.share[k])}</b></li>)}</ul>
              ) : <p>{tr("Чужих сигналів майже не чути.", "Almost no foreign signals.")}</p>}
              {top.length > 0 && <p className="sub">{tr("Частка часу прольоту, коли чути такий сигнал.", "Share of the pass when this signal is heard.")}</p>}
            </div>
          )}
          {wx && <p className="wx"><Term k="wind">{tr("Погода", "Weather")}</Term>: {tr(`вітер ${fmt(wx.wind)} м/с, дощ ${fmt(wx.rain3h)} мм за 3 години.`, `wind ${fmt(wx.wind)} m/s, rain ${fmt(wx.rain3h)} mm in 3 hours.`)}</p>}
          <button className="big" data-tour="full" onClick={() => { setPlaying(false); setFull(true); }}>{tr("Повна аналітика знімка", "Full image analysis")}</button>
        </aside>
      </div>

      <p className="caveat">{tr(<>Завада не доводить <Term k="reb">РЕБ</Term>: супутник не бачить, чий це передавач і де саме він стоїть.</>, <>Interference does not prove <Term k="reb">electronic warfare</Term>: the satellite cannot see whose transmitter it is or exactly where it stands.</>)}</p>
      <Timeline items={items} events={extra.events} strikes={extra.strikes} sel={sel} onSelect={go} />
      <Compare idx={idx} sel={sel} strikes={extra.strikes} />
      {full && <FullAnalysis idx={idx} item={item} items={items} extra={extra} wx={wx} strike={strike} onClose={() => setFull(false)} onStep={(d) => go(sel + d)} />}
    </div>
  );
}
