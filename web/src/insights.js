// Допоміжні розрахунки для сторінки «Знімки»: статистика, рівні, словесні висновки.

export const SAT_COLOR = { S1A: "#2060c0", S1C: "#2e8b57", S1D: "#8a3ab9", S1B: "#888" };

export const mean = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : null);

export function stdev(a) {
  if (a.length < 2) return null;
  const m = mean(a);
  return Math.sqrt(a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length - 1));
}

export const fmt = (v, d = 1) => (v === null || v === undefined || Number.isNaN(v) ? "н/д" : v.toFixed(d));
export const pct = (v) => (v === null || v === undefined ? "н/д" : `${(v * 100).toFixed(0)}%`);
export const day = (it) => it.start.slice(0, 10);

// Частка значень строго менших за v (0..1).
export function rank(values, v) {
  if (!values.length) return null;
  return values.filter((x) => x < v).length / values.length;
}

// Умовні рівні (НЕ калібровані): орієнтир за спокійними й сильними знімками, які ми бачили.
// Для детектора по стеку (перевищення над найчистішим рівнем) шкала інша: спокійні знімки дають 0–1 дБ, «серед» 4–6, сильні 8 і більше.
export function level(v, stack = false) {
  if (v === null || v === undefined) return { name: "н/д", cls: "na" };
  const [a, b, c] = stack ? [1.5, 4, 8] : [1.5, 3, 4.5];
  if (v < a) return { name: "спокійно", cls: "ok" };
  if (v < b) return { name: "помірно", cls: "mid" };
  if (v < c) return { name: "підвищено", cls: "high" };
  return { name: "сильно", cls: "crit" };
}

export function addDays(iso, n) {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

// Знімки в ±days від події: до, після, і той самий проміжок роком раніше.
export function eventStats(items, ev, days) {
  const val = (i) => i.window.mean_excess;
  const ok = (a) => a.filter((i) => val(i) !== null && val(i) !== undefined);
  const between = (a, b) => ok(items.filter((i) => day(i) >= a && day(i) <= b));
  const prevEv = `${Number(ev.slice(0, 4)) - 1}${ev.slice(4)}`;
  const mk = (arr) => {
    const v = arr.map(val);
    return {
      n: arr.length, mean: mean(v), sd: stdev(v),
      min: v.length ? Math.min(...v) : null, max: v.length ? Math.max(...v) : null,
      f3: mean(arr.map((i) => i.window.frac3 ?? 0)),
      sats: [...new Set(arr.map((i) => i.sat))],
    };
  };
  return {
    ev, days,
    before: mk(between(addDays(ev, -days), addDays(ev, -1))),
    after: mk(between(addDays(ev, 1), addDays(ev, days))),
    prev: mk(between(addDays(prevEv, -days), addDays(prevEv, days))),
  };
}

export function eventVerdict(st) {
  const { before: b, after: a, prev: p } = st;
  const out = [];
  if (b.n < 2 || a.n < 2) {
    out.push(`Замало знімків для висновку (до: ${b.n}, після: ${a.n}). Збільш проміжок порівняння.`);
  } else {
    const d = a.mean - b.mean;
    const spread = Math.max(b.sd ?? 0, 0.5);
    const sign = d >= 0 ? "+" : "−";
    if (Math.abs(d) < spread) {
      out.push(
        `Різниця «після» мінус «до» ${sign}${fmt(Math.abs(d))} дБ менша за звичайний розкид до вибраної дати (±${fmt(spread)} дБ): ` +
          "помітної різниці немає."
      );
    } else if (d > 0) {
      out.push(
        `Після вибраної дати вище на ${fmt(d)} дБ, це більше за розкид до неї (±${fmt(spread)} дБ). Різниця є, але причину вона не пояснює: ` +
          "перевір, чи не було схожих підйомів в інші дати (див. графік)."
      );
    } else {
      out.push(`Після вибраної дати нижче на ${fmt(-d)} дБ, більше за звичайний розкид до неї (±${fmt(spread)} дБ).`);
    }
  }
  if (p.n >= 2 && b.n >= 2) {
    const dp = b.mean - p.mean;
    out.push(
      `Для порівняння: роком раніше в той самий проміжок було ${fmt(p.mean)} дБ, тобто перед вибраною датою ${
        Math.abs(dp) < 0.5 ? "приблизно стільки ж" : dp > 0 ? `на ${fmt(dp)} дБ більше` : `на ${fmt(-dp)} дБ менше`
      }.`
    );
  }
  if (b.sats.length && a.sats.length && b.sats.join() !== a.sats.join()) {
    out.push("Увага: до і після знімали різні набори супутників, а власний шум S1A/S1C/S1D трохи різниться.");
  }
  return out;
}

// Висновок для одного знімка: людською мовою, з порівнянням з іншими знімками цієї ж точки.
export function verdict(item, items) {
  const v = item.window.mean_excess;
  if (v === null || v === undefined) return ["У цьому вікні замало даних для висновку."];
  const all = items.map((i) => i.window.mean_excess).filter((x) => x !== null && x !== undefined);
  const r = rank(all, v);
  const lv = level(v, item.detector === "stack");
  const out = [
    `Рівень завад біля точки: ${lv.name} (${fmt(v)} дБ). Це більше, ніж на ${pct(r)} знімків цієї точки (усього ${all.length}).`,
  ];
  const s = item.scene.mean_excess;
  if (s !== null && s !== undefined && s > 0.3) {
    const k = v / s;
    if (k > 1.6) {
      out.push(`Біля точки сильніше, ніж у середньому по всій сцені (у ${fmt(k)} раза): можливе локальне джерело або зона посиленого випромінювання.`);
    } else if (k < 0.6) {
      out.push("Біля точки слабше, ніж у середньому по сцені: завада у цьому знімку є, але в інших його частинах.");
    } else {
      out.push("Приблизно так само по всій сцені: схоже на широку заваду чи ефект усього знімка, а не на локальне джерело біля точки.");
    }
  }
  if (item.esa && item.esa.n_noise > 0 && item.esa.ratio_max !== null && item.esa.ratio_max !== undefined) {
    const rs = items.map((i) => i.esa?.ratio_max).filter((x) => x !== null && x !== undefined);
    if (rs.length >= 5) {
      const rr = rank(rs, item.esa.ratio_max);
      let tail = ".";
      if (rr > 0.7 && r > 0.7) tail = ", тобто звіт ESA підтверджує наш висновок.";
      else if (rr < 0.4 && r > 0.7) tail = ", тобто звіт ESA наш висновок не підтверджує (можливі інші причини смуг).";
      out.push(`Власний звіт ESA: його показник вищий, ніж на ${pct(rr)} знімків цієї точки${tail}`);
    }
  }
  out.push("Це спостереження, а не доказ РЕБ: за знімком не можна встановити, чиє це випромінювання і що це за джерело.");
  return out;
}
