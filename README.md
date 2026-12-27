<img src="web/public/favicon.svg" width="72" alt="Логотип «Смуга»">

# Смуга (Smuha): радіозавади з орбіти

**Сайт з демо: https://sent-rfi-map.vercel.app/** (English: https://sent-rfi-map.vercel.app/?lang=en)

Мета: за безкоштовними знімками Sentinel-1 (Copernicus Data Space) перевірити, чи є навколо наших точок
(Кримський міст тощо) смуги підвищеного «шумового дна» радара, і як це змінюється в часі.

**Що це показує:** сторонні радіовипромінювання в C-діапазоні (насамперед радари). Це НЕ пряма карта РЕБ,
не завади GNSS, і не каже, чиє джерело. Можливі також інструментальні ефекти конкретного супутника
(тому порівнюй знімки того самого супутника).

## Метод (прототип)
На знімку GRD для кожного блоку дальності рахується «шумове дно» (10-й перцентиль інтенсивності) по групах
рядків і порівнюється з ковзною низькою базою уздовж азимуту. Перевищення в дБ = ознака завади. Пороги не
калібровані; фон на чистих сценах ≈ 1–2 дБ. Геоприв'язка: поліном за GCP знімка.

## Структура
```
реб/
├─ config/locations.json   # ТОЧКИ перевірки (додавай свої): id, name, lat, lon, kind=target|control
├─ src/rfi_probe/
│  ├─ config.py, http.py, auth.py     # секрети з .env, безпечні запити, токен
│  ├─ catalogue.py                    # пошук сцен (валідація входу)
│  ├─ download.py                     # завантаження одного tiff і звіту ESA (ліміти, захист шляхів)
│  ├─ pipeline.py, rfi_parser.py      # run-all: план, потоки, аналіз; розбір звіту ESA
│  ├─ events.py                       # NASA FIRMS і ACLED (лише читання)
│  ├─ features.py, signals.py         # ознаки й типи сигналів із сирих даних
│  ├─ imagery.py                      # GCP, вирізка, перевищення шуму, шари PNG
│  ├─ geo.py, locations.py, export.py # геометрія, точки, дані для сайту
│  └─ cli.py
├─ tests/                  # без мережі
├─ data/                   # у .gitignore (images/ ≈ 0,8 ГБ на сцену)
└─ web/                    # React + Vite + Leaflet (Vercel: Root Directory = web)
```

## Команди (з папки `реб`, через `.venv`)
```powershell
.\.venv\Scripts\rfi-probe.exe run-all               # УСЕ для всіх точок з config/locations.json
.\.venv\Scripts\rfi-probe.exe run-all --location rostov --location moscow   # лише вибрані
.\.venv\Scripts\rfi-probe.exe fetch-events --location kerch_bridge --start 2025-01-01 --end 2026-12-10   # FIRMS + ACLED
.\.venv\Scripts\rfi-probe.exe export                # -> web/public/data/scenes.json (точки + контури сцен)
```
`run-all`: план (одна ранкова сцена на 14 днів на точку) -> завантаження VV у 3 потоки + малий звіт ESA про завади ->
аналіз -> **видалення tiff** (лишаються PNG, метрики, `data/grids/*.npz` із таблицею шумового дна, звіт ESA).
Відновлюється: повторний запуск пропускає пораховане. Помилки пишуться в `data/failed.txt`.
`--keep-tiff` лишає великі файли; `--replan` заново складає план (`data/plan.json`).

