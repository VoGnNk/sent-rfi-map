import { Tip } from "./terms.jsx";
import A from "./analysisData.json";

const COL = { S1A: "#2b6cb0", S1C: "#d97706", S1D: "#7c3aed" };
const t0 = Date.parse("2025-01-01"), t1 = Date.parse("2027-01-01");
const xOf = (d, W, l, r) => l + ((Date.parse(d) - t0) / (t1 - t0)) * (W - l - r);

function QuarterBars() {
  const W = 640, H = 220, l = 44, r = 10, t = 14, b = 34, max = 0.3;
  const bw = (W - l - r) / A.quarters.length;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="chart" role="img" aria-label="Частка часу з широкою завадою по кварталах">
      {[0, 0.1, 0.2, 0.3].map((v) => {
        const y = t + (1 - v / max) * (H - t - b);
        return <g key={v}><line x1={l} x2={W - r} y1={y} y2={y} stroke="#e3e3e3" /><text x={l - 6} y={y + 4} textAnchor="end" fontSize="11" fill="#555">{Math.round(v * 100)}%</text></g>;
      })}
      {A.quarters.map((q, i) => {
        const h = (q.wide / max) * (H - t - b), x = l + i * bw + 7;
        return (
          <g key={q.q}>
            <rect x={x} y={H - b - h} width={bw - 14} height={h} fill={q.q.startsWith("2026") ? "#c0392b" : "#8a8a8a"} rx="2"><title>{`${q.q}: ${Math.round(q.wide * 100)}% часу, сцен ${q.n}`}</title></rect>
            <text x={x + (bw - 14) / 2} y={H - b - h - 4} textAnchor="middle" fontSize="11" fill="#222">{Math.round(q.wide * 100)}%</text>
            <text x={x + (bw - 14) / 2} y={H - b + 15} textAnchor="middle" fontSize="11" fill="#555">{q.q.slice(2).replace("-", " ")}</text>
            <text x={x + (bw - 14) / 2} y={H - b + 28} textAnchor="middle" fontSize="10" fill="#888">n={q.n}</text>
          </g>
        );
      })}
    </svg>
  );
}

function LineScatter() {
  const W = 640, H = 300, l = 52, r = 10, t = 10, b = 30, lo = 5.385, hi = 5.425;
  const yOf = (g) => t + (1 - (g - lo) / (hi - lo)) * (H - t - b);
  const months = [];
  for (let y = 2025; y <= 2026; y++) for (const m of [1, 4, 7, 10]) months.push(`${y}-${String(m).padStart(2, "0")}-01`);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="chart" role="img" aria-label="Частоти вузьких ліній у часі">
      {[5.39, 5.395, 5.4, 5.405, 5.41, 5.415, 5.42].map((g) => (
        <g key={g}>
          <line x1={l} x2={W - r} y1={yOf(g)} y2={yOf(g)} stroke={g === 5.405 ? "#999" : "#e8e8e8"} strokeDasharray={g === 5.405 ? "4 3" : ""} />
          <text x={l - 6} y={yOf(g) + 4} textAnchor="end" fontSize="11" fill="#555">{g.toFixed(3)}</text>
        </g>
      ))}
      {months.map((d) => <text key={d} x={xOf(d, W, l, r)} y={H - 10} fontSize="11" fill="#555" textAnchor="middle">{d.slice(2, 7).replace("-", "/")}</text>)}
      {A.lines.map((p, i) => (
        <circle key={i} cx={xOf(p.d, W, l, r)} cy={yOf(Math.min(hi, Math.max(lo, p.ghz)))} r={3.2} fill={COL[p.sat]} fillOpacity="0.65">
          <title>{`${p.d} ${p.sat} ${p.iw}: ${p.ghz.toFixed(4)} ГГц (${p.mhz > 0 ? "+" : ""}${p.mhz} МГц від центру), триває ${p.dur} с`}</title>
        </circle>
      ))}
      <text x={W - r - 4} y={yOf(5.405) - 4} fontSize="10" fill="#777" textAnchor="end">центр 5,405 ГГц</text>
    </svg>
  );
}

