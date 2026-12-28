import { tr } from "./i18n.js";
import { useEffect, useLayoutEffect, useRef, useState } from "react";

// Навчальний тур: підсвічує справжні частини сторінки. Сам відкривається під час першого візиту, далі кнопкою «Як читати».
const STEPS = [
  { t: tr("Супутник слухає землю", "The satellite listens to the ground"), d: tr("Sentinel-1 світить радіохвилею вниз і записує відлуння. Якщо внизу працює чужий передавач на тій самій частоті, супутник чує і його. Ці сліди ми й шукаємо.", "Sentinel-1 sends radio waves down and records the echo. If a foreign transmitter below works on the same frequency, the satellite hears it too. Those traces are what we look for.") },
  { at: "place", t: tr("Виберіть місце", "Choose a place"), d: tr("Найбільше даних про Кримський міст: там 80 знімків і перевірені ночі ударів. Повна аналітика сирого запису антени є для всіх місць. Для восьми, від Ростова до Москви, поки що за останні пів року.", "The Crimean Bridge has the most data: 80 images and verified nights of strikes. Full analysis of the raw antenna recording is available for every place. For eight of them, from Rostov to Moscow, it covers only the last six months so far.") },
  { at: "image", t: tr("Подивіться на знімок", "Look at the image"), d: tr("Темне це вода, світле це міста, судна, міст. Широка світла смуга або пелена впоперек знімка це слід завади. Коліщатко миші над знімком збільшує його, далі знімок можна тягнути.", "Dark is water; bright is cities, ships, the bridge. A wide bright stripe or haze across the image is a trace of interference. Use the mouse wheel over the image to zoom in, then drag to move around.") },
  { at: "level", t: tr("Одне число про силу завади", "One number for how strong it is"), d: tr("До 1,5 дБ спокійно. 3 дБ означає вдвічі сильніше за норму, 10 дБ у десять разів.", "Up to 1.5 dB is calm. 3 dB means twice the normal level, 10 dB ten times.") },
  { at: "timeline", t: tr("Знайдіть незвичайні дні", "Find the unusual days"), d: tr("Точка вгорі це засвічений знімок. Червоні позначки це підтверджені удари по мосту, сірі це атаки поруч.", "A dot near the top is a lit-up image. Red marks are confirmed strikes on the bridge, grey ones are attacks nearby.") },
  { at: "compare", t: tr("Порівняйте з чистим днем", "Compare with a clean day"), d: tr("Поруч стоїть спокійний знімок того самого супутника. Збільшувати можна обидва разом або кожен окремо.", "Next to it is a calm image from the same satellite. You can zoom both together or each one separately.") },
  { at: "full", t: tr("Загляньте всередину сигналу", "Look inside the signal"), d: tr("Тут видно частоти, форму сигналу і те, на який тип передавача він схожий.", "Here you see the frequencies, the shape of the signal and which type of transmitter it resembles.") },
  { tab: "map", at: "map", t: tr("Карта: де це все", "Map: where it all is"), d: tr("Червона рамка це ділянка 40 на 40 км, яку ми перевіряємо. Усередині лежить сам знімок, тож видно, що де розташовано. Інші рамки це інші місця, натисніть на точку, щоб перейти.", "The red frame is the 40 by 40 km area we check, with the image itself inside, so you can see what is where. Other frames are other places; click a dot to go there.") },
  { tab: "map", at: "mapmode", t: tr("Ділянка чи весь знімок", "Our area or the full image"), d: tr("Ми вирізаємо лише малу частину. «Знімки цілком» покаже, яку територію супутник зняв насправді: приблизно 250 на 170 км. «Де завади» покаже, де сигнал чути найчастіше.", "We cut out only a small part. “Full images” shows the ground the satellite really captured: about 250 by 170 km. “Interference” shows where the signal is heard most often.") },
  { tab: "map", at: "maplist", t: tr("Коли супутник тут пролітав", "When the satellite passed"), d: tr("Натисніть на день, і в рамці з'явиться знімок саме за нього. Колір крапки це супутник.", "Click a day and its image appears in the frame. The dot colour shows which satellite it was.") },
  { tab: "terms", at: "terms", t: tr("Словник: усі терміни просто", "Glossary: every term in plain words"), d: tr("Тут пояснено кожне складне слово сайту. На інших сторінках такі слова підкреслено крапками: натисніть, і пояснення з'явиться поруч.", "Every difficult word on the site is explained here. On other pages these words have a dotted underline: click one and the explanation appears next to it.") },
  { tab: "images", at: "how", t: tr("Це все", "That's all"), d: tr("Захочете повторити, натисніть «Як читати».", "To see this again, press “How to read”.") },
];

