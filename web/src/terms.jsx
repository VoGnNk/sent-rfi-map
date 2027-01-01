// Словник: підказки над словами (клік або наведення) і сторінка «Словник».
import { EN, tr } from "./i18n.js";
import { useEffect, useRef, useState } from "react";

const TERMS_UK = {
  rfi: ["Радіозавада", "Чужий радіосигнал, який супутник приймає разом із власним відлунням. На знімку це світлі смуги або пелена."],
  sar: ["Радарний знімок", "Супутник сам світить радіохвилею на землю і записує відлуння. Тому бачить уночі й крізь хмари. Світле сильно відбиває (мости, судна, міста), темне слабко (спокійна вода)."],
  db: ["дБ (децибел)", "Шкала, що показує, у скільки разів щось сильніше. +3 дБ удвічі, +10 дБ у 10 разів, +20 дБ у 100 разів."],
  excess: ["Перевищення", "На скільки найтемніші місця знімка світліші за спокійний рівень поруч. Завада додає потужності скрізь, тож навіть темна вода світлішає."],
  window: ["Ділянка навколо місця", "Квадрат 40 на 40 км. Саме його показано на знімку, і для нього рахується число."],
  share3: ["Частка ділянки понад 3 дБ", "Яка частина квадрата помітно засвічена, тобто щонайменше вдвічі сильніша за спокійний рівень."],
  sat: ["S1A, S1C, S1D", "Три супутники Sentinel-1 Європейської космічної агенції. У кожного трохи свій власний шум, тому найчесніше порівнювати знімки одного супутника."],
  raw: ["Сирий запис", "Те, що антена прийняла до перетворення на картинку. Приблизно 28 секунд прольоту. Лише в ньому видно форму й частоту чужого сигналу."],
  swath: ["Смуги зйомки 1, 2, 3", "Супутник знімає територію трьома паралельними смугами, кожна близько 80 км завширшки, і швидко перемикається між ними. Сигнал в одній смузі й тиша в іншій означають, що джерело освітлює антену лише під певним кутом."],
  mhz: ["МГц і ГГц", "Частота: мільйони й мільярди коливань за секунду. Sentinel-1 працює біля 5405 МГц, це 5,405 ГГц."],
  spectro: ["Спектрограма", "Картинка сигналу: зліва направо час, знизу вгору частота, світле означає сильно. Тут уся ширина менша за пів тисячної секунди."],
  noise: ["Суцільний шум", "Приймач засвічено рівномірно на всіх частотах, без жодного малюнка. Так працює шумова завада, але так само виглядає й суміш багатьох сигналів. Рахуємо лише те, що на 8 дБ гучніше за звичне відлуння цього місця."],
  sweep: ["Бігуча частота (свип)", "Передавач безперервно водить частоту вгору й униз. На спектрограмі це зигзаг. Так роблять прості глушники й деякі радари безперервного випромінювання."],
  stype: ["Тип сигналу 1–4", "Групи сигналів із бігучою частотою за швидкістю, з якою частота росте: приблизно 0,35, 0,39, 0,47 і 0,54 МГц за мікросекунду. Однаковий тип не означає, що це той самий передавач."],
  cw: ["Стала частота", "Вузька лінія: передавач стоїть на одній частоті."],
  pulse: ["Радарний імпульс", "Короткий сплеск у десятки мікросекунд, після якого тиша. Так випромінюють звичайні імпульсні радари."],
  esa: ["Звіт ESA", "Оцінка завад, яку Європейська космічна агенція додає до кожного знімка. Вона не залежить від наших розрахунків."],
  firms: ["NASA FIRMS", "Карта теплових аномалій із супутників: пожежі, вибухи, факели на заводах."],
  acled: ["ACLED", "Міжнародна база воєнних подій. Безкоштовний доступ показує події, старші за рік."],
  wind: ["Вітер і дощ", "Хвилі світлішають на радарі. Сильний вітер може підняти число без жодної завади, тому погоду варто перевіряти."],
  pval: ["Імовірність випадковості (p)", "Як часто така сама різниця вийшла б, якби дати ударів розкидати навмання. Менше 0,05 зазвичай вважають помітним."],
  reb: ["РЕБ", "Радіоелектронна боротьба: навмисне глушіння зв'язку, навігації чи радарів."],
};

