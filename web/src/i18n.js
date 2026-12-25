// Дві мови: tr("українською", "in English"). Мова одна на все завантаження сторінки, перемикач перезавантажує її з ?lang=.
function detect() {
  try {
    const q = new URLSearchParams(window.location.search).get("lang");
    if (q === "uk" || q === "en") { localStorage.setItem("lang", q); return q; }
    return localStorage.getItem("lang") === "en" ? "en" : "uk";
  } catch { return "uk"; }
}
export const LANG = detect();
export const EN = LANG === "en";
export const tr = (uk, en) => (EN ? en : uk);
export const BRAND = tr("Смуга", "Smuha");
export const TAGLINE = tr("радіозавади з орбіти", "radio interference from orbit");
document.documentElement.lang = LANG;
document.title = `${BRAND}: ${TAGLINE}`;

export function switchLang() {
  const u = new URL(window.location.href);
  u.searchParams.set("lang", EN ? "uk" : "en");
  window.location.assign(u);
}

const PLACES = {
  kerch_bridge: "Crimean Bridge (Kerch Strait)", sevastopol: "Sevastopol", belbek: "Belbek (airfield, Crimea)", saky: "Saky (airfield, Crimea)", dzhankoi: "Dzhankoi (Crimea)",
  feodosia: "Feodosia (Crimea)", melitopol: "Melitopol", berdiansk: "Berdiansk", mariupol: "Mariupol", donetsk: "Donetsk", luhansk: "Luhansk", rostov: "Rostov-on-Don",
  primorsko_akhtarsk: "Primorsko-Akhtarsk (airfield)", morozovsk: "Morozovsk (airfield)", novorossiysk: "Novorossiysk", tuapse: "Tuapse (refinery, port)", volgograd: "Volgograd",
  engels: "Engels (airfield)", belgorod: "Belgorod", kursk: "Kursk", moscow: "Moscow",
};
export const placeName = (id, name) => (EN && PLACES[id]) || name;

const STRIKES = {
  "міст: удар підтверджений": "Bridge: strike confirmed",
  "міст: удар підтверджений (СБУ)": "Bridge: strike confirmed (Security Service of Ukraine)",
  "міст: удар підтверджений (ISW)": "Bridge: strike confirmed (ISW)",
  "міст: удар підтверджений (Генштаб)": "Bridge: strike confirmed (Ukrainian General Staff)",
  "міст: удар по залізничній частині": "Bridge: strike on the railway section",
  "атака в районі, міст перекрито": "Attack in the area, bridge closed",
  "атака в районі, міст перекрито (одне видання)": "Attack in the area, bridge closed (one outlet)",
  "атака в районі, міст перекрито, влучання в міст нема": "Attack in the area, bridge closed, bridge not hit",
  "атака в районі, удар по мосту не підтверджений": "Attack in the area, strike on the bridge not confirmed",
  "атака в районі (лише моніторингові канали)": "Attack in the area (monitoring channels only)",
  "атака в районі: нафтотермінал у Керчі та порт Кавказ (Генштаб)": "Attack in the area: oil terminal in Kerch and Port Kavkaz (Ukrainian General Staff)",
};
export const strikeKind = (k) => (EN ? STRIKES[k] ?? "Attack in the area" : k[0].toUpperCase() + k.slice(1));