export default function Tour({ onClose, onTab }) {
  const [i, setI] = useState(0);
  const [box, setBox] = useState(null);
  const card = useRef(null);
  const s = STEPS[i];
  // Крок може жити на іншій сторінці: перемикаємо її й чекаємо, доки потрібний блок з'явиться.
  const [ready, setReady] = useState(0);
  useLayoutEffect(() => {
    onTab(s.tab ?? "images");
    if (!s.at || document.querySelector(`[data-tour="${s.at}"]`)) { setReady(0); return; }
    setBox(null);
    let n = 0;
    const id = setInterval(() => { if (document.querySelector(`[data-tour="${s.at}"]`) || ++n > 60) { clearInterval(id); setReady((r) => r + 1); } }, 80);
    return () => clearInterval(id);
  }, [i]); // eslint-disable-line
  useLayoutEffect(() => {
    const el = s.at && document.querySelector(`[data-tour="${s.at}"]`);
    if (!el) { setBox(null); return; }
    const big = el.getBoundingClientRect().height > window.innerHeight * 0.55;
    el.scrollIntoView({ block: big ? "start" : "center" });
    const place = () => { const r = el.getBoundingClientRect(); setBox({ left: r.left - 6, top: r.top - 6, width: r.width + 12, height: r.height + 12 }); };
    place();
    window.addEventListener("resize", place); window.addEventListener("scroll", place, true);
    return () => { window.removeEventListener("resize", place); window.removeEventListener("scroll", place, true); };
  }, [i, ready]); // eslint-disable-line
  useEffect(() => {
    card.current?.focus();
    const k = (e) => { if (e.key === "Escape") onClose(); if (e.key === "ArrowRight" && i < STEPS.length - 1) setI(i + 1); if (e.key === "ArrowLeft" && i) setI(i - 1); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [i, onClose]);
  // Картка стає там, де не закриває підсвічене: під ним, над ним або збоку.
  const vw = document.documentElement.clientWidth, W = Math.min(400, vw - 24), CH = 250, vh = window.innerHeight;
  let pos = { left: (vw - W) / 2, top: Math.max(40, vh / 2 - CH / 2) };
  if (box) {
    const r = box.left + box.width, b = box.top + box.height;
    if (vw < 760) pos = box.top + box.height / 2 < vh / 2 && b < vh - CH ? { left: 12, top: b + 10 } : box.top > CH + 60 ? { left: 12, top: 60 } : { left: 12, bottom: 12 };
    else if (b + CH < vh) pos = { left: Math.min(Math.max(12, box.left), vw - W - 12), top: b + 12 };
    else if (box.top > CH + 20) pos = { left: Math.min(Math.max(12, box.left), vw - W - 12), bottom: vh - box.top + 12 };
    else if (r + W + 24 < vw) pos = { left: r + 12, top: Math.max(70, box.top) };
    else if (box.left > W + 24) pos = { left: box.left - W - 12, top: Math.max(70, box.top) };
    else pos = { right: 20, bottom: 20 };
  }
  return (
    <div className="tour" role="dialog" aria-modal="true" aria-labelledby="tour-t">
      {box ? <div className="spot" style={box} /> : <div className="shade" />}
      <div className="tourcard" ref={card} tabIndex={-1} style={{ width: W, ...pos }}>
        <h2 id="tour-t">{s.t}</h2>
        <p>{s.d}</p>
        <div>
          <span>{i + 1} {tr("з", "of")} {STEPS.length}</span>
          {i > 0 ? <button onClick={() => setI(i - 1)}>{tr("Назад", "Back")}</button> : <button onClick={onClose}>{tr("Пропустити", "Skip")}</button>}
          <button className="go" onClick={() => (i < STEPS.length - 1 ? setI(i + 1) : onClose())}>{i < STEPS.length - 1 ? tr("Далі", "Next") : tr("Готово", "Done")}</button>
        </div>
      </div>
    </div>
  );
}
