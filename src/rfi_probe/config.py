"""Конфігурація: секрети тільки зі змінних середовища / .env (ніколи з коду)."""

from __future__ import annotations

import os
from pathlib import Path

# Єдині хости, до яких код має право ходити (і з токеном, і без).
ALLOWED_HOSTS = frozenset(
    {
        "identity.dataspace.copernicus.eu",
        "catalogue.dataspace.copernicus.eu",
        "download.dataspace.copernicus.eu",
        "zipper.dataspace.copernicus.eu",
    }
)

TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
CATALOGUE_URL = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
DOWNLOAD_URL = "https://download.dataspace.copernicus.eu/odata/v1"

HTTP_TIMEOUT = (10, 60)  # (connect, read), секунди
MAX_RFI_FILE_BYTES = 50 * 1024 * 1024  # жорсткий ліміт на один XML
MAX_PRODUCTS_PER_RUN = 50  # захист від випадкового масового завантаження
REQUEST_PAUSE_S = 0.3  # ввічлива пауза між запитами (квота: 2000/хв)


def load_env_file(path: Path) -> None:
    """Мінімальний парсер .env. Не перезаписує вже задані змінні середовища."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8-sig").splitlines():  # -sig: ігнорує BOM
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def project_root() -> Path:
    # src/rfi_probe/config.py -> корінь проєкту
    return Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    root = project_root()
    custom = os.environ.get("RFI_DATA_DIR")
    path = (root / custom).resolve() if custom else root / "data"
    path.mkdir(parents=True, exist_ok=True)
    return path


def credentials() -> tuple[str, str]:
    load_env_file(project_root() / ".env")
    user = os.environ.get("CDSE_USERNAME", "")
    pwd = os.environ.get("CDSE_PASSWORD", "")
    if not user or not pwd or pwd == "change-me":
        raise SystemExit(
            "Немає облікових даних. Створи .env за зразком .env.example "
            "(CDSE_USERNAME, CDSE_PASSWORD)."
        )
    return user, pwd