Нова точка: додай запис у `config/locations.json` (необов'язково `"event": "YYYY-MM-DD"`), запусти `run-all --location <id>`,
потім `export` і `fetch-events`. Ключі `FIRMS_MAP_KEY`, `ACLED_USERNAME`, `ACLED_PASSWORD` у `.env`; безкоштовний ACLED
бачить лише події старше 12 місяців.

## Сайт
```powershell
cd web
npm install
npm run dev       # локально
npm run build     # перевірка збірки
```
Сторінки: «Знімки» (знімок із зумом, рівень завади, ночі ударів, ряд у часі, порівняння), «Карта», «Словник».
Кнопка «Повна аналітика знімка» відкриває на весь екран розбір сирого запису: хід завади по секундах, тип сигналу,
частоти, кандидати. Навчальний тур відкривається під час першого візиту і кнопкою «Як читати».
Дані сайту (`web/public/data`: `scenes.json`, `images/<точка>/`, `events/`, `weather/`, `raw/`, `signals/`, `strikes/`, `regions.json`) в гіті не зберігаються: вони лежать
у датасеті Hugging Face `VoGnNk/sent-rfi-data`, а сайт бере їх за адресою зі змінної збірки `VITE_DATA_URL`
(`https://huggingface.co/datasets/VoGnNk/sent-rfi-data/resolve/main/`; на Vercel задана в Environment Variables).
Без цієї змінної (локальна розробка) сайт читає `web/public/data`.
Після нових `analyze-images` / `export` оновлюй датасет: `.venv\Scripts\python.exe analysis\upload_hf.py VoGnNk/sent-rfi-data --go`
(токен у змінній середовища `HF_TOKEN`, пуш у гіт для цього не потрібен).

## Тип сигналу за сирими даними (RAW)
```powershell
.venv\Scripts\python.exe -X utf8 analysis\signals_collect.py kerch_bridge   # або: saky novorossiysk control; качає RAW у 4 потоки (≈0,9 ГБ на сцену), класифікує, файл видаляє
.venv\Scripts\python.exe -X utf8 analysis\export_site.py kerch_bridge       # так само решта 12 місць із PLACES в export_regions.py; дані повної аналітики, ночі ударів, порівняння з іншими днями
.venv\Scripts\python.exe analysis\firms_append.py 2026-12-14 2026-12-25     # лише свіжі дні NASA FIRMS
```
Після `export_site.py` завжди запускай `analysis\export_regions.py`: він робить `regions.json` (карта «Де завади» за 352 знімками, знахідки) і дописує `all.near` у зведення кожного місця. Порівняння з контрольним місцем: захід Ірландії, 51 запис, розгортки там 0%.

**Відлуння суші** (`src/rfi_probe/ground.py`): над берегом рівень приймача на 5-10 дБ вищий і без завад, тому від нього віднімається медіана того самого
місця на інших прольотах, а суцільний шум рахується лише від +8 дБ над нею. Постійну заваду, що працює на кожному прольоті, так можна недорахувати.

Класи (`src/rfi_probe/signals.py`): суцільний шум, бігуча частота (свип), стала частота, окремий імпульс. Перевірка: `tests/test_signals.py`.
Частотну вісь звірено з метаданими супутника (`analysis/raw_freqcheck.py`): дискретизація смуг різна, 64,345 / 54,596 / 46,918 МГц.
До 25.12.2026 для всіх стояло 64,345, тому старі частоти смуг 2 і 3 були хибні (наприклад, 5,419 замість 5,415 ГГц).
Модель радара чи глушника за цими даними встановити не можна.

## Безпека
- Секрети лише в `.env` (у `.gitignore`) або змінних середовища; у коді та логах їх немає.
- Токен тільки в пам'яті. Запити лише `https` до хостів Copernicus; редіректи вручну з перевіркою хоста.
- Імена файлів/Id із мережі перевіряються регулярними виразами; запис лише під `data/`.
- Команди завантаження без `--yes` нічого не качають; ліміти на кількість і розмір; перевірка вільного місця.
- `web/vercel.json`: CSP, дозволені тайли OpenStreetMap і дані з huggingface.co.

## Що не перевірено
- Чи смуга означає завади, а не особливості сцени/апарата; поріг не калібрований.
- Контрольні точки (Конья, Дьйор) вибрані за припущенням «там тихо».
- Розсинхрон «подія → шум» для однієї події: це спостереження, не доказ причини.

## Пости з Telegram і ночі ударів

Потрібні `TG_API_ID` і `TG_API_HASH` у `.env` та `pip install telethon`. Список каналів: `analysis/channels.txt`.
Перший запуск `telegram_posts.py` виконується вручну (Telegram спитає телефон і код); сесія й зібрані пости лежать у `data/telegram/` і в git не потрапляють.

```powershell
.venv\Scripts\python.exe analysis\telegram_posts.py --since 2025-01-01   # зібрати пости
.venv\Scripts\python.exe -X utf8 analysis\telegram_events.py             # data\telegram\events.csv: ночі з повідомленнями про удари
.venv\Scripts\python.exe -X utf8 analysis\events_download.py             # які проходи Sentinel-1 докачати (--yes: завантажити)
.venv\Scripts\python.exe -X utf8 analysis\daily.py                       # усе разом; --download докачує знімки й RAW
```

Відбір подій автоматичний, за словами, тож перед аналізом його треба перевірити вручну (колонка `manual_ok`). Розклад запуску (Task Scheduler, cron, сервер) не налаштований.
