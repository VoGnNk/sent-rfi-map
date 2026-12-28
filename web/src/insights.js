// Розрахунки й формулювання для сторінок сайту.
import { EN, tr } from "./i18n.js";

export const SAT_COLOR = { S1A: "#1f6fd1", S1C: "#1b8a5a", S1D: "#9440c4" };
export const KINDS = {
  noise: { name: tr("Суцільний шум", "Broadband noise"), color: "#2a78d6" },
  sweep: { name: tr("Бігуча частота", "Sweeping frequency"), color: "#e08a00" },
  cw: { name: tr("Стала частота", "Steady frequency"), color: "#8a3ab9" },
  pulse: { name: tr("Радарний імпульс", "Radar pulse"), color: "#14966b" },
};
export const KIND_KEYS = Object.keys(KINDS);

export const mean = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : null);
export function stdev(a) {
  if (a.length < 2) return null;
  const m = mean(a);
  return Math.sqrt(a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length - 1));
}
const nil = (v) => v === null || v === undefined || Number.isNaN(v);
export const fmt = (v, d = 1) => (nil(v) ? tr("немає", "n/a") : v.toFixed(d).replace(".", tr(",", ".")).replace("-", "−"));
export const pct = (v, d) => {
  if (nil(v)) return tr("немає", "n/a");
  const p = v * 100;
  return `${fmt(p, d ?? (p > 0 && p < 9.95 ? 1 : 0))}%`;
};
export const day = (it) => it.start.slice(0, 10);
const MON = EN ? ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"] : ["січня", "лютого", "березня", "квітня", "травня", "червня", "липня", "серпня", "вересня", "жовтня", "листопада", "грудня"];
export const nice = (iso, year = true) => `${+iso.slice(8, 10)} ${MON[+iso.slice(5, 7) - 1]}${year ? ` ${iso.slice(0, 4)}` : ""}`;
export const month = (ym) => `${MON[+ym.slice(5, 7) - 1]} ${ym.slice(0, 4)}`;
export const plural = (n, one, few, many) => {
  const a = n % 10, b = n % 100;
  return a === 1 && b !== 11 ? one : a >= 2 && a <= 4 && (b < 12 || b > 14) ? few : many;
};
const count = (n, uk, one, many) => `${n} ${EN ? (n === 1 ? one : many) : plural(n, ...uk)}`;
export const shots = (n) => count(n, ["знімок", "знімки", "знімків"], "image", "images");
export const passes = (n) => count(n, ["проліт", "прольоти", "прольотів"], "pass", "passes");
export const daysN = (n) => count(n, ["день", "дні", "днів"], "day", "days");
// Час знімка за Києвом/Кримом зручніше, ніж UTC; показуємо UTC, бо так підписані дані ESA.
export const hhmm = (it) => it.start.slice(11, 16);

export function rank(values, v) {
  return values.length ? values.filter((x) => x < v).length / values.length : null;
}
// Умовні рівні: орієнтир, не калібрована шкала.
export function level(v) {
  if (nil(v)) return { name: tr("немає даних", "no data"), cls: "na" };
  if (v < 1.5) return { name: tr("Спокійно", "Calm"), cls: "l0" };
  if (v < 3) return { name: tr("Помірно", "Moderate"), cls: "l1" };
  if (v < 4.5) return { name: tr("Підвищено", "Elevated"), cls: "l2" };
  return { name: tr("Сильно", "Strong"), cls: "l3" };
}
export const times = (db) => {
  const x = 10 ** (db / 10);
  if (EN) return `${fmt(x, x < 9.95 ? 1 : 0)} times`;
  return x < 9.95 ? `${fmt(x)} раза` : `${fmt(x, 0)} ${plural(Math.round(x), "раз", "рази", "разів")}`;
};

export function addDays(iso, n) {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}
// Удар поруч зі знімком: від 12 годин до півночі UTC ночі удару до 36 годин після (так само, як у перевірці в export_site.py).
export function strikeNear(item, strikes) {
  const t = Date.parse(item.start);
  return (strikes ?? []).map((s) => ({ ...s, h: (t - Date.parse(`${s.night}T00:00:00Z`)) / 36e5 }))
    .filter((s) => s.h >= -12 && s.h <= 36).sort((a, b) => Math.abs(a.h) - Math.abs(b.h))[0] ?? null;
}

export function eventStats(items, ev, days) {
  const val = (i) => i.window.mean_excess;
  const between = (a, b) => items.filter((i) => !nil(val(i)) && day(i) >= a && day(i) <= b);
  const prevEv = `${Number(ev.slice(0, 4)) - 1}${ev.slice(4)}`;
  const mk = (arr) => {
    const v = arr.map(val);
    return { n: v.length, mean: mean(v), sd: stdev(v), min: v.length ? Math.min(...v) : null, max: v.length ? Math.max(...v) : null, sats: [...new Set(arr.map((i) => i.sat))] };
  };
  return { before: mk(between(addDays(ev, -days), addDays(ev, -1))), after: mk(between(addDays(ev, 1), addDays(ev, days))), prev: mk(between(addDays(prevEv, -days), addDays(prevEv, days))) };
}
export function eventVerdict({ before: b, after: a }) {
  if (b.n < 2 || a.n < 2) return tr(`Замало знімків для висновку: до дати ${b.n}, після ${a.n}. Виберіть довший проміжок.`, `Too few images to conclude anything: ${b.n} before the date, ${a.n} after. Choose a longer period.`);
  const d = a.mean - b.mean, spread = Math.max(b.sd ?? 0, 0.5);
  const sats = b.sats.slice().sort().join() !== a.sats.slice().sort().join() ? tr(" Знімали різні супутники, тож частина різниці може бути від них.", " Different satellites took these images, so part of the difference may come from them.") : "";
  if (Math.abs(d) < spread) return tr(`Помітної зміни немає: різниця ${fmt(Math.abs(d))} дБ менша за звичайні коливання (±${fmt(spread)} дБ).`, `No clear change: the ${fmt(Math.abs(d))} dB difference is smaller than the usual variation (±${fmt(spread)} dB).`) + sats;
  return tr(`Після дати ${d > 0 ? "вище" : "нижче"} на ${fmt(Math.abs(d))} дБ, це більше за звичайні коливання (±${fmt(spread)} дБ). Причини це не пояснює.`, `After the date the level is ${fmt(Math.abs(d))} dB ${d > 0 ? "higher" : "lower"}, more than the usual variation (±${fmt(spread)} dB). This does not explain why.`) + sats;
}
