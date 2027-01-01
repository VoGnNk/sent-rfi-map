// «Історія»: вхід на сайт для тих, хто бачить його вперше. Дані й картинки лежать поруч із сайтом, зовнішніх запитів немає.
import { EN, placeName, tr } from "./i18n.js";
import { useEffect, useRef, useState } from "react";
import S from "./story.json";
import StoryMap from "./StoryMap.jsx";
import { fmt, nice, passes, pct, shots } from "./insights.js";

const MON = EN ? ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"] : ["січ", "лют", "бер", "кві", "тра", "чер", "лип", "сер", "вер", "жов", "лис", "гру"];
const DB = tr("дБ", "dB"), DAY = 864e5;
const num = (n) => String(n).replace(/\B(?=(\d{3})+$)/g, EN ? "," : " ");
const short = (p) => placeName(p.id, p.name).replace(/ \(.*/, "");

const Pro = ({ children }) => <details className="pro" data-tour="pro"><summary>{tr("Для фахівців", "For specialists")}</summary><div>{children}</div></details>;

function Hero({ open }) {
  const [x, setX] = useState(52);
  return (
    <section className="st-hero" style={{ "--x": `${x}%` }}>
      <div className="im" style={{ backgroundImage: "url(/story/calm.webp)" }} /><div className="im loud" style={{ backgroundImage: "url(/story/loud.webp)" }} />
      <div className="w">
        <h1>{tr("Ці смуги на знімку це радіозавади", "The stripes in this image are radio interference")}</h1>
        <p>{tr(`Супутник Sentinel-1 знімає Землю радіохвилями. Коли внизу працює потужний передавач на тій самій частоті, він засвічує кадр. Ми перевірили ${num(S.images)} знімків 21 місця за два роки.`, `The Sentinel-1 satellite photographs the Earth with radio waves. When a powerful transmitter below works on the same frequency, it lights up the frame. We checked ${num(S.images)} images of 21 places over two years.`)}</p>
        <label data-tour="slider"><span>{nice("2025-09-26")}</span><input type="range" min="0" max="100" value={x} onChange={(e) => setX(+e.target.value)} aria-label={tr("Порівняти спокійний і засвічений знімок Керченської протоки", "Compare a calm and a lit-up image of the Kerch Strait")} /><span>{nice("2026-12-21")}</span></label>
        <button onClick={() => open("kerch_bridge")}>{tr("Відкрити всі знімки", "Open all images")}</button>
      </div>
    </section>
  );
}

const How = () => (
  <section className="w st-how">
    <h2>{tr("Супутник світить униз і слухає відлуння", "The satellite shines down and listens for the echo")}</h2>
    <svg viewBox="0 0 1100 400" role="img" aria-label={tr("Схема: супутник надсилає радіохвилю, отримує відлуння і разом із ним чужий сигнал", "Diagram: the satellite sends a radio wave and receives its echo together with an outside signal")}>
      <path d="M0 352C190 336 330 356 520 348S890 338 1100 352V400H0Z" fill="#dfe5e6" />
      <path d="M548 66 292 346H628Z" fill="#101314" opacity=".07" />
      <g transform="translate(548 50) rotate(-8)"><rect x="-22" y="-15" width="44" height="30" fill="#101314" /><path d="M-92-9h60V9h-60ZM32-9h60V9H32Z" fill="none" stroke="#101314" strokeWidth="3" /><path d="M-72-9V9M-52-9V9M52-9V9M72-9V9" stroke="#101314" strokeWidth="2" /></g>
      <path d="M520 92 356 318" stroke="#101314" strokeWidth="4" /><path d="m350 328 3-22 15 11Z" fill="#101314" />
      <path d="M420 318 548 102" stroke="#101314" strokeWidth="4" strokeDasharray="3 9" strokeLinecap="round" /><path d="m555 90-2 22-16-10Z" fill="#101314" />
      <g stroke="#c26a00" strokeWidth="4" fill="none"><path d="M812 346l22-74 22 74M820 322h28M826 300h16" /><path d="M834 262 590 88" /><path d="M806 262a30 30 0 0 1 14-26M790 268a50 50 0 0 1 20-46M774 274a70 70 0 0 1 26-66" strokeWidth="3" /></g><path d="m580 81 22 4-11 15Z" fill="#c26a00" />
      <g className="sl"><text x="398" y="176" textAnchor="end">{tr("радіохвиля", "radio wave")}</text><text x="496" y="270">{tr("відлуння", "echo")}</text><text x="730" y="160" className="o">{tr("чужий сигнал", "outside signal")}</text><text x="660" y="46">{tr("693 км над землею", "693 km above the ground")}</text></g>
    </svg>
    <div className="st-3">
      <p><b>{tr("Радар бачить завжди.", "Radar always sees.")}</b> {tr("Йому не потрібне сонце й не заважають хмари. Світле на знімку це те, що добре відбиває: міста, мости, судна. Спокійна вода темна.", "It needs no sunlight and clouds do not get in the way. Bright means a good reflector: cities, bridges, ships. Calm water is dark.")}</p>
      <p><b>{tr("Антена не розрізняє, чиє це.", "The antenna cannot tell whose signal it is.")}</b> {tr("Вона приймає все на своїй частоті. Навіть слабкий передавач помітний: його сигнал летить напряму, а відлуння розсіюється дорогою.", "It receives everything on its frequency. Even a weak transmitter is noticeable: its signal comes straight up, while the echo is scattered on the way.")}</p>
      <p><b>{tr("Тож завада стає слідом.", "So interference leaves a trace.")}</b> {tr("На картинці це пелена або смуги. У сирому записі антени видно навіть форму сигналу, і за нею можна здогадатися, що це за передавач.", "In the picture it is a haze or stripes. The raw antenna recording shows even the shape of the signal, which hints at the kind of transmitter.")}</p>
    </div>
    <Pro><p>{tr("Sentinel-1 IW, C-діапазон, центральна частота 5405 МГц, поляризація VV. Знімки GRD дають рівень завади: наскільки найтемніші місця ділянки 40 на 40 км світліші за спокійний рівень, у дБ. Тип сигналу беремо із сирих записів RAW (Level-0), по кожному імпульсу окремо.", "Sentinel-1 IW, C-band, centre frequency 5405 MHz, VV polarisation. GRD images give the interference level: how much brighter the darkest parts of the 40 by 40 km area are than the calm level, in dB. The signal type comes from raw (Level-0) recordings, pulse by pulse.")}</p></Pro>
  </section>
);

const MARKS = {
  calm: [[41, 33, tr("Місто Керч", "The city of Kerch")], [59, 64, tr("Кримський міст", "The Crimean Bridge"), 1], [67, 5.5, tr("Судна на якорі", "Ships at anchor")], [78, 52, tr("Вода, зернистість від хвиль", "Water, grainy from waves")]],
  loud: [[86, 87, tr("Пелена: сигнал майже безперервний", "Haze: the signal is almost continuous"), 1], [78, 24, tr("Рівні риски: сигнал повторюється", "Even dashes: the signal repeats"), 1], [32, 72, tr("Край смуги зйомки", "Edge of an imaging swath"), 1]],
};
function Anatomy({ open }) {
  const [k, setK] = useState("loud"), d = k === "calm" ? "2025-09-26" : "2026-12-21";
  return (
    <section className="st-dark"><div className="w st-anat">
      <div className={`st-pic ${k}`}>
        <img src="/story/calm.webp" width="800" height="800" loading="lazy" decoding="async" alt={tr("Керченська протока у спокійний день", "The Kerch Strait on a calm day")} />
        <img src="/story/loud.webp" width="800" height="800" loading="lazy" decoding="async" alt={tr("Та сама протока під сильною завадою", "The same strait under strong interference")} />
        {MARKS[k].map(([x, y, t, left]) => <span key={t} className={left ? (x < 45 ? "left flip" : "left") : ""} style={{ left: `${x}%`, top: `${y}%` }}>{t}</span>)}
      </div>
      <div>
        <h2>{tr("Одна протока, два різні дні", "One strait, two different days")}</h2>
        <div className="seg" role="group" aria-label={tr("Який день показати", "Which day to show")}><button aria-pressed={k === "calm"} onClick={() => setK("calm")}>{tr("Спокійний", "Calm")}</button><button aria-pressed={k === "loud"} onClick={() => setK("loud")}>{tr("Із завадою", "With interference")}</button></div>
        <p>{k === "calm" ? tr("26 вересня 2025. Видно кожне судно, поля й опори мосту. Рівень 0,7 дБ, тобто сторонніх сигналів майже немає.", "26 September 2025. Every ship, the fields and the bridge are visible. The level is 0.7 dB, so there are almost no outside signals.") : tr("21 грудня 2026. Той самий супутник, те саме місце. Рівень 4,5 дБ: темні місця майже втричі світліші, ніж мали б бути.", "21 December 2026. The same satellite, the same place. The level is 4.5 dB: dark areas are almost three times brighter than they should be.")}</p>
        <button className="ghost" onClick={() => open("kerch_bridge", d)}>{tr("Відкрити цей знімок", "Open this image")}</button>
      </div>
    </div></section>
  );
}

const SIG = {
  saw: [tr("Пилка", "Sawtooth"), tr("Частота повільно росте й різко падає.", "The frequency climbs slowly and drops sharply."), tr("Схоже на радар безперервного випромінювання або простий глушник", "Resembles a continuous-wave radar or a simple jammer")],
  tri: [tr("Трикутник", "Triangle"), tr("Угору й униз з однаковою швидкістю.", "Up and down at the same speed."), tr("Так часто працюють радари, що вимірюють відстань і швидкість", "Typical of radars that measure distance and speed")],
  cw: [tr("Рівна лінія", "Flat line"), tr("Передавач стоїть на одній частоті.", "The transmitter stays on one frequency."), tr("Зв'язок, телеметрія або службовий сигнал", "Communications, telemetry or a service signal")],
  pulse: [tr("Імпульс", "Pulse"), tr("Короткий сплеск і тиша.", "A short burst, then silence."), tr("Звичайний імпульсний радар: наземний, корабельний чи погодний", "An ordinary pulsed radar: on the ground, on a ship or for weather")],
};
function Rates() {
  const T = S.types, m = Math.max(...T.hist), w = 100 / T.hist.length;
  return (
    <figure className="st-rates">
      <svg viewBox="0 0 100 30" preserveAspectRatio="none" aria-hidden="true">{T.hist.map((v, i) => <rect key={i} x={i * w} y={30 - (v / m) * 30} width={w * 0.82} height={(v / m) * 30} />)}</svg>
      <div>{T.rates.map((r) => <span key={r} style={{ left: `${((r - T.lo) / (T.step * T.hist.length)) * 100}%` }}>{fmt(r, 2)}</span>)}</div>
      <figcaption>{tr("Швидкість росту частоти, МГц за мікросекунду. Висота: скільки сплесків.", "Rate of frequency climb, MHz per microsecond. Height: number of bursts.")}</figcaption>
    </figure>
  );
}
const Signals = () => (
  <section className="w st-sig">
    <h2>{tr("У сирому записі видно почерк передавача", "The raw recording shows the transmitter's handwriting")}</h2>
    <p className="st-lead">{tr("Зліва направо йде час, знизу вгору частота. Уся ширина картинки менша за пів тисячної секунди.", "Time runs left to right, frequency bottom to top. Each picture spans less than half a thousandth of a second.")}</p>
    <div className="st-sigs">{S.signals.map((s) => (
      <figure key={s.k}><img src={`/story/${s.k}.webp`} width="720" height="374" loading="lazy" decoding="async" alt={SIG[s.k][0]} />
        <figcaption><h3>{SIG[s.k][0]}</h3><p>{SIG[s.k][1]}</p><p className="like">{SIG[s.k][2]}.</p><small>{s.f0}–{s.f1} {tr("МГц", "MHz")}, {s.us} {tr("мкс", "µs")}. {short({ id: s.loc, name: S.places.find((p) => p.id === s.loc).name })}, {nice(s.d)}</small></figcaption></figure>
    ))}</div>
    <div className="st-two"><div><h3>{tr("Чотири швидкості повторюються всюди", "Four speeds keep coming back")}</h3><p>{tr(`Ми виміряли ${num(S.types.n)} чистих сплесків. У ${Math.round((1 - S.types.other / S.types.n) * 100)}% частота росте з однією з чотирьох швидкостей, хоч над Кримом, хоч над Ростовом, у 2025 і у 2026. Можливо, за цим стоїть схожа техніка, але довести це зі знімків не можна.`, `We measured ${num(S.types.n)} clean bursts. In ${Math.round((1 - S.types.other / S.types.n) * 100)}% of them the frequency climbs at one of four speeds, over Crimea and Rostov alike, in 2025 and in 2026. Similar equipment may be behind this, but images cannot prove it.`)}</p></div><Rates /></div>
    <Pro><p>{tr("Спектрограми пораховано з ехо-рядків RAW після вирахування звичного відлуння місця. Суцільний шум зараховуємо, лише коли він щонайменше на 8 дБ гучніший за звичний рівень цього місця на тій самій трасі. Швидкості однакові на трьох супутниках і в трьох смугах зйомки, тож це не властивість приймача.", "Spectrograms are computed from RAW echo lines after removing the usual echo of the place. Broadband noise counts only when it is at least 8 dB above the usual level of that place on the same track. The rates match across three satellites and three swaths, so they are not a receiver artefact.")}</p></Pro>
  </section>
);

const sw = (id) => pct(S.share[id], 0);
const STEPS = [
  { v: [[42.9, 31.0], [52.4, 47.0]], h: tr("Де супутник чує чужий сигнал", "Where the satellite hears an outside signal"), t: tr(`Що яскравіше, то частіше в цей бік чути бігучу частоту. Карта зібрана з ${S.raw} сирих записів за ${passes(S.rpass)}. Темні ділянки це місця, де прольотів замало.`, `The brighter it is, the more often a sweeping signal is heard in that direction. The map is built from ${S.raw} raw recordings over ${passes(S.rpass)}. Dark areas had too few passes.`) },
  { v: [[43.9, 34.6], [46.4, 38.3]], at: ["kerch_bridge", "novorossiysk"], h: tr("Керченська протока", "The Kerch Strait"), n: sw("kerch_bridge"), t: tr(`Стільки часу над Кримським мостом чути сигнал, що швидко змінює частоту. Поруч, у Новоросійську, ${sw("novorossiysk")}.`, `That is how much of the time a fast-changing signal is heard over the Crimean Bridge. In nearby Novorossiysk it is ${sw("novorossiysk")}.`) },
  { v: [[43.7, 31.9], [46.4, 35.3]], at: ["sevastopol", "saky", "belbek"], h: tr("Захід Криму ще гучніший", "Western Crimea is even louder"), n: sw("sevastopol"), t: tr(`Севастополь. У Саках ${sw("saky")}, у Бельбеку ${sw("belbek")}. Сигнал чути і у 2025, і у 2026 році, тож це не випадковий епізод.`, `Sevastopol. Saky has ${sw("saky")}, Belbek ${sw("belbek")}. The signal is heard in both 2025 and 2026, so it is not a one-off.`) },
  { v: [[45.6, 36.0], [48.6, 41.4]], at: ["rostov", "mariupol", "donetsk"], h: tr("Ростов і Азовське море", "Rostov and the Sea of Azov"), n: sw("rostov"), t: tr(`Майже як біля мосту. А над північчю Азовського моря до серпня 2026 гучними були ${S.azov.before[0]} з ${S.azov.before[1]} прольотів, відтоді ${S.azov.after[0]} з ${S.azov.after[1]}. Це натяк на зміну, але ще не доказ.`, `Almost as loud as the bridge. Over the northern Sea of Azov ${S.azov.before[0]} of ${S.azov.before[1]} passes were loud before August 2026, and ${S.azov.after[0]} of ${S.azov.after[1]} since. A hint of a change, not yet proof.`) },
  { v: [[49.3, 33.0], [56.8, 48.2]], at: ["moscow", "kursk", "belgorod", "engels"], h: tr("Далі на північ майже тихо", "Further north it is almost quiet"), n: tr("до 1%", "under 1%"), t: tr(`Москва, Курськ, Бєлгород, Енгельс: за цілими знімками ${fmt(Math.min(...Object.values(S.far).map((f) => f.sweep)) * 100)}–${pct(Math.max(...Object.values(S.far).map((f) => f.sweep)))} часу. Гучні знімки трапляються, але це окремі дні.`, `Moscow, Kursk, Belgorod, Engels: ${fmt(Math.min(...Object.values(S.far).map((f) => f.sweep)) * 100)}–${pct(Math.max(...Object.values(S.far).map((f) => f.sweep)))} of the time over full images. Loud images happen, but only on single days.`) },
];
function MapStory({ goMap }) {
  const box = useRef(null), [k, setK] = useState(0);
  useEffect(() => {   // без слухача прокрутки: браузер сам каже, який крок посередині
    const io = new IntersectionObserver((es) => es.forEach((e) => e.isIntersecting && setK(+e.target.dataset.k)), { rootMargin: "-55% 0px -44% 0px" });
    box.current.querySelectorAll(".st-step").forEach((e) => io.observe(e));
    return () => io.disconnect();
  }, []);
  return (
    <section className="st-tell">
      <StoryMap view={STEPS[k].v} at={STEPS[k].at} />
      <div className="st-steps" ref={box}>{STEPS.map((s, i) => (
        <div key={i} className={`st-step${i === k ? " on" : ""}`} data-k={i}><div><h2>{s.h}</h2>{s.n && <b className="n">{s.n}</b>}<p>{s.t}</p>
          {i === STEPS.length - 1 && <button className="ghost" onClick={goMap}>{tr("Відкрити повну карту", "Open the full map")}</button>}</div></div>
      ))}</div>
    </section>
  );
}

function Bridge({ open }) {
  const B = S.bridge, t0 = Date.parse("2025-01-01"), t1 = Date.parse("2027-01-01"), top = Math.max(...B.map((b) => b[2] ?? 0)) * 1.06, x = (d) => ((Date.parse(d) - t0) / (t1 - t0)) * 100;
  const [h, setH] = useState(null), cur = B[h ?? B.length - 1], hits = S.strikes.filter((s) => s.hit).length, loud = B.filter((b) => b[2] >= 3).length, calm = B.filter((b) => b[2] !== null && b[2] < 1.5).length;
  const near = (e) => { const r = e.currentTarget.getBoundingClientRect(), p = ((e.clientX - r.left) / r.width) * 100; return B.reduce((m, b, i) => (Math.abs(x(b[0]) - p) < Math.abs(x(B[m][0]) - p) ? i : m), 0); };
  return (
    <section className="w st-bridge">
      <h2>{tr("Кримський міст: два роки по днях", "The Crimean Bridge: two years, day by day")}</h2>
      <p className="st-lead">{tr(`Із ${shots(B.length)} ${calm} спокійні, а ${loud} засвічені щонайменше вдвічі. Червоні лінії це ${hits} підтверджених ночей ударів по мосту.`, `Out of ${shots(B.length)}, ${calm} are calm and ${loud} are at least twice as bright as normal. Red lines mark ${hits} confirmed nights of strikes on the bridge.`)}</p>
      <p className="st-read" aria-live="polite">{nice(cur[0])}, {cur[1]}: <b>{fmt(cur[2])} {DB}</b></p>
      <div className="st-chart" onPointerMove={(e) => setH(near(e))} onPointerLeave={() => setH(null)} onClick={(e) => open("kerch_bridge", B[near(e)][0])} role="img" aria-label={tr("Рівень завади на кожному знімку мосту", "Interference level in every image of the bridge")}>
        {[3, 1.5].map((v) => <u key={v} style={{ bottom: `${(v / top) * 100}%` }}><em>{fmt(v)} {DB}</em></u>)}
        {S.strikes.filter((s) => s.hit).map((s) => <s key={s.n} style={{ left: `${x(s.n)}%` }} />)}
        {B.map((b, i) => <i key={b[0] + b[1]} className={`${b[2] >= 4.5 ? "l3" : b[2] >= 3 ? "l2" : b[2] >= 1.5 ? "l1" : "l0"}${i === h ? " on" : ""}`} style={{ left: `${x(b[0])}%`, height: `${((b[2] ?? 0) / top) * 100}%` }} />)}
      </div>
      <div className="st-axis">{[0, 3, 6, 9, 12, 15, 18, 21].map((m) => <span key={m}>{MON[m % 12]}{m % 12 === 0 && ` ${2025 + m / 12}`}</span>)}</div>
      <p className="st-note">{tr("Натисніть на стовпчик, щоб відкрити знімок. У листопаді та грудні 2026 знімків більше, бо ми качали їх майже щодня.", "Click a bar to open the image. November and December 2026 have more images because we downloaded them almost daily.")}</p>
    </section>
  );
}

const Attacks = () => (
  <section className="st-red"><div className="w">
    <div><h2>{tr("Улітку 2026 року атаки на Крим стали майже щоденними", "In summer 2026 attacks on Crimea became almost daily")}</h2>
      <p>{tr(`У липні 2025 таких діб було ${S.attacks[0][6]}. У липні 2026 уже ${S.attacks[1][6]}. Восени їх знову поменшало.`, `In July 2025 there were ${S.attacks[0][6]} such days. In July 2026 there were ${S.attacks[1][6]}. In autumn the number fell again.`)}</p>
      <small>{tr(`Доба рахується, якщо про влучання в одному місці Криму написали щонайменше шість Telegram-каналів, і українські чи незалежні, і російські. Ураховано лише ${S.channels} каналів, що писали всі два роки. Усього прочитано ${num(S.posts)} дописів.`, `A day counts if at least six Telegram channels, both Ukrainian or independent and Russian, reported hits at the same place in Crimea. Only the ${S.channels} channels active through both years are counted. ${num(S.posts)} posts were read in total.`)}</small></div>
    <div><p className="lg"><span><i className="p" />2025</span><span><i />2026</span></p>
      <div className="bars" role="img" aria-label={tr("Кількість діб з атаками на Крим по місяцях", "Days with attacks on Crimea by month")}>{MON.map((m, i) => <div key={m}>{[0, 1].map((y) => <i key={y} className={y ? "" : "p"} style={{ height: `${(S.attacks[y][i] / 31) * 100}%` }}>{y === 1 && <b>{S.attacks[1][i]}</b>}</i>)}<span>{m}</span></div>)}</div></div>
  </div></section>
);

// Крапки різниць: одна крапка на пару, шкала стиснута, щоб було видно і малі, і великі значення.
function Dots() {
  const P = S.pairs, f = (v) => 50 + (Math.sign(v) * Math.log1p(Math.abs(v)) / Math.log1p(60)) * 48, cols = {};
  const D = P.dots.map((v) => { const c = Math.round(f(v) / 2); cols[c] = (cols[c] ?? 0) + 1; return [c * 2, cols[c]]; }), top = Math.max(...Object.values(cols));
  return (
    <figure className="st-dots"><svg viewBox={`0 0 100 ${top * 1.6 + 6}`} role="img" aria-label={tr("Різниця завад у кожній парі ночей", "Difference in interference for every pair of nights")}>
      <line x1="50" x2="50" y1="0" y2={top * 1.6 + 1} />{D.map(([x, n], i) => <circle key={i} cx={x} cy={(top - n) * 1.6 + 1} r=".68" className={P.dots[i] > 0 ? "a" : ""} />)}
      {[-50, -10, -2, 0, 2, 10, 50].map((v) => <text key={v} x={f(v)} y={top * 1.6 + 4.6} textAnchor="middle">{v > 0 ? `+${v}` : String(v).replace("-", "−")}</text>)}</svg>
      <figcaption>{tr("Кожна крапка це пара ночей над тим самим місцем. Праворуч ті, де в ніч атаки сигнал чули довше, у відсотках часу прольоту.", "Each dot is a pair of nights over the same place. On the right: the signal was heard longer on the attack night, in percent of the pass.")}</figcaption></figure>
  );
}
const NoLink = () => { const P = S.pairs; return (
  <section className="w st-link">
    <div className="st-two"><div><h2>{tr("Чи більше завад у ніч атаки? Ні", "Is there more interference on attack nights? No")}</h2>
      <p>{tr(`Ми взяли ${P.n} ранкових прольотів після атак і для кожного знайшли тиху ніч: те саме місце, та сама траса супутника. Сигнал чути ${fmt(P.attack)}% часу в ніч атаки і ${fmt(P.quiet)}% у тиху.`, `We took ${P.n} morning passes after attacks and found a quiet night for each: same place, same satellite track. The signal is heard ${fmt(P.attack)}% of the time on attack nights and ${fmt(P.quiet)}% on quiet ones.`)}</p>
      <p>{tr("Це не означає, що радари мовчать. Супутник пролітає зранку й увечері, часто через години після атаки, і чує лише вузьку смугу частот.", "This does not mean the radars are silent. The satellite passes in the morning and evening, often hours after an attack, and hears only a narrow band of frequencies.")}</p></div><Dots /></div>
    <Pro><p>{tr(`Перевірку (бігуча частота, ранкові прольоти) визначено до збору даних. Різниця ${fmt(P.diff, 2)} відсоткового пункту, межа випадкового розкиду ±${fmt(P.lim, 2)}, p = ${fmt(P.p, 2)}. Перестановковий тест за знаком, сусідні місця однієї ночі переставляємо разом: ${P.nights} незалежних ночей. Погоду в парах окремо не враховано.`, `The test (sweeping signal, morning passes) was fixed before the data were collected. Difference ${fmt(P.diff, 2)} percentage points, random spread ±${fmt(P.lim, 2)}, p = ${fmt(P.p, 2)}. Sign-flip permutation test with nearby places of the same night flipped together: ${P.nights} independent nights. Weather was not controlled for in the pairs.`)}</p></Pro>
  </section>
); };

const Know = () => (
  <section className="st-know"><div className="w">
    <h2>{tr("Що можна сказати, а чого не можна", "What we can say and what we cannot")}</h2>
    <div><h3>{tr("Видно зі знімків", "Visible in the images")}</h3><ul>{[tr("Де й коли супутник чув чужий сигнал", "Where and when the satellite heard an outside signal"), tr("Наскільки сильно засвічено кадр", "How strongly the frame is lit up"), tr("Якого типу сигнал і як міняється його частота", "The type of signal and how its frequency changes")].map((t) => <li key={t}>{t}</li>)}</ul></div>
    <div><h3>{tr("Знімок цього не показує", "Not visible in the images")}</h3><ul>{[tr("Чий це передавач і навіщо він працює", "Whose transmitter it is and why it is on"), tr("Де саме він стоїть: точність до 80 км", "Where exactly it stands: accuracy is about 80 km"), tr("Радари й глушники на інших частотах, наприклад глушіння GPS", "Radars and jammers on other frequencies, such as GPS jamming")].map((t) => <li key={t}>{t}</li>)}</ul></div>
    <div><h3>{tr("Як ми себе перевіряли", "How we checked ourselves")}</h3><ul>{[tr(`Захід Ірландії, де завад бути не повинно: ${fmt(S.share.control * 100)}% у ${S.passes.control} записах`, `Western Ireland, where none is expected: ${fmt(S.share.control * 100)}% in ${S.passes.control} recordings`), tr("Три супутники дають ту саму картину", "Three satellites show the same picture"), tr("Кожен проліт рахуємо один раз, навіть якщо він накриває кілька місць", "Each pass counts once, even when it covers several places")].map((t) => <li key={t}>{t}</li>)}</ul></div>
  </div></section>
);

const Places = ({ open }) => (
  <section className="st-dark st-places"><div className="w">
    <h2>{tr("Виберіть місце й подивіться самі", "Pick a place and see for yourself")}</h2>
    <div>{S.places.map((p, i) => <button key={p.id} onClick={() => open(p.id)}><i style={{ backgroundPosition: `${((i % 7) / 6) * 100}% ${(Math.floor(i / 7) / 2) * 100}%` }} /><b>{short(p)}</b><span>{shots(p.n)}, {tr("до", "up to")} {fmt(p.v)} {DB}</span></button>)}</div>
  </div></section>
);

export default function Story({ open, goMap }) {
  return <div className="story"><Hero open={open} /><How /><Anatomy open={open} /><Signals /><MapStory goMap={goMap} /><Bridge open={open} /><Attacks /><NoLink /><Know /><Places open={open} /></div>;
}
