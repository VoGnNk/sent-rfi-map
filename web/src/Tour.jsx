import { tr } from "./i18n.js";
import { useEffect, useLayoutEffect, useRef, useState } from "react";

// Підказки: підсвічують справжні частини сайту. Кнопка «Як читати» показує все, а перший візит на «Знімки» лише те, що після історії.
const ALL = [
  { tab: "story", t: tr("Супутник слухає землю", "The satellite listens to the ground"), d: tr("Sentinel-1 світить радіохвилею вниз і записує відлуння. Якщо внизу працює чужий передавач на тій самій частоті, супутник чує і його. Ці сліди ми й шукаємо.", "Sentinel-1 sends radio waves down and records the echo. If someone else's transmitter works on the same frequency, the satellite hears it too. Those traces are what we look for.") },
  { tab: "story", at: "tabs", t: tr("Чотири сторінки", "Four pages"), d: tr("«Історія» коротко розповідає головне. «Знімки» показують кожен день окремо. «Карта» показує, де сигнал чути найчастіше. «Словник» пояснює слова.", "“Story” tells the main points. “Images” shows every day on its own. “Map” shows where the signal is heard most often. “Glossary” explains the words.") },
  { tab: "story", at: "slider", live: true, t: tr("Посуньте повзунок", "Move the slider"), d: tr("Ліворуч спокійний день, праворуч те саме місце під завадою. Різниця між ними і є слід чужого сигналу.", "On the left is a calm day, on the right the same place under interference. The difference is the trace of an outside signal.") },
  { tab: "story", at: "pro", live: true, t: tr("Гортайте далі", "Keep scrolling"), d: tr("Нижче типи сигналу, карта, міст день за днем і чого дані не доводять. У блоках «Для фахівців» сховано метод і статистику: натисніть, щоб розгорнути.", "Below are the signal types, the map, the bridge day by day and what the data cannot prove. The “For specialists” blocks hold the method and statistics: click to open.") },
  { at: "place", t: tr("Виберіть місце", "Choose a place"), d: tr("Тут 21 місце. Найбільше даних про Кримський міст: 80 знімків і перевірені ночі ударів. Посилання в адресному рядку веде саме на відкритий знімок.", "There are 21 places. The Crimean Bridge has the most data: 80 images and verified nights of strikes. The link in the address bar leads to the exact image you have open.") },
  { at: "image", t: tr("Подивіться на знімок", "Look at the image"), d: tr("Темне це вода, світле це міста, судна, міст. Широка світла смуга або пелена це слід завади. Знімок можна збільшити, тягнути й відкрити кнопкою «На весь екран».", "Dark is water; bright is cities, ships, the bridge. A wide bright stripe or haze is a trace of interference. You can zoom in, drag, and open it with “Full screen”.") },
  { at: "strip", live: true, t: tr("Усі дні одним рядком", "All days in one strip"), d: tr("Один стовпчик це один знімок: що вищий і темніший, то сильніша завада. Синім позначено відкритий день, червоною рискою день біля удару по мосту. «Показ» гортає дні сам.", "One bar is one image: the taller and darker, the stronger the interference. Blue is the open day, a red mark is a day near a strike on the bridge. “Play” goes through the days for you.") },
  { at: "level", t: tr("Одне число про силу завади", "One number for how strong it is"), d: tr("До 1,5 дБ спокійно. 3 дБ означає вдвічі сильніше за норму, 10 дБ у десять разів.", "Up to 1.5 dB is calm. 3 dB means twice the normal level, 10 dB ten times.") },
  { at: "full", t: tr("Загляньте всередину сигналу", "Look inside the signal"), d: tr("Тут видно частоти, форму сигналу і те, на який тип передавача він схожий. Є і підсумок за всіма знімками місця.", "Here you see the frequencies, the shape of the signal and which type of transmitter it resembles. There is also a summary of all images of the place.") },
  { at: "timeline", t: tr("Знайдіть незвичайні дні", "Find the unusual days"), d: tr("Точка вгорі це засвічений знімок. Помаранчеві риски це теплові точки NASA. Для Кримського мосту червоним позначено підтверджені удари, сірим атаки поруч. Графік теж відкривається на весь екран.", "A dot near the top is a lit-up image. Orange ticks are NASA heat points. For the Crimean Bridge, red marks are confirmed strikes and grey ones are attacks nearby. The chart opens in full screen too.") },
  { at: "compare", t: tr("Порівняйте зі спокійним днем", "Compare with a calm day"), d: tr("Поруч стоїть найспокійніший знімок того самого супутника. Збільшувати можна обидва разом або кожен окремо.", "Next to it is the calmest image from the same satellite. You can zoom both together or each one separately.") },
  { tab: "map", at: "mapmode", t: tr("Три вигляди карти", "Three map views"), d: tr("«Наша ділянка» показує знімок на місцевості. «Знімки цілком» показує, яку територію супутник зняв насправді. «Де завади» світиться там, де сигнал чути найчастіше, а лінії позначають 5, 10 і 20% часу.", "“Our area” puts the image on the ground. “Full images” shows the land the satellite really captured. “Interference” glows where the signal is heard most often, with lines at 5, 10 and 20% of the time.") },
  { tab: "map", at: "map", t: tr("Рамка це ділянка 40 на 40 км", "The frame is a 40 by 40 km area"), d: tr("Усередині лежить знімок вибраного дня, тож видно, що де розташовано. Натисніть «відкрити» вгорі, щоб перейти до нього, або точку іншого місця.", "Inside is the image of the selected day, so you can see what is where. Press “open” at the top to go to it, or click the dot of another place.") },
  { tab: "map", at: "maplist", t: tr("Коли супутник тут пролітав", "When the satellite passed"), d: tr("Натисніть на день, і в рамці з'явиться знімок саме за нього. Колір крапки це супутник.", "Click a day and its image appears in the frame. The dot colour shows which satellite it was.") },
  { tab: "terms", at: "terms", t: tr("Словник: усі терміни просто", "Glossary: every term in plain words"), d: tr("Тут пояснено кожне складне слово сайту. На інших сторінках такі слова підкреслено крапками: натисніть, і пояснення з'явиться поруч.", "Every difficult word on the site is explained here. On other pages these words have a dotted underline: click one and the explanation appears next to it.") },
  { tab: "home", at: "how", t: tr("Це все", "That's all"), d: tr("Захочете повторити, натисніть «Як читати». А головні висновки завжди на сторінці «Історія».", "To see this again, press “How to read”. The main findings are always on the “Story” page.") },
];