const TERMS_EN = {
  rfi: ["Radio interference", "A radio signal from someone else's transmitter that the satellite receives together with its own echo. In the image it shows as bright stripes or haze."],
  sar: ["Radar image", "The satellite lights up the ground with radio waves and records the echo, so it sees at night and through clouds. Strong reflectors look bright (bridges, ships, cities), weak ones dark (calm water)."],
  db: ["dB (decibel)", "A scale showing how many times stronger something is. +3 dB is twice, +10 dB is 10 times, +20 dB is 100 times."],
  excess: ["Excess", "How much brighter the darkest parts of the image are than the calm level nearby. Interference adds power everywhere, so even dark water gets brighter."],
  window: ["Area around the place", "A 40 by 40 km square. This is what the image shows and what the number is calculated for."],
  share3: ["Share of the area above 3 dB", "How much of the square is visibly lit up, meaning at least twice as strong as the calm level."],
  sat: ["S1A, S1C, S1D", "Three Sentinel-1 satellites of the European Space Agency. Each has slightly different noise of its own, so it is fairest to compare images from the same satellite."],
  raw: ["Raw recording", "What the antenna received before it was turned into an image, about 28 seconds of flight. Only here can you see the shape and frequency of an outside signal."],
  swath: ["Swaths 1, 2, 3", "The satellite images the ground in three parallel swaths, each about 80 km wide, and switches between them quickly. A signal in one swath and silence in another mean the source reaches the antenna only at a certain angle."],
  mhz: ["MHz and GHz", "Frequency: millions and billions of oscillations per second. Sentinel-1 works near 5405 MHz, which is 5.405 GHz."],
  spectro: ["Spectrogram", "A picture of a signal: time runs left to right, frequency bottom to top, and bright means strong. Here the full width is less than half a thousandth of a second."],
  noise: ["Broadband noise", "The receiver is lit up evenly at all frequencies, with no pattern. Noise jamming looks like this, but so does a mix of many signals. We count only what is 8 dB louder than the usual echo of the place."],
  sweep: ["Sweeping frequency (sweep)", "The transmitter keeps moving its frequency up and down, which draws a zigzag on a spectrogram. Simple jammers and some continuous-wave radars do this."],
  stype: ["Signal types 1–4", "Groups of sweeping signals by how fast the frequency climbs: about 0.35, 0.39, 0.47 and 0.54 MHz per microsecond. The same type does not mean the same transmitter."],
  cw: ["Steady frequency", "A narrow line: the transmitter stays on one frequency."],
  pulse: ["Radar pulse", "A short burst of tens of microseconds followed by silence. Ordinary pulsed radars transmit this way."],
  esa: ["ESA report", "An interference estimate the European Space Agency attaches to each image. It does not depend on our calculations."],
  firms: ["NASA FIRMS", "A map of heat anomalies seen by satellites: fires, explosions, gas flares at plants."],
  acled: ["ACLED", "An international database of conflict events. Free access covers events older than one year."],
  wind: ["Wind and rain", "Waves look brighter on radar. Strong wind can raise the number with no interference at all, so the weather is worth checking."],
  pval: ["Chance of coincidence (p)", "How often the same difference would appear if the strike dates were scattered at random. Below 0.05 is usually considered noticeable."],
  reb: ["Electronic warfare", "Deliberate jamming of communications, navigation or radars."],
};
export const TERMS = EN ? TERMS_EN : TERMS_UK;

export function Term({ k, children }) {
  const t = TERMS[k];
  const [pos, setPos] = useState(null);
  const ref = useRef(null);
  const open = () => {
    const r = ref.current.getBoundingClientRect();
    const w = Math.min(320, window.innerWidth - 24);
    const left = Math.max(12, Math.min(r.left, window.innerWidth - w - 12));
    const up = r.top > 190;
    setPos({ left, width: w, ...(up ? { bottom: window.innerHeight - r.top + 8 } : { top: r.bottom + 8 }) });
  };
  useEffect(() => {
    if (!pos) return;
    const close = () => setPos(null);
    window.addEventListener("scroll", close, true);
    return () => window.removeEventListener("scroll", close, true);
  }, [pos]);
  return (
    <span className="term" ref={ref} tabIndex={0} role="button" aria-label={`${t[0]}: ${t[1]}`}
          onMouseEnter={open} onMouseLeave={() => setPos(null)} onFocus={open} onBlur={() => setPos(null)} onClick={open}>
      {children ?? t[0]}
      {pos && <span className="termbox" style={pos}><b>{t[0]}</b>{t[1]}</span>}
    </span>
  );
}

export function Glossary() {
  return (
    <section className="page glossary">
      <h1>{tr("Словник", "Glossary")}</h1>
      <p className="lead">{tr("Ці слова на сайті підкреслено крапками. Натисніть на слово, і пояснення з'явиться поруч.", "These words have a dotted underline across the site. Click one and the explanation appears next to it.")}</p>
      <dl data-tour="terms">{Object.entries(TERMS).map(([k, [t, d]]) => <div key={k}><dt>{t}</dt><dd>{d}</dd></div>)}</dl>
    </section>
  );
}
