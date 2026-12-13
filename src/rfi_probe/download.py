"""Завантаження ОДНОГО tiff-знімка поляризації (≈0.8 ГБ) із продукту Sentinel-1 GRD, а не всього архіву.

Перевірено на живому API: перегляд вузлів .../Nodes та завантаження файлу .../Nodes(<файл>)/$value працюють.
Усе, що приходить від сервера (імена файлів, Id), проходить регулярні вирази; запис лише під каталог даних.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict
from pathlib import Path

import requests

from .catalogue import NAME_RE, Product
from .config import DOWNLOAD_URL
from .http import safe_get

TIFF_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,200}\.tiff?$")
MAX_IMAGE_BYTES = 4 * 1024**3  # жорсткий ліміт на один знімок (GRDH VV ≈ 1 ГБ)


def safe_tiff_name(name: str) -> str:
    if not TIFF_RE.match(name) or ".." in name:
        raise ValueError("Небезпечна назва файлу від сервера")
    return name


def safe_image_dest(img_dir: Path, product_name: str, filename: str) -> Path:
    if not NAME_RE.match(product_name):
        raise ValueError("Небезпечна назва продукту")
    dest = (img_dir / product_name / safe_tiff_name(filename)).resolve()
    if img_dir.resolve() not in dest.parents:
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


def list_measurement(session: requests.Session, token: str | None, product: Product,
                     pol: str = "vv") -> tuple[str, int] | None:
    """(ім'я tiff, розмір у байтах) для потрібної поляризації або None."""
    url = _nodes_url(product, [_root_node(product), "measurement"]) + "/Nodes"
    payload = safe_get(session, url, token=token).json()
    marker = f"-{pol.lower()}-"
    for n in payload.get("result", []):
        name = n.get("Name", "")
        if TIFF_RE.match(name) and marker in name.lower():
            return name, int(n.get("ContentLength", 0))
    return None


def dest_meta_path(img_dir: Path, product_name: str) -> Path:
    if not NAME_RE.match(product_name):
        raise ValueError("Небезпечна назва продукту")
    return img_dir / product_name / "product.json"


def fetch_measurement(session: requests.Session, tokens, product: Product,
                      img_dir: Path, pol: str = "vv") -> Path:
    """Завантажує ОДИН tiff поляризації у img_dir/<продукт>/. Існуючий повний файл пропускає."""
    found = list_measurement(session, tokens.token(), product, pol)
    if not found:
        raise RuntimeError(f"Немає tiff для {pol}")
    fname, size = found
    dest = safe_image_dest(img_dir, product.name, fname)
    if dest.exists() and size and dest.stat().st_size == size:
        return dest
    if size > MAX_IMAGE_BYTES:
        raise RuntimeError("Файл більший за ліміт")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    url = _nodes_url(product, [_root_node(product), "measurement", fname]) + "/$value"
    total = 0
    with safe_get(session, url, token=tokens.token(), stream=True) as resp, open(tmp, "wb") as fh:
        for chunk in resp.iter_content(chunk_size=1024 * 1024):
            total += len(chunk)
            if total > MAX_IMAGE_BYTES:
                fh.close()
                tmp.unlink(missing_ok=True)
                raise RuntimeError("Перевищено ліміт розміру, перервано")
            fh.write(chunk)
    if size and total != size:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Розмір не збігається: {total} != {size}")
    os.replace(tmp, dest)
    dest_meta_path(img_dir, product.name).write_text(
        json.dumps({**asdict(product), "size_bytes": total or size}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return dest


XML_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,200}\.xml$")
MAX_XML_BYTES = 50 * 1024 * 1024


def fetch_rfi_annotation(session: requests.Session, tokens, product: Product,
                         raw_dir: Path, pol: str = "vv", subdir: str = "rfi", prefix: str = "") -> Path | None:
    """Малий XML анотації продукту для потрібної поляризації: звіт ESA про завади (annotation/rfi, за замовчуванням)
    або шум/калібрування (subdir="calibration", prefix="noise" чи "calibration")."""
    if subdir not in ("rfi", "calibration"):
        raise ValueError("Недозволений підкаталог анотації")
    if not NAME_RE.match(product.name):
        raise ValueError("Небезпечна назва продукту")
    marker = f"-{pol.lower()}-"
    listing = _nodes_url(product, [_root_node(product), "annotation", subdir]) + "/Nodes"
    names = [n.get("Name", "") for n in safe_get(session, listing, token=tokens.token()).json().get("result", [])]
    names = [n for n in names if XML_RE.match(n) and marker in n.lower() and n.lower().startswith(prefix)]
    if not names:
        return None
    dest = (raw_dir / product.name / names[0]).resolve()
    if raw_dir.resolve() not in dest.parents:
        raise ValueError("Спроба запису поза каталогом даних")
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    url = _nodes_url(product, [_root_node(product), "annotation", subdir, names[0]]) + "/$value"
    total = 0
    tmp = dest.with_suffix(".part")
    with safe_get(session, url, token=tokens.token(), stream=True) as resp, open(tmp, "wb") as fh:
        for chunk in resp.iter_content(chunk_size=65536):
            total += len(chunk)
            if total > MAX_XML_BYTES:
                fh.close()
                tmp.unlink(missing_ok=True)
                raise RuntimeError("XML перевищує ліміт")
            fh.write(chunk)
    os.replace(tmp, dest)
    return dest
