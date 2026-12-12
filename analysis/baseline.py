"""Мінімальний бейзлайн: чи є перешкода зовнішньою, чи це власний шум/артефакт супутника.

Працює на вже збережених сітках data/grids/*.npz (надлишок шумового дна, дБ, по групах рядків × блоках дальності)
і футпринтах сцен. Нічого не качає. Запуск:  .venv\\Scripts\\python.exe analysis\\baseline.py
Результат: друк у консоль + data/analysis/baseline.json та карти PNG.
"""
from __future__ import annotations

import json
import sys
from collections import deque
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe.scenegeo import GRIDS, IMAGES, HEAD, load_scene, geolocate  # noqa: E402

OUT = ROOT / "data" / "analysis"
CELL = 0.2  # градуси, розмір комірки карти
WIN = 12.0  # обрізаємо викиди, дБ


def r2(y, pred):
    return 1 - np.nansum((y - pred) ** 2) / np.nansum((y - np.nanmean(y)) ** 2)


def components(mask):
    """Зв'язні області (4-сусідство) у бінарній масці; повертає список (az_extent, rg_extent, n_cells, cells)."""
    seen = np.zeros_like(mask, bool)
    out = []
    n_az, n_rg = mask.shape
    for i, j in zip(*np.nonzero(mask)):
        if seen[i, j]:
            continue
        q = deque([(i, j)])
        seen[i, j] = True
        cells = []
        while q:
            x, y = q.popleft()
            cells.append((x, y))
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < n_az and 0 <= ny < n_rg and mask[nx, ny] and not seen[nx, ny]:
                    seen[nx, ny] = True
                    q.append((nx, ny))
        c = np.array(cells)
        out.append((int(np.ptp(c[:, 0]) + 1), int(np.ptp(c[:, 1]) + 1), len(cells), c))
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    scenes = []
    for p in sorted(GRIDS.glob("*.npz")):
        sc = load_scene(p)
        if sc is None:
            continue
        g = geolocate(sc)
        if g is None:
            continue
        sc["lon"], sc["lat"] = g
        scenes.append(sc)
    print(f"Сцен із геометрією: {len(scenes)} з {len(list(GRIDS.glob('*.npz')))}")
    groups = {}
    for s in scenes:
        groups.setdefault((s["sat"], s["dir"]), []).append(s)
    print("Групи (супутник, напрям): " + ", ".join(f"{k[0]}/{k[1]} {len(v)}" for k, v in sorted(groups.items())))

    # 1. «Відбиток» приладу: медіанний профіль по дальності для кожної групи.
    fp = {}
    for k, lst in groups.items():
        allex = np.concatenate([np.clip(s["ex"], -WIN, WIN) for s in lst], 0)
        fp[k] = np.nanmedian(allex, 0)
    print("\n1. Медіанний надлишок по 24 блоках дальності (дБ), по групах:")
    for k, v in sorted(fp.items()):
        print(f"   {k[0]}/{k[1]}  min {v.min():+.2f}  max {v.max():+.2f}  розмах {np.ptp(v):.2f}")

    # Таблиця комірок: геокомірка, блок дальності, група, надлишок. Навчання/перевірка за парністю сцен.
    rows = []
    for si, s in enumerate(scenes):
        ex = np.clip(s["ex"], -WIN, WIN)
        n_az, n_rg = ex.shape
        gi = (np.floor(s["lat"] / CELL).astype(int) * 100000 + np.floor(s["lon"] / CELL).astype(int))
        rows.append((np.full(ex.size, si), gi.ravel(), np.tile(np.arange(n_rg), n_az), ex.ravel()))
    sid = np.concatenate([r[0] for r in rows])
    geo = np.concatenate([r[1] for r in rows])
    rg = np.concatenate([r[2] for r in rows])
    y = np.concatenate([r[3] for r in rows])
    keep = np.isfinite(y)
    sid, geo, rg, y = sid[keep], geo[keep], rg[keep], y[keep]
    sat = np.array([s["sat"] for s in scenes])[sid]
    dire = np.array([s["dir"] for s in scenes])[sid]
    grp = np.array([f"{a}/{b}" for a, b in zip(sat, dire)])
    train = (sid % 2 == 0)
    test = ~train

    def group_mean_pred(keys_train, keys_test):
        """Середнє за ключем на train, застосоване до test (NaN, якщо ключа нема)."""
        uk, inv = np.unique(keys_train, return_inverse=True)
        means = np.bincount(inv, weights=y[train]) / np.bincount(inv)
        idx = np.searchsorted(uk, keys_test)
        idx = np.clip(idx, 0, len(uk) - 1)
        ok = uk[idx] == keys_test
        pred = np.where(ok, means[idx], np.nan)
        return pred, ok

    gkey = np.array([hash(g) for g in grp])  # числовий ключ групи
    key_inst = (gkey % 1000003) * 100 + rg
    pred_i, ok_i = group_mean_pred(key_inst[train], key_inst[test])
    pred_g, ok_g = group_mean_pred(geo[train], geo[test])
    yt = y[test]
    both = ok_i & ok_g
    print("\n2. Що пояснює надлишок? (R² на сценах, які моделі не бачили; перевірка за парністю сцен)")
    print(f"   лише «прилад» (група × блок дальності): {r2(yt[both], pred_i[both]):+.3f}")
    print(f"   лише «географія» (комірка {CELL}°):      {r2(yt[both], pred_g[both]):+.3f}")
    resid_train = y[train] - np.where(np.isfinite(group_mean_pred(key_inst[train], key_inst[train])[0]),
                                      group_mean_pred(key_inst[train], key_inst[train])[0], 0)
    uk, inv = np.unique(geo[train], return_inverse=True)
    gmeans = np.bincount(inv, weights=resid_train) / np.bincount(inv)
    idx = np.clip(np.searchsorted(uk, geo[test]), 0, len(uk) - 1)
    okg2 = uk[idx] == geo[test]
    comb = np.where(okg2, gmeans[idx], 0) + np.where(ok_i, pred_i, 0)
    m = ok_i & okg2
    print(f"   прилад + географія (на залишку):          {r2(yt[m], comb[m]):+.3f}")

    # 3. Перехресна перевірка між супутниками: карта, побудована на одному, пояснює інший?
    print("\n3. Карта географії з одного супутника → пояснення надлишку іншого (R² лише на спільних комірках, ≥20 вимірів):")
    sats = sorted(set(sat))
    cross = {}
    for a in sats:
        for b in sats:
            if a == b:
                continue
            ma = sat == a
            mb = sat == b
            ua, ia = np.unique(geo[ma], return_inverse=True)
            cnt_a = np.bincount(ia)
            mean_a = np.bincount(ia, weights=y[ma]) / cnt_a
            idx = np.clip(np.searchsorted(ua, geo[mb]), 0, len(ua) - 1)
            ok = (ua[idx] == geo[mb]) & (cnt_a[idx] >= 20)
            if ok.sum() < 1000:
                continue
            v = r2(y[mb][ok], mean_a[idx][ok])
            corr = np.corrcoef(y[mb][ok], mean_a[idx][ok])[0, 1]
            cross[f"{a}->{b}"] = {"r2": float(v), "corr": float(corr), "cells": int(ok.sum())}
            print(f"   {a} → {b}: R² {v:+.3f}, кореляція {corr:+.3f}  ({ok.sum()} комірок)")

    # 4. Форма: зв'язні області >3 дБ.
    print("\n4. Форма областей надлишку (>3 дБ): «смуга» = ≥16 з 24 блоків дальності, «пляма» = решта")
    shape_stats = {"stripe": 0, "blob": 0, "az_extent_km": [], "scenes_with_stripe": 0}
    per_scene = []
    for s in scenes:
        ex = np.clip(s["ex"], -WIN, WIN)
        comps = components(ex > 3)
        comps = [c for c in comps if c[2] >= 4]
        stripes = [c for c in comps if c[1] >= 16]
        shape_stats["stripe"] += len(stripes)
        shape_stats["blob"] += len(comps) - len(stripes)
        for c in stripes:
            shape_stats["az_extent_km"].append(c[0] * 8 * 0.0141)  # 8 рядків × ~14 м
        per_scene.append({"id": s["id"], "sat": s["sat"], "dir": s["dir"], "start": s["start"][:10],
                          "stripes": len(stripes), "blobs": len(comps) - len(stripes), "mean": float(np.nanmean(ex))})
        if stripes:
            shape_stats["scenes_with_stripe"] += 1
    ae = np.array(shape_stats["az_extent_km"]) if shape_stats["az_extent_km"] else np.array([0.0])
    print(f"   смуг: {shape_stats['stripe']}, плям: {shape_stats['blob']}, сцен зі смугами: {shape_stats['scenes_with_stripe']} з {len(scenes)}")
    print(f"   довжина смуги вздовж треку, км: медіана {np.median(ae):.1f}, 90-й перцентиль {np.percentile(ae, 90):.1f}")
    by_sat = {}
    for p in per_scene:
        d = by_sat.setdefault(p["sat"], [0, 0])
        d[0] += 1
        d[1] += p["stripes"] > 0
    print("   частка сцен зі смугами за супутником: " + ", ".join(f"{k} {100 * v[1] / v[0]:.0f}% ({v[1]}/{v[0]})" for k, v in sorted(by_sat.items())))

    # 5. Позиція джерела: вздовж треку смуга дає ЛІНІЮ (напрям поперек треку), а не точку.
    # Голосуємо лініями з різних проходів у карту; перетин ліній різних орбіт = кандидат на джерело.
    print("\n5. Кандидати на позицію джерела (перетин ліній зі смуг різних проходів, комірка 0.1°)")
    cell = 0.1
    votes = {}
    npass = {}
    for s in scenes:
        ex = np.clip(s["ex"], -WIN, WIN)
        prof = np.nanmean(ex, 1)
        hot = np.nonzero(prof > 3)[0]
        if not len(hot):
            continue
        key = s["id"]
        seen_cells = set()
        for i in hot:
            for la, lo in zip(s["lat"][i], s["lon"][i]):
                seen_cells.add((int(np.floor(la / cell)), int(np.floor(lo / cell))))
        for c in seen_cells:
            votes[c] = votes.get(c, 0) + 1
    # покриття: у скількох сценах комірка взагалі була в смузі зйомки
    cover = {}
    for s in scenes:
        cs = set(zip(np.floor(s["lat"] / cell).astype(int).ravel().tolist(), np.floor(s["lon"] / cell).astype(int).ravel().tolist()))
        for c in cs:
            cover[c] = cover.get(c, 0) + 1
    ranked = sorted(((votes[c] / cover[c], votes[c], cover[c], c) for c in votes if cover[c] >= 30), reverse=True)[:10]
    for frac, v, n, (la, lo) in ranked:
        print(f"   {(la + .5) * cell:.2f}N {(lo + .5) * cell:.2f}E: у {v} з {n} сцен ({100 * frac:.0f}%)")

    # 6. Епізодична когерентність: відхилення від «статичної» карти комірки мають збігатися на сценах,
    # знятих у близькі дні (особливо різними супутниками). Поверхня (море/суша) статична, прилад не знає географії.
    print("\n6. Когерентність відхилень від статичної карти між сценами (Пірсон по спільних комірках, ≥15 комірок)")
    uk, inv = np.unique(geo, return_inverse=True)
    static = np.bincount(inv, weights=y) / np.bincount(inv)
    dev = y - static[inv]
    comb = sid.astype(np.int64) * 10**9 + geo
    uc, ic = np.unique(comb, return_inverse=True)
    cmean = np.bincount(ic, weights=dev) / np.bincount(ic)
    csid = uc // 10**9
    cgeo = uc % 10**9
    bounds = np.searchsorted(csid, np.arange(len(scenes) + 1))
    days = np.array([np.datetime64(s["start"][:10]).astype(int) for s in scenes])
    buckets = [("0-1 дн", 0, 1), ("2-4 дн", 2, 4), ("5-13 дн", 5, 13), ("14-60 дн", 14, 60), (">60 дн", 61, 10**6)]
    acc = {(b[0], same): [] for b in buckets for same in (True, False)}
    for i in range(len(scenes)):
        gi, di = cgeo[bounds[i]:bounds[i + 1]], cmean[bounds[i]:bounds[i + 1]]
        for j in range(i + 1, len(scenes)):
            gap = abs(int(days[i] - days[j]))
            b = next(b for b in buckets if b[1] <= gap <= b[2])
            gj, dj = cgeo[bounds[j]:bounds[j + 1]], cmean[bounds[j]:bounds[j + 1]]
            common, ai, bj = np.intersect1d(gi, gj, assume_unique=True, return_indices=True)
            if len(common) < 15:
                continue
            x1, x2 = di[ai], dj[bj]
            if x1.std() < 1e-6 or x2.std() < 1e-6:
                continue
            acc[(b[0], scenes[i]["sat"] == scenes[j]["sat"])].append(np.corrcoef(x1, x2)[0, 1])
    coh = {}
    for (name, same), vals in acc.items():
        if vals:
            coh[f"{name}|{'той самий' if same else 'різні'} супутник"] = {"n_pairs": len(vals), "mean_corr": float(np.mean(vals)),
                                                                          "median_corr": float(np.median(vals))}
            print(f"   {name:9s} {'той самий' if same else 'різні    '} супутник: пар {len(vals):6d}, середня кореляція {np.mean(vals):+.3f}, медіана {np.median(vals):+.3f}")

    # 7. Те саме, але «статику» віднімаємо ПО КОЖНОМУ ТРЕКУ (супутник + відносна орбіта): так прибирається все, що
    # повторюється при тій самій геометрії зйомки (поверхня, кут падіння, апаратний візерунок). Лишається епізодичне.
    # Порівнюємо лише сцени РІЗНИХ треків.
    print("\n7. Когерентність епізодичного після віднімання статики по треку (лише різні треки)")

    def track(s):
        orb = int(s["id"].split("_")[6])
        return f"{s['sat']}:{orb % 175}"

    tracks = np.array([track(s) for s in scenes])
    tid = np.unique(tracks, return_inverse=True)[1][sid].astype(np.int64)
    tcomb = tid * 10**9 + geo
    ut, it_ = np.unique(tcomb, return_inverse=True)
    tcnt = np.bincount(it_)
    tmean = np.bincount(it_, weights=y) / tcnt
    dev2 = np.where(tcnt[it_] >= 4, y - tmean[it_], np.nan)
    okd = np.isfinite(dev2)
    comb2 = sid[okd].astype(np.int64) * 10**9 + geo[okd]
    uc2, ic2 = np.unique(comb2, return_inverse=True)
    cmean2 = np.bincount(ic2, weights=dev2[okd]) / np.bincount(ic2)
    csid2, cgeo2 = uc2 // 10**9, uc2 % 10**9
    bounds2 = np.searchsorted(csid2, np.arange(len(scenes) + 1))
    acc2 = {(b[0], same): [] for b in buckets for same in (True, False)}
    for i in range(len(scenes)):
        gi, di = cgeo2[bounds2[i]:bounds2[i + 1]], cmean2[bounds2[i]:bounds2[i + 1]]
        if len(gi) < 15:
            continue
        for j in range(i + 1, len(scenes)):
            if tracks[i] == tracks[j]:
                continue
            gap = abs(int(days[i] - days[j]))
            b = next(b for b in buckets if b[1] <= gap <= b[2])
            gj, dj = cgeo2[bounds2[j]:bounds2[j + 1]], cmean2[bounds2[j]:bounds2[j + 1]]
            common, ai, bj = np.intersect1d(gi, gj, assume_unique=True, return_indices=True)
            if len(common) < 15:
                continue
            x1, x2 = di[ai], dj[bj]
            if x1.std() < 1e-6 or x2.std() < 1e-6:
                continue
            acc2[(b[0], scenes[i]["sat"] == scenes[j]["sat"])].append(np.corrcoef(x1, x2)[0, 1])
    coh2 = {}
    for (name, same), vals in acc2.items():
        if vals:
            coh2[f"{name}|{'той самий' if same else 'різні'} супутник"] = {"n_pairs": len(vals), "mean_corr": float(np.mean(vals))}
            print(f"   {name:9s} {'той самий' if same else 'різні    '} супутник: пар {len(vals):6d}, середня кореляція {np.mean(vals):+.3f}, медіана {np.median(vals):+.3f}")
    print(f"   треків: {len(set(tracks))}, сцен на трек у середньому {len(scenes) / len(set(tracks)):.1f}")

    result = {"coherence": coh, "coherence_track_static": coh2, "scenes": len(scenes), "fingerprints": {f"{k[0]}/{k[1]}": v.round(2).tolist() for k, v in fp.items()},
              "cross_satellite": cross, "shape": {k: v for k, v in shape_stats.items() if k != "az_extent_km"},
              "per_scene": per_scene}
    (OUT / "baseline.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    print(f"\nЗаписано {OUT / 'baseline.json'}")


if __name__ == "__main__":
    main()
