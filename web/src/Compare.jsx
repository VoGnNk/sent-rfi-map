import { useMemo, useState } from "react";
import SarImage from "./SarImage.jsx";
import { day, eventStats, eventVerdict, fmt, pct } from "./insights.js";

const BASE = `${import.meta.env.BASE_URL}data/images/`;

function Tile({ title, s, tone }) {
  return (
    <div className={`tile ${tone}`}>
      <div className="tiletitle">{title}</div>
      <div className="tilebig">{s.n ? `${fmt(s.mean)} дБ` : "н/д"}</div>
      <div className="muted">
        знімків: {s.n}
        {s.n > 0 && <> · розкид {fmt(s.min)}–{fmt(s.max)} дБ · понад 3 дБ у {pct(s.f3)} вікна</>}
        {s.sats.length > 0 && <> · {s.sats.join(", ")}</>}
      </div>
    </div>
  );
}

export default function Compare({ idx, sel, onPick }) {
  const items = idx.items;
  const [days, setDays] = useState(30);
  const st = useMemo(() => (idx.event ? eventStats(items, idx.event, days) : null), [idx, days, items]);

  // Порівняння двох довільних знімків: A = поточний, B = обираємо (типово найближчий рік тому або перший).
  const [bId, setBId] = useState(null);
  const a = items[sel];
  const b = useMemo(() => {
    const picked = items.find((i) => i.id === bId);
    if (picked) return picked;
    const yearAgo = `${Number(day(a).slice(0, 4)) - 1}${day(a).slice(4)}`;
    const near = [...items].sort((p, q) => Math.abs(Date.parse(day(p)) - Date.parse(yearAgo)) - Math.abs(Date.parse(day(q)) - Date.parse(yearAgo)))[0];
    return near && near.id !== a.id ? near : items[0];
  }, [items, bId, a]);
  const delta = a.window.mean_excess !== null && b.window.mean_excess !== null ? a.window.mean_excess - b.window.mean_excess : null;

  return (
    <section className="card compare">
      <div className="cardhead"><h2>Порівняння</h2></div>

      {st && (
        <>
          <p className="muted">
            Подія {st.ev}. Середнє перевищення шумового дна у вікні навколо точки за проміжок{" "}
            <select value={days} onChange={(e) => setDays(+e.target.value)} className="inline">
              {[14, 30, 60, 90].map((d) => <option key={d} value={d}>±{d} днів</option>)}
            </select>{" "}
            до та після події.
          </p>
          <div className="tiles">
            <Tile title="До події" s={st.before} tone="pre" />
            <Tile title="Після події" s={st.after} tone="post" />
            <Tile title="Рік раніше (той самий проміжок)" s={st.prev} tone="prev" />
          </div>
          <div className="verdict">
            <b>Висновок.</b> {eventVerdict(st).map((t, k) => <span key={k}> {t}</span>)}
          </div>
        </>
      )}

      <h3>Порівняти два знімки</h3>
      <div className="pair">
        {[{ it: a, tag: "A", note: "поточний (обирається повзунком вище)" }, { it: b, tag: "B", note: null }].map(({ it, tag, note }) => (
          <div key={tag} className="pairitem">
            <div className="pairhead">
              <b>{tag}</b>
              {note ? (
                <span className="muted">{day(it)} {it.sat} · {note}</span>
              ) : (
                <select value={it.id} onChange={(e) => setBId(e.target.value)} className="inline">
                  {items.map((i) => <option key={i.id} value={i.id}>{day(i)} {i.sat} ({fmt(i.window.mean_excess)} дБ)</option>)}
                </select>
              )}
            </div>
            <SarImage src={`${BASE}${idx.location}/${it.image}`} overSrc={`${BASE}${idx.location}/${it.overlay}`}
                      showOver opacity={0.9} label={`Знімок ${tag}`} />
            <div className="muted">
              Перевищення {fmt(it.window.mean_excess)} дБ · понад 3 дБ: {pct(it.window.frac3)} · {it.sat}, {it.pass === "AM" ? "ранок" : "вечір"}
            </div>
          </div>
        ))}
      </div>
      <p className="verdict">
        {delta === null ? "Немає даних для порівняння." : (
          <>
            <b>Різниця A мінус B:</b> {delta >= 0 ? "+" : "−"}{fmt(Math.abs(delta))} дБ.{" "}
            {a.sat !== b.sat ? "Знімки з різних супутників, їхній власний шум трохи різниться. " : "Той самий супутник, порівняння коректніше. "}
            <button className="ghost" onClick={() => onPick(items.indexOf(b))}>показати B у великому вікні</button>
          </>
        )}
      </p>
    </section>
  );
}