const GAP = 12;
// На кроках із live елемент у рамці можна справді натискати: у завісі там отвір.
const hole = ({ left: l, top: t, width: w, height: h }) => `polygon(evenodd, 0 0, 100% 0, 100% 100%, 0 100%, 0 0, ${l}px ${t}px, ${l + w}px ${t}px, ${l + w}px ${t + h}px, ${l}px ${t + h}px, ${l}px ${t}px)`;
const find = (at) => (at ? document.querySelector(`[data-tour="${at}"]`) : null);

export default function Tour({ onClose, onTab, home, part }) {
  const [STEPS] = useState(() => (part === "all" ? ALL : ALL.filter((x) => x.tab !== "story")));
  const [i, setI] = useState(0);
  const [look, setLook] = useState(null); // { spot, card }: де рамка і де картка
  const card = useRef(null), next = useRef(null), root = useRef(null);
  const s = STEPS[i];

  useLayoutEffect(() => { onTab(s.tab === "home" ? home : s.tab ?? "images"); }, [i]); // eslint-disable-line

  // Щокадру дивимось, де блок насправді: сторінка догружається, і блоки зсуваються. Малюємо наново лише коли щось змінилось.
  useLayoutEffect(() => {
    let raf, seen = "", moved = "";
    const t0 = performance.now();
    const frame = () => {
      raf = requestAnimationFrame(frame);
      if (!card.current) return;
      const vw = document.documentElement.clientWidth, vh = window.innerHeight, w = card.current.offsetWidth, h = card.current.offsetHeight;
      const el = find(s.at), r0 = el?.getBoundingClientRect();
      if (!r0?.height) {
        // Блоку ще немає: сторінка відкривається. Картка чекає там, де стояла, а без блока стає посередині.
        if (s.at && !seen) { seen = "wait"; setLook((l) => l && { ...l, spot: null }); }
        if ((!s.at || performance.now() - t0 > 5000) && seen !== "mid") { seen = "mid"; setLook({ spot: null, card: { left: (vw - w) / 2, top: Math.max(GAP, (vh - h) / 2) } }); }
        return;
      }
      const head = document.querySelector(".top").getBoundingClientRect(), inHead = !!el.closest(".top"), roof = inHead ? 0 : Math.max(0, head.bottom) + GAP;
      // Ставимо блок так, щоб під ним вистачило місця на картку.
      const place = [r0.top + window.scrollY, r0.height, window.scrollY, h, vw, vh].map(Math.round).join();
      if (!inHead && place !== moved) {
        const free = vh - roof - r0.height - h - 3 * GAP;
        if (r0.top < roof || r0.bottom > vh) el.scrollIntoView({ block: r0.height > vh - roof ? "start" : "nearest" }); // панель карти гортається окремо
        window.scrollBy(0, el.getBoundingClientRect().top - roof - Math.max(0, free / 2));
        const q = el.getBoundingClientRect();
        moved = [q.top + window.scrollY, q.height, window.scrollY, h, vw, vh].map(Math.round).join();
      }
      const r = el.getBoundingClientRect(), key = [r.left, r.top, r.width, r.height, w, h, vw, vh].map(Math.round).join();
      if (key === seen) return;
      seen = key;
      const top = Math.max(roof - 6, r.top - 6), left = Math.max(4, r.left - 6), right = Math.min(vw - 4, r.right + 6);
      let bottom = Math.min(vh - 6, r.bottom + 6), c;
      const x = Math.min(Math.max(GAP, left), vw - w - GAP), y = Math.min(Math.max(roof, top), vh - h - GAP);
      if (bottom + h + 2 * GAP <= vh) c = { left: x, top: bottom + GAP };
      else if (top - h - GAP >= roof) c = { left: x, top: top - h - GAP };
      else if (right + w + 2 * GAP <= vw) c = { left: right + GAP, top: y };
      else if (left - w - 2 * GAP >= 0) c = { left: left - w - GAP, top: y };
      else { c = { left: x, top: vh - h - GAP }; bottom = Math.min(bottom, c.top - GAP); } // блок вищий за екран: обводимо ту частину, що над карткою
      setLook({ spot: { left, top, width: right - left, height: bottom - top }, card: c });
    };
    frame();
    return () => cancelAnimationFrame(raf);
  }, [i]); // eslint-disable-line

  // Поки йдуть підказки, сторінка сама стає на потрібне місце, тому коліщатко й палець її не зсувають.
  useEffect(() => {
    const el = root.current, stop = (e) => e.preventDefault();
    el.addEventListener("wheel", stop, { passive: false }); el.addEventListener("touchmove", stop, { passive: false });
    return () => { el.removeEventListener("wheel", stop); el.removeEventListener("touchmove", stop); };
  }, []);
  const last = i === STEPS.length - 1, fwd = () => (last ? onClose() : setI(i + 1));
  useEffect(() => {
    next.current?.focus({ preventScroll: true });
    const k = (e) => { if (e.key === "Escape") onClose(); if (e.target.tagName === "INPUT") return; if (e.key === "ArrowRight" && !last) setI(i + 1); if (e.key === "ArrowLeft" && i) setI(i - 1); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [i, onClose]); // eslint-disable-line
  return (
    <div className="tour" ref={root} role="dialog" aria-modal="true" aria-labelledby="tour-t" aria-describedby="tour-d">
      <div className="veil" style={s.live && look?.spot ? { clipPath: hole(look.spot) } : undefined} />
      {look?.spot ? <div className="spot" style={look.spot} /> : <div className="shade" />}
      <div className="tourcard" ref={card} style={look?.card ?? { visibility: "hidden" }}>
        <h2 id="tour-t">{s.t}</h2>
        <p id="tour-d">{s.d}</p>
        <div>
          <span>{i + 1} {tr("з", "of")} {STEPS.length}</span>
          {i > 0 ? <button onClick={() => setI(i - 1)}>{tr("Назад", "Back")}</button> : <button onClick={onClose}>{tr("Пропустити", "Skip")}</button>}
          <button className="go" ref={next} onClick={fwd}>{last ? tr("Готово", "Done") : tr("Далі", "Next")}</button>
        </div>
      </div>
    </div>
  );
}
