<p align="center">
  <img src="assets/banner.svg" alt="Feria-Sim Banner" width="100%" />
</p>

<p align="center">
  <strong><a href="https://basiliksys.github.io/Feria-Sim/">Жива інтерактивна сторінка</a> · <a href="README.md">🇬🇧 English</a> · <a href="README.uk.md">🇺🇦 Українська</a></strong>
</p>

<p align="center">
  <a href="https://github.com/Basiliksys/Feria-Sim/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/Basiliksys/Feria-Sim/tests.yml?branch=main&style=for-the-badge&logo=githubactions&logoColor=white&label=CI" alt="CI Status" /></a>
  <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.12+" />
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20Linux%20%7C%20macOS-4fb3a2?style=for-the-badge" alt="Platform" />
  <img src="https://img.shields.io/badge/Core-Stdlib--first%20%C2%B7%20Optional%20CV%2FGeo-c59b57?style=for-the-badge" alt="Stdlib-first" />
  <img src="https://img.shields.io/badge/Tests-44%20passing-68a37b?style=for-the-badge" alt="44 passing" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-GPL--3.0-blue?style=for-the-badge" alt="GPL-3.0 License" /></a>
</p>

**Feria-Sim** — живий симулятор економіки, геополітики та подій для настільно-рольових кампаній **D&D 5e**. Підтримує імпорт карт із **[Azgaar Fantasy Map Generator](https://azgaar.github.io/Fantasy-Map-Generator/)** (`.map`, `.map.gz`, `.json`), створення власних світів із нуля, перетворення **скріншота політичної карти** у векторну симуляцію, однофайловий веб-атлас, CLI, неруйнівні правки Майстра гри, двосторонню синхронізацію й NLP-імпорт з **Obsidian**, а також експорт до **Foundry VTT**.

Ядро працює на **Python 3.12+** виключно на стандартній бібліотеці, а опціональні прискорювачі та бібліотеки зору/геометрії ставляться однією командою (`pip install -e ".[all]"`).

---

## Основні можливості

1. **Динамічне економічне ядро (71 товар)** ([`feria_sim/engine.py`](feria_sim/engine.py), [`feria_sim/worldgen.py`](feria_sim/worldgen.py), [`feria_sim/geography.py`](feria_sim/geography.py), [`feria_sim/routes.py`](feria_sim/routes.py))
   - **71 базовий товар + 12 регіональних спецтоварів** (`data/special_goods.json`), динамічний вибір рецептів за цінами, видобуток за кліматичними поясами й біомами, сезонність, пружний попит та міжринкова торгівля з обмеженим капіталом.
   - **4-рівнева еволюція доріг** (`проєкт → стежка → тракт → магістраль`), зношення/ремонт, каравани, контрабанда, міграція населення та 7 типів міських споруд (`BUILDINGS_CATALOG`).

2. **Геополітика, дипломатія та 36 типів подій** ([`feria_sim/politics.py`](feria_sim/politics.py), [`feria_sim/events.py`](feria_sim/events.py))
   - Бюджети, подушний і торговий податки, армії, найманці, династії та спадкоємці, дипломатичні пакти (`alliance`, `trade_pact`, `embargo`), фракції нелояльних намісників, облоги, поштучна анексія провінцій, конструктор мирного трактату, епідемії та 36 типів подій з інтерактивним вибором ГМ.

3. **Конструктор карт і «Скрін → Світ»** ([`feria_sim/map_builder.py`](feria_sim/map_builder.py), [`feria_sim/image_mapper.py`](feria_sim/image_mapper.py))
   - Створення процедурних світів або чистого полотна з нуля, малювання континентів, озер і річок на Canvas, CRUD держав, міст, провінцій, доріг, маркерів та власних товарів.
   - **100% локальний імпорт зі скріншота карти**: вставте скрін (`Ctrl+V`) або завантажте файл (Azgaar, Inkarnate, Wonderdraft, Fantasy Map Simulator) — OpenCV/PIL сегментує океан, суходіл, озера, річки та кольорові території, а локальний **Tesseract OCR** (`ukr+eng` автоматично налаштовується у `save/tessdata/` без прав адміністратора) зчитує назви в чернетку для перевірки та зберігає вихідний скрін як прозору підложку.

4. **D&D 5e Стіл Майстра та Живі правки ГМ** ([`feria_sim/dnd_tools.py`](feria_sim/dnd_tools.py), [`feria_sim/gm.py`](feria_sim/gm.py))
   - Роздрібні ціни (`пм / зм / см / мм`) із урахуванням податків, дефіцитів, війни та «Чорної Іржі» зі скінченним запасом у крамниці.
   - Калькулятор маршрутів і небезпек (`пішки`, `віз`, `верхи`, `кораблем`), динамічна дошка квестів, генератор NPC, трекер загону з активами й генерацією сцен, а також зворотні **Живі правки ГМ** (`world["gm_edits"]`) для булавок, попиту, цін і стану доріг.

5. **NLP-імпорт/синхронізація з Obsidian та експорт у Foundry VTT** ([`feria_sim/report.py`](feria_sim/report.py))
   - Двостороння синхронізація з Obsidian зі збереженням ручного розділу `## Нотатки Майстра` без видалення чужих `.md`-файлів.
   - **Розумний локальний NLP-парсер** довільних і навіть неструктурованих нотаток/сховища Obsidian (ключі через дефіс `Король - ...`, контекст папок, багатосекційні файли, таблиці `Аристократи.md`, тригери у прозі, фільтрація чорнових побутових цифр) із інтерактивною таблицею перевірки в Прев’ю, що підтягує NPC і зачіпки прямо на D&D-стіл.
   - Експорт JSON-пакетів акторів, крамниць Item Piles та журналів для **Foundry VTT**.

6. **Інтерактивний веб-атлас, 10-кроковий гайд і запуск в 1 клік** ([`feria_sim/web.py`](feria_sim/web.py), [`feria_sim/ui.html`](feria_sim/ui.html), [`setup_feria.bat`](setup_feria.bat), [`start_feria.bat`](start_feria.bat))
   - Однофайловий Canvas-інтерфейс без зовнішніх JS-фреймворків із 10+ тепловими шарами, історичним літописом, слотами збережень, гілками `Fork`, багаторівневим `Undo` та вбудованим **10-кроковим гайдом із паузою**.

---

## Архітектура

```mermaid
flowchart LR
  subgraph Inputs["Джерела світу"]
    AZ["Azgaar FMG (.map / .gz / .json)"]
    IMG["Скрін карти (OpenCV + Tesseract OCR)"]
    OBS_IN["Сховище Obsidian (.md NLP-парсер)"]
    BLD["Конструктор карт (Процедурний / Полотно)"]
  end

  subgraph Core["Ядро симуляції (Python 3.12+)"]
    ENG["engine.py & worldgen.py (71 товар)"]
    POL["politics.py & events.py (Дипломатія й війни)"]
    RTE["routes.py & geography.py (Каравани й біоми)"]
    DND["dnd_tools.py & gm.py (Крамниця, квести, партія, ГМ)"]
  end

  subgraph Outputs["Інтерфейси та експорт"]
    WEB["web.py + ui.html (Canvas-атлас і REST API)"]
    CLI["cli.py (31 команда CLI)"]
    OBS_OUT["Синхронізація Obsidian (report.py)"]
    FVTT["JSON-пакети Foundry VTT"]
  end

  AZ --> ENG
  IMG --> ENG
  OBS_IN --> ENG
  BLD --> ENG

  ENG <--> POL
  ENG <--> RTE
  ENG <--> DND
  POL <--> DND

  ENG --> WEB
  DND --> WEB
  ENG --> CLI
  DND --> CLI
  ENG --> OBS_OUT
  DND --> FVTT
```

---

## Швидкий старт

### Windows (сетап і запуск в 1 клік)

1. Один раз запустіть **`setup_feria.bat`** — скрипт установить опціональні залежності (`orjson`, `numpy`, `lxml`, `shapely`, `Pillow`, `opencv-python`, `pydantic`), налаштує Tesseract OCR (`ukr+eng` у `save/tessdata/` без прав адміністратора) та підготує стартовий світ.
2. Надалі запускайте веб-панель подвійним кліком по **`start_feria.bat`** (`http://127.0.0.1:8765/`).

### Через командний рядок (Windows / Linux / macOS)

```bash
git clone https://github.com/Basiliksys/Feria-Sim.git
cd Feria-Sim

# Опціонально: прискорювачі, комп'ютерний зір (OpenCV/Pillow), геометрія та dev-інструменти
pip install -e ".[all]"

# Діагностика середовища, авто-сетап OCR (ukr+eng), стартовий світ і запуск веб-панелі
python -m feria_sim setup --serve
```

Або ініціалізувати світ із готової карти Azgaar (`.map` / `.json`):

```bash
python -m feria_sim init --map "шлях/до/карти.map" --year 1250 --era Н.Е.
python -m feria_sim serve
```

> **Примітка:** якщо `save/world.json` ще не існує, команди `python -m feria_sim serve` та `python -m feria_sim init` (без `--map`) автоматично згенерують стартовий процедурний світ.

---

## Довідник CLI та Web API

| Команда | Призначення |
|---|---|
| `python -m feria_sim setup [--serve] [--no-ocr]` | Діагностика пакетів, налаштування OCR (`ukr+eng`), стартовий світ |
| `python -m feria_sim serve [--host] [--port 8765]` | Запуск локального HTTP-сервера й веб-атласу (`26 GET`, `60 POST`) |
| `python -m feria_sim init [--map ШЛЯХ] [--seed N]` | Ініціалізація й калібрування світу з Azgaar або процедурно |
| `python -m feria_sim run --months 3 --report` | Прокрутка симуляції на N місяців та оновлення Obsidian |
| `python -m feria_sim status \| state НАЗВА \| city НАЗВА` | Зведення світу, паспорт держави або ціни ринку |
| `python -m feria_sim retail МІСТО` | Роздрібні D&D-ціни у монетах (`пм/зм/см/мм`) |
| `python -m feria_sim shop МІСТО ТОВАР --qty 1` | Купівля товару зі скінченного ринкового запасу |
| `python -m feria_sim route ЗВІДКИ КУДИ [--mode horse]` | Розрахунок маршруту, тривалості, ризику та зустрічей |
| `python -m feria_sim quests [accept\|complete ID]` | Перегляд, прийняття або завершення квестів (включно з Obsidian) |
| `python -m feria_sim npc [--state ДЕРЖАВА] [--role РОЛЬ]` | Генерація або вибір імпортованого NPC з Obsidian |
| `python -m feria_sim party [move\|asset\|rep\|scene]` | Управління партією, активами, репутацією та сценами |
| `python -m feria_sim map-builder <дія>` | Конструктор карт, держав, міст, шляхів або `from-image` |
| `python -m feria_sim sync-obsidian [--file MD] [--scan-all]` | Двостороння синхронізація або повний імпорт `.md`-сховища |
| `python -m feria_sim foundry [--out ПАПКА] [--city МІСТО]` | Експорт акторів, крамниць і журналів для Foundry VTT |
| `python -m feria_sim fork НАЗВА \| undo` | Створення гілки-знімка або відкат останньої дії |

Повна документація Web API та архітектури міститься у [`docs/AI_CONTEXT.md`](docs/AI_CONTEXT.md) та [`AGENTS.md`](AGENTS.md).

---

## Структура проєкту

```text
Feria-Sim/
├── assets/
│   └── banner.svg              # Кастомний темний SVG-банер репозиторію
├── data/
│   ├── content_pack.json       # Базові налаштування world.config, ваги подій і товарів
│   ├── overrides.json          # Збережені ручні/Obsidian правки держав і міст
│   └── special_goods.json      # 12 регіональних спецтоварів (ID 101–112)
├── docs/
│   ├── AI_CONTEXT.md           # Синхронізований технічний довідник та API/CLI-карта
│   └── ROADMAP_FEATURES.md     # Архітектурна специфікація розширень
├── feria_sim/
│   ├── _accel.py               # Опціональні прискорювачі (orjson, numpy, lxml, shapely, pydantic)
│   ├── cli.py                  # CLI з 31 підкомандою
│   ├── dnd_tools.py            # Крамниця, маршрути, квести, NPC, партія й генератор сцен
│   ├── engine.py               # Ядро Sim, виробництво, торгівля, каравани, сейви
│   ├── events.py               # 36 типів подій, епідемії, сецесія, вибори ГМ
│   ├── geography.py            # Кліматичні пояси, біоми, регіональні сигнатури
│   ├── gm.py                   # Неруйнівні правки ГМ (булавки, попит, ціни, дороги)
│   ├── image_mapper.py         # Конвеєр «Скрін → Світ» (OpenCV/PIL + Tesseract OCR)
│   ├── importer.py             # Парсер Azgaar .map/.map.gz/JSON та екстрактор SVG/hull
│   ├── lore_data.py            # Словники товарів, імен, споруд, титулів і подій
│   ├── map_builder.py          # Конструктор карт, Вороний/hull, CRUD, JSON-імпорт/експорт
│   ├── politics.py             # Бюджети, дипломатія, пакти, династії, війни, мир
│   ├── report.py               # Двосторонній Obsidian, NLP-парсер .md, Foundry VTT
│   ├── routes.py               # Граф ринків, еволюція доріг, споруди, магістралі
│   ├── ui.html                 # Однофайловий Canvas веб-атлас, студія карт і 10-кроковий гайд
│   ├── web.py                  # Потокобезпечний AppState, HTTP-сервер і захист
│   └── worldgen.py             # Генератор та ідемпотентне калібрування економіки
├── tests/
│   └── test_feria_sim.py       # 44 інтеграційних та регресійних автотести
├── .github/
│   ├── workflows/tests.yml     # Автоматичний CI (pytest, ruff, check_context)
│   ├── ISSUE_TEMPLATE/         # Шаблони баг-репортів і пропозицій
│   └── PULL_REQUEST_TEMPLATE.md
├── setup_feria.bat             # 1-клік інсталятор залежностей і OCR для Windows
├── start_feria.bat             # 1-клік запуск веб-панелі для Windows
├── pyproject.toml
└── LICENSE                     # GNU General Public License v3.0
```

---

## Тестування й перевірка

```bash
# Запустити всі 44 автотести (сумісно з pytest і unittest)
python -m pytest -v

# Лінтинг ключових модулів
ruff check --select E9,F,B feria_sim/image_mapper.py feria_sim/map_builder.py feria_sim/report.py

# Перевірка синхронності docs/AI_CONTEXT.md
python .agents/skills/feria-context-sync/scripts/check_context.py
```

---

## Ліцензія

Поширюється за ліцензією **GNU General Public License v3.0**. Деталі у файлі [`LICENSE`](LICENSE).
