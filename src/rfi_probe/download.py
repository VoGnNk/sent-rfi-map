"""Завантаження ЛИШЕ RFI-анотацій із продукту (а не гігабайтного архіву).

УВАГА (не перевірено на живому API): документація CDSE описує лише ЛІСТИНГ вузлів
(.../Nodes). Завантаження окремого файлу через .../Nodes(<файл>)/$value там не
задокументоване; код припускає, що воно працює. Якщо ні, fetch завершиться чіткою
помилкою, а повний архів завантажувати треба вручну.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict
from pathlib import Path

import requests

from .catalogue import NAME_RE, Product
from .config import DOWNLOAD_URL, MAX_RFI_FILE_BYTES
from .http import safe_get

# Дозволяємо лише прості XML-імена файлів (без шляхів і спецсимволів).
FILENAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,200}\.xml$")


def safe_filename(name: str) -> str:
    if not FILENAME_RE.match(name) or ".." in name:
        raise ValueError("Небезпечна назва файлу від сервера, пропускаю")
    return name


def _safe_dest(raw_dir: Path, product_name: str, filename: str) -> Path:
    if not NAME_RE.match(product_name):
        raise ValueError("Небезпечна назва продукту")
    dest = (raw_dir / product_name / safe_filename(filename)).resolve()
    if raw_dir.resolve() not in dest.parents:
        raise ValueError("Спроба запису поза каталогом даних")
    return dest


def _root_node(product: Product) -> str:
    return product.name if product.name.endswith(".SAFE") else product.name + ".SAFE"


def _nodes_url(product: Product, path: list[str]) -> str:
    for part in path:
        if not NAME_RE.match(part):
            raise ValueError("Небезпечний вузол шляху")
    chain = "".join(f"/Nodes({p})" for p in path)
    return f"{DOWNLOAD_URL}/Products({product.id}){chain}"


def list_rfi_files(session: requests.Session, token: str, product: Product) -> list[str]:
    url = _nodes_url(product, [_root_node(product), "annotation", "rfi"]) + "/Nodes"
    payload = safe_get(session, url, token=token).json()
    names = [n.get("Name", "") for n in payload.get("result", [])]
    return [n for n in names if FILENAME_RE.match(n)]


def fetch_rfi_files(
    session: requests.Session, token: str, product: Product, raw_dir: Path
) -> list[Path]:
    saved: list[Path] = []
    for fname in list_rfi_files(session, token, product):
        dest = _safe_dest(raw_dir, product.name, fname)
        if dest.exists():
            saved.append(dest)
            continue
        url = _nodes_url(product, [_root_node(product), "annotation", "rfi", fname]) + "/$value"
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        total = 0
        with safe_get(session, url, token=token, stream=True) as resp, open(tmp, "wb") as fh:
            for chunk in resp.iter_content(chunk_size=65536):
                total += len(chunk)
                if total > MAX_RFI_FILE_BYTES:
                    fh.close()
                    tmp.unlink(missing_ok=True)
                    raise RuntimeError("Файл перевищує ліміт розміру, перервано")
                fh.write(chunk)
        os.replace(tmp, dest)
        saved.append(dest)
    if saved:
        meta = dest_meta_path(raw_dir, product.name)
        meta.write_text(json.dumps(asdict(product), ensure_ascii=False, indent=2), encoding="utf-8")
    return saved


def dest_meta_path(raw_dir: Path, product_name: str) -> Path:
    if not NAME_RE.match(product_name):
        raise ValueError("Небезпечна назва продукту")
    return raw_dir / product_name / "product.json"
