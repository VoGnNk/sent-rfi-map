# rfi-probe: швидка перевірка Sentinel-1 RFI над Кримом/Україною

Мета: за безкоштовними даними Copernicus з'ясувати, чи є в RFI-анотаціях Sentinel-1
(радіозавади C-діапазону) виразний сигнал над Кримом і фронтом.

**Що це показує:** радіовипромінювання в C-діапазоні (насамперед радари), а НЕ прямо
глушіння GNSS і не РЕБ загалом. Так це й треба підписувати на майбутньому сайті.

## Статус перевірок
| Що | Стан |
|---|---|
| Структура XML RFI-анотації | **перевірено** на одній реальній сцені (IW GRDH, 2 травня 2024) |
| Завантаження окремого файлу через `Nodes(...)/$value` | **перевірено**: працює, ~20 КБ на файл |
| Пороги/одиниці KL, FisherZ, inBandOutBandPowerRatio | **невідомі**: порівнюй відносно контролю |
| Контрольні локації (Конья, Дьйор) | припущення, що там тихо. Не перевірено |
| Сайт (`web/`) | написаний, **ще не збирався** (на машині не було Node.js) |
| Тести Python | на синтетичних даних, без мережі |

## Структура
```
реб/
├─ src/rfi_probe/
│  ├─ config.py      # хости-дозволеники, ліміти, .env, облікові дані
│  ├─ http.py        # безпечні запити: https, allowlist, ручні редіректи
│  ├─ auth.py        # токен CDSE (пам'ять, не диск)
│  ├─ catalogue.py   # пошук (валідація всіх вхідних значень)
│  ├─ download.py    # лише RFI XML, ліміт розміру, захист шляхів
│  ├─ rfi_parser.py  # defusedxml, агрегація числових полів
│  ├─ report.py      # CSV-зведення
│  └─ cli.py         # search / fetch / summarize / inspect
├─ tests/            # безпека і парсер, без мережі
├─ data/             # у .gitignore (raw/, out/)
├─ .env.example      # шаблон секретів
└─ pyproject.toml, requirements*.txt
```

## Безпека (що зроблено)
- Секрети лише в `.env` (у `.gitignore`) або змінних середовища; у коді та логах їх немає.
- Токен тільки в пам'яті; `TokenProvider.__repr__` приховує дані.
- Запити лише `https` і лише до чотирьох хостів Copernicus; редіректи вручну з перевіркою хоста.
- Усе, що приходить із мережі (назви файлів, Id), проходить регулярні вирази; запис лише під `data/raw`.
- XML парсяться через `defusedxml` (XXE, billion laughs); ліміт 50 МБ на файл.
- `fetch` без `--yes` нічого не завантажує; не більше 50 продуктів за запуск.
- Завантажуються лише анотації RFI, а не гігабайтні архіви.

## Швидкий старт
```powershell
cd реб
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"   # або: pip install -r requirements-dev.txt
pytest
copy .env.example .env     # впиши свої дані CDSE
rfi-probe search --start 2024-05-01 --end 2024-05-08
rfi-probe fetch  --start 2024-05-01 --end 2024-05-08 --limit 5          # dry-run
rfi-probe fetch  --start 2024-05-01 --end 2024-05-08 --limit 5 --yes
rfi-probe inspect data\raw\<продукт>\<файл>.xml   # подивись реальні теги
rfi-probe summarize        # -> data\out\rfi_summary.csv
```
Типовий bbox: Крим. Інший: `--bbox min_lon,min_lat,max_lon,max_lat`.

## Локації та ряд сцен
Локації лежать у `config/locations.json` (`target` або `control`). Для кожної, за кожен тиждень,
береться одна сцена, що її накриває:
```powershell
rfi-probe fetch-series --start 2024-05-01 --end 2024-07-01 --step-days 7          # dry-run
rfi-probe fetch-series --start 2024-05-01 --end 2024-07-01 --step-days 7 --yes
rfi-probe export                                                                    # -> web\public\data\rfi.json
```
Ліміт: 50 сцен за запуск (`--max-total`), не більше 60 вікон.

## Сайт (React + Vite + Leaflet) і Vercel
Потрібен Node.js LTS (>=18).
```powershell
cd web
npm install
npm run dev       # локально
npm run build     # перевірка збірки
```
Vercel: імпортуй репозиторій, **Root Directory = `web`**, Framework = Vite (визначається сам).
Дані сайту: `web/public/data/rfi.json`. Після нового `export` просто перезбери/задеплой.
`web/vercel.json` задає CSP та заголовки безпеки (дозволено лише тайли OpenStreetMap).
Секретів у сайті немає: пароль CDSE використовується лише локально Python-скриптом.
