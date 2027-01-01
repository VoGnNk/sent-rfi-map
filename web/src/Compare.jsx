import { tr } from "./i18n.js";
import { useEffect, useMemo, useState } from "react";
import { DATA } from "./dataUrl.js";
import SarImage, { HOME } from "./SarImage.jsx";
import { day, daysN, eventStats, eventVerdict, fmt, nice, shots } from "./insights.js";

export default function Compare({ idx, sel, strikes }) {
  const items = idx.items, a = items[sel];
  const [bId, setB] = useState(null);
  const [views, setViews] = useState([HOME, HOME]);
  const [together, setTogether] = useState(true);
  const setView = (k) => (v) => setViews((p) => (together ? [v, v] : p.map((o, i) => (i === k ? v : o))));
  const [days, setDays] = useState(30);
  const [pick, setPick] = useState(null);
  useEffect(() => { setB(null); setPick(null); setViews([HOME, HOME]); }, [idx]);
  // Типово: найспокійніший знімок того самого супутника, щоб було видно, як виглядає «чисто».
  const calm = useMemo(() => {
    const ok = items.filter((i) => i.id !== a.id && i.window.mean_excess !== null && (i.coverage ?? 1) > 0.9);
    const same = ok.filter((i) => i.sat === a.sat && i.pass === a.pass);
    return (same.length ? same : ok).reduce((m, i) => (!m || i.window.mean_excess < m.window.mean_excess ? i : m), null) ?? items[0];
  }, [items, a]);
  const b = items.find((i) => i.id === bId) ?? calm;
  const d = a.window.mean_excess === null || b.window.mean_excess === null ? null : a.window.mean_excess - b.window.mean_excess;
  // Типово: ніч першого підтвердженого удару останньої серії, бо для найновішого знімка «після» ще немає.
  const def = strikes?.some((s) => s.night === "2026-11-17") ? "2026-11-17" : day(items[Math.floor(items.length / 2)]);
  const pivot = pick ?? def, st = useMemo(() => eventStats(items, pivot, days), [items, pivot, days]);
  const bars = [[tr("До дати", "Before the date"), st.before], [tr("Після дати", "After the date"), st.after], [tr("Рік тому", "A year earlier"), st.prev]];
  const top = Math.max(...bars.map(([, s]) => s.max ?? 0), 1);
  return (
    <>
      <section className="block" data-tour="compare">
        <h2>{tr("Порівняти з іншим днем", "Compare with another day")}</h2>
        <p className="sub">{tr("Праворуч спершу стоїть найспокійніший знімок того самого супутника.", "On the right you first see the calmest image from the same satellite.")}</p>
        <div className="seg" role="group" aria-label={tr("Як збільшувати знімки", "How to zoom the images")}>
          <span>{tr("Збільшувати", "Zoom")}</span>
          <button aria-pressed={together} onClick={() => { setTogether(true); setViews((p) => [p[0], p[0]]); }}>{tr("обидва разом", "both together")}</button>
          <button aria-pressed={!together} onClick={() => setTogether(false)}>{tr("кожен окремо", "each separately")}</button>
        </div>
        <div className="pair">
          {[a, b].map((it, k) => (
            <figure key={k}>
              <figcaption>
                {k === 0 ? <b>{nice(day(it))}, {it.sat}</b> : (
                  <select value={it.id} onChange={(e) => setB(e.target.value)} aria-label={tr("Другий знімок", "Second image")}>
                    {items.map((i) => <option key={i.id} value={i.id}>{nice(day(i))}, {i.sat} ({fmt(i.window.mean_excess)} {tr("дБ", "dB")})</option>)}
                  </select>
                )}
                <span>{fmt(it.window.mean_excess)} {tr("дБ", "dB")}</span>
              </figcaption>
              <SarImage src={`${DATA}images/${idx.location}/${it.image}`} small={it.small && `${DATA}images/${idx.location}/${it.small}`} label={`${tr("Знімок", "Image")} ${day(it)}`} view={views[k]} setView={setView(k)} />
            </figure>
          ))}
        </div>
        {d !== null && <p className="say">{Math.abs(d) < 0.5 ? tr("Рівень майже однаковий.", "The level is almost the same.") : tr(`Лівий знімок ${d > 0 ? "засвічено сильніше" : "спокійніший"} на ${fmt(Math.abs(d))} дБ.`, `The left image is ${fmt(Math.abs(d))} dB ${d > 0 ? "stronger" : "calmer"}.`)}{a.sat !== b.sat && tr(" Супутники різні, тому частина різниці може бути від них.", " The satellites differ, so part of the difference may come from them.")}</p>}
      </section>
      <section className="block">
        <h2>{tr("До і після дати", "Before and after a date")}</h2>
        <div className="controls">
          <label>{tr("Дата", "Date")} <input type="date" value={pivot} min={day(items[0])} max={day(items[items.length - 1])} onChange={(e) => e.target.value && setPick(e.target.value)} /></label>
          <label>{tr("Проміжок", "Period")} <select value={days} onChange={(e) => setDays(+e.target.value)}>{[14, 30, 60, 90].map((n) => <option key={n} value={n}>{daysN(n)}</option>)}</select></label>
          {strikes?.length > 0 && <label>{tr("Ніч удару", "Strike night")} <select value={strikes.some((s) => s.night === pivot) ? pivot : ""} onChange={(e) => e.target.value && setPick(e.target.value)}>
            <option value="">{tr("не вибрано", "not selected")}</option>{strikes.map((s) => <option key={s.night} value={s.night}>{nice(s.night)}, {s.hit ? tr("удар по мосту", "strike on the bridge") : tr("атака поруч", "attack nearby")}</option>)}</select></label>}
          <button className="link" onClick={() => setPick(day(a))}>{tr("Дата відкритого знімка", "Date of the open image")}</button>
        </div>
        <div className="ranges">
          {bars.map(([t, s]) => (
            <div key={t}>
              <span>{t}<small>{shots(s.n)}</small></span>
              <div className="rtrack">{s.n > 0 && <><i style={{ left: `${(s.min / top) * 100}%`, width: `${((s.max - s.min) / top) * 100}%` }} /><b style={{ left: `${(s.mean / top) * 100}%` }} /></>}</div>
              <strong>{s.n ? `${fmt(s.mean)} ${tr("дБ", "dB")}` : tr("немає", "none")}</strong>
            </div>
          ))}
        </div>
        <p className="sub">{tr("Сіра смуга: від найменшого до найбільшого значення. Чорна риска: середнє.", "Grey bar: from the lowest to the highest value. Black mark: the average.")}</p>
        <p className="say">{eventVerdict(st)}</p>
      </section>
    </>
  );
}