export default function Analysis() {
  const top = [...A.scenes].sort((a, b) => b.wide - a.wide).slice(0, 8);
  return (
    <main className="doc">
      <h1>Аналіз завад: Керченський міст</h1>
      <p className="lead">
        Окрім самих знімків, ми взяли сирі дані супутника (<Tip text="Level-0: необроблені відліки приймача до побудови зображення. Вони містять усі імпульси й паузи без жодної фільтрації.">RAW</Tip>) для {A.n_scenes} зйомок за 2025–2026 роки. У них видно заваду по секундах і по частотах, тож можна відрізнити широкий шум від вузьких ліній.
        Це дослідження, а не доказ: з таких даних не можна визначити тип радара чи власника джерела.
      </p>

      <section className="card">
        <h2>Широка завада росте</h2>
        <p className="note">Яку частку часу зйомки шум приймача піднятий понад 6 дБ над спокійним рівнем. Середнє за квартал по всіх знімках над мостом.</p>
        <QuarterBars />
        <p>
          У 2025 році це було приблизно 8–15% часу, у другому й четвертому кварталах 2026 року приблизно 23%. Найсильніші зйомки: {top.slice(0, 4).map((s) => `${s.d} (${Math.round(s.wide * 100)}%)`).join(", ")}.
          Така завада безперервна, схожа на шум, без коротких імпульсів. Вона нагадує потужний передавач в тому ж діапазоні, але може бути й іншим явищем.
        </p>
      </section>

      <section className="card">
        <h2>Вузькі лінії за частотою</h2>
        <p className="note">Кожна точка це одна лінія в спектрі, яка тривала коротко (медіана {A.dur_median} с, максимум {A.dur_max} с). Колір це супутник. Усього ліній: {A.n_lines}.</p>
        <LineScatter />
        <p className="legend">{Object.entries(COL).map(([k, c]) => <span key={k}><i style={{ background: c }} /> {k}</span>)}</p>
        <p>
          Лінії поділяються на дві групи: зсув вище центру (приблизно +9…+15 МГц, тобто 5,414–5,420 ГГц) і нижче (−4…−15 МГц).
          Частота вузьких ліній сильно залежить від того, відносно якого центру ми їх міряємо: ми припустили, що центр смуги 5,405 ГГц і що спектр не дзеркальний. Це не перевірено, тож абсолютні частоти слід вважати орієнтовними, а от зміну з часом можна довіряти.
        </p>
      </section>

      <section className="card">
        <h2>Як групи ліній змінюються</h2>
        <p className="note">Частка зйомок, де знайшли хоча б одну лінію в групі.</p>
        <table className="tbl">
          <thead><tr><th>Рік</th><th>Супутник</th><th>Зйомок</th><th>Вище центру (+9…+15 МГц)</th><th>Нижче центру (−3…−20 МГц)</th></tr></thead>
          <tbody>
            {A.share.map((s) => (
              <tr key={s.y + s.sat}><td>{s.y}</td><td>{s.sat}</td><td>{s.n}</td><td>{Math.round(s.pos * 100)}%</td><td>{Math.round(s.neg * 100)}%</td></tr>
            ))}
          </tbody>
        </table>
        <p>
          Лінії вище центру з'являються дедалі частіше (з 7–16% у 2025 до 47–80% у 2026), а нижче центру зникають (з 36–53% до 7–20%).
          Це видно на всіх трьох супутниках, тож це схоже на зовнішнє джерело, що змінюється в часі, а не на дефект одного апарата. Супутник S1D працює лише у 2026 році, тому порівняння з ним неповне.
        </p>
      </section>

      <section className="card">
        <h2>Що це дає і чого не дає</h2>
        <ul>
          <li>Завади на знімках не зводяться до шуму супутника: вони різні за силою від зйомки до зйомки й зростають у часі.</li>
          <li>Вони збігаються у різних супутників, що знімають над мостом, тобто джерело зовнішнє.</li>
          <li>Тип радара й власника ми не визначаємо. У відкритому доступі нема бази сигналів наземних радарів, з якою можна порівняти. Діапазон 5350–5460 МГц використовують і радіолокаційні станції, і авіаційна радіонавігація, і інші супутники дистанційного зондування.</li>
          <li>Перевірка на «інший супутниковий SAR поряд» за поточними орбітами збігу не показала, але тест слабкий (старі орбіти не відновлюються точно).</li>
        </ul>
      </section>

      <section className="card">
        <h2>Сильніші зйомки</h2>
        <table className="tbl">
          <thead><tr><th>Дата</th><th>Супутник</th><th>Прохід</th><th>Широка завада</th><th>Піковий підйом</th></tr></thead>
          <tbody>
            {top.map((s) => (
              <tr key={s.d + s.sat}><td>{s.d}</td><td>{s.sat}</td><td>{s.pass_ === "AM" ? "ранок" : "вечір"}</td><td>{Math.round(s.wide * 100)}% часу</td><td>+{s.emax} дБ</td></tr>
            ))}
          </tbody>
        </table>
      </section>
    </main>
  );
}
