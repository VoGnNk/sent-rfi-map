"""Завантажує дані сайту (web/public/data: scenes.json, regions.json, images/, events/, weather/, raw/, signals/, strikes/) у датасет Hugging Face.

Токен береться зі змінної середовища HF_TOKEN (її не друкуємо). Без --go лише показує, що буде завантажено.
Структура в репозиторії збігається з web/public/data, тож базовий адрес для сайту:
    https://huggingface.co/datasets/<логін>/<репозиторій>/resolve/main/

    .venv\\Scripts\\python.exe analysis\\upload_hf.py VoGnNk/sent-rfi-data          # лише перегляд
    .venv\\Scripts\\python.exe analysis\\upload_hf.py VoGnNk/sent-rfi-data --go     # справжнє завантаження
Повторний запуск догружає лише зміни, перерване завантаження продовжується.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "web" / "public" / "data"
SKIP = "*.png"   # у папках images сайт бере лише WebP, вихідні PNG лишаються на диску (їх робить web_images.py)


def wanted(p: Path) -> bool:
    return not (p.relative_to(SRC).parts[0] == "images" and p.match(SKIP)) and p.suffix != ".tmp"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("repo", help="логін/репозиторій, наприклад VoGnNk/sent-rfi-data")
    ap.add_argument("--go", action="store_true", help="справді завантажити")
    a = ap.parse_args()
    files = [p for p in SRC.rglob("*") if p.is_file() and wanted(p)]
    size = sum(p.stat().st_size for p in files)
    print(f"Джерело: {SRC}\nФайлів: {len(files)}, обсяг {size / 1e6:.0f} МБ -> https://huggingface.co/datasets/{a.repo}")
    for d in sorted({p.relative_to(SRC).parts[0] for p in files}):
        sub = [p for p in files if p.relative_to(SRC).parts[0] == d]
        print(f"  {d:12s} {len(sub):5d} файлів {sum(p.stat().st_size for p in sub) / 1e6:7.1f} МБ")
    if not a.go:
        print("\nЦе лише перегляд. Для завантаження додай --go.")
        return
    from huggingface_hub import HfApi

    tok = os.environ.get("HF_TOKEN")
    if not tok:
        raise SystemExit("Нема змінної HF_TOKEN (відкрий новий термінал після setx).")
    api = HfApi(token=tok)
    api.create_repo(a.repo, repo_type="dataset", exist_ok=True)
    # Окремий коміт на кожну папку (images по точках): менші пачки, при збої повтор пропустить уже завантажене.
    parts = [(SRC / "images" / d.name, f"images/{d.name}") for d in sorted((SRC / "images").iterdir()) if d.is_dir()]
    parts += [(SRC / n, n) for n in ("events", "weather", "raw", "signals", "strikes") if (SRC / n).is_dir()]
    for i, (folder, dest) in enumerate(parts, 1):
        for attempt in range(4):
            try:
                api.upload_folder(repo_id=a.repo, repo_type="dataset", folder_path=str(folder), path_in_repo=dest, ignore_patterns=[SKIP] if dest.startswith("images/") else None,
                                  commit_message=f"Дані сайту: {dest}")
                break
            except Exception as e:  # noqa: BLE001
                print(f"  {dest}: спроба {attempt + 1} не вдалась ({type(e).__name__}: {str(e)[:150]})", flush=True)
                if attempt == 3:
                    raise
        print(f"[{i}/{len(parts)}] {dest} готово", flush=True)
    for f in sorted(SRC.glob("*.json")):   # scenes.json, regions.json
        api.upload_file(repo_id=a.repo, repo_type="dataset", path_or_fileobj=str(f), path_in_repo=f.name, commit_message=f"Дані сайту: {f.name}")
        print(f"{f.name} готово", flush=True)
    print(f"\nГотово. Базовий адрес: https://huggingface.co/datasets/{a.repo}/resolve/main/")


if __name__ == "__main__":
    main()
