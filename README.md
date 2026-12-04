# sma-pipeline

Часть СМА (система мониторинга и анализа результатов экзаменов), роль «Пайплайны» ГИАЦ:
генератор тестовых данных, загрузчик данных платформ, хранилище PostgreSQL, витрины,
проверки качества, резервные копии.

```text
API платформ ЕГЭ, ОГЭ, ВПР, НИКО │ генератор (файлы) │ тестовый API
                 │
                 ↓  загрузчик: забирает, проверяет, пишет с заменой, журналирует
        PostgreSQL: core (данные) · ops (журналы) · analytics · app
                 │
                 ↓  SQL-представления
        mart — витрины для графиков, анализа и живого экрана
```

## Быстрый запуск на подготовленном компьютере Windows

В PowerShell выполните:

```powershell
wsl -d Ubuntu-24.04 --cd /home/nyura/SoMaA-tests -- make oge-up
wsl -d Ubuntu-24.04 --cd /home/nyura/SoMaA-tests -- make niko-load
```

Первая команда запускает платформу ОГЭ и фоновый загрузчик. Вторая загружает текущую публикацию НИКО. Обе пишут в PostgreSQL `somaa_oge` на порту 15439. Для просмотра откройте [инструкцию запуска дашборда с этой базой](dashboard/README.md#стенд-огэ-и-нико). Для нового компьютера см. [подготовку Ubuntu](#windows).

## Документация

| Кому | Документ |
|---|---|
| Тем, кто смотрит экраны СМА (что значат цифры и отметки аномалий) | [docs/user_guide.md](docs/user_guide.md) |
| Разработчику дашбордов и аналитику аномалий (подключение, витрины, проверка правил по ключу) | [docs/developer_guide.md](docs/developer_guide.md) |
| Им же — как пользоваться витринами: запросы под типичные задачи, соединения, ловушки | [docs/marts_guide.md](docs/marts_guide.md) |
| Тем, кто разворачивает и запускает систему | этот README |
| Автору презентации | [Описание проекта, результаты и сценарий показа](docs/project_brief.md) |
| Требования | [docs/spec.md](docs/spec.md) |
| Принятые решения и их причины | [docs/decisions.md](docs/decisions.md) |
| Схема данных | [docs/er_diagram.md](docs/er_diagram.md) |
| Пример отчета о качестве данных | [docs/quality_report_example.md](docs/quality_report_example.md) |

## Где писать код команде

Каждый пишет в своей папке — так ваши изменения не задевают чужие, а `make test`,
`make lint` и CI сразу проверяют и ваш код.

| Кто | Код | Тесты | Запуск |
|---|---|---|---|
| Аналитик аномалий | `sma/sma_anomalies/` — правила А1–А3, П1–П4, индекс ([README аналитика](sma/sma_anomalies/README.md)) | `tests/anomalies/` | `make rules` |
| Пайплайны: запуск аналитики | `sma/analytics_job.py` — данные из витрин → модуль аналитика → схема `analytics` | `tests/integration/test_analytics_job.py` | `make rules` (и загрузчик по расписанию) |
| Разработчик дашбордов | `dashboard/` — `app.py` (главная), `pages/` (остальные страницы), `data.py` (запросы к витринам), `auth.py` (вход) | `tests/dashboard/` | `make dashboard` |
| Пайплайны | все остальное: `sma/loader`, `sma/generator`, `db/`, … | `tests/unit`, `tests/integration`, `tests/properties` | см. команды ниже |

- Данные — **только из витрин** `mart` (что где лежит — [docs/developer_guide.md](docs/developer_guide.md));
  результаты правил — в схему `analytics`, пользователи дашборда — в схему `app`.
- **Не меняйте** файлы вне своей папки: схемы базы, витрины и формат данных платформ.
  Нужна новая витрина, таблица или столбец — попросите разработчика пайплайнов.
- Новая библиотека (например, `streamlit` для дашборда) — в `requirements.txt` с точной
  версией (`==`), по согласованию с командой.

## Развертывание стенда с генератором и Docker Compose

Проверено на macOS; на Linux команды те же (кроме `sed -i ''` → `sed -i`).
**Windows** — через WSL2, см. раздел [«Windows»](#windows) ниже.

**1. Установить** (если еще нет): Docker Desktop (запустить, дождаться «Engine running»),
Python 3.12, git, make. Проверка:

```bash
docker run --rm hello-world && docker compose version
python3.12 --version && git --version && make --version
```

**2. Получить код и настроить секреты:**

```bash
git clone <адрес репозитория> sma-pipeline
cd sma-pipeline
cp .env.example .env
# Случайные пароли и токены (macOS; на Linux — sed -i без ''):
for name in POSTGRES_PASSWORD SMA_LOADER_PASSWORD SMA_READER_PASSWORD SMA_APP_PASSWORD \
            MOCK_API_TOKEN MOCK_ADMIN_TOKEN; do
  sed -i '' "s/^$name=$/$name=$(openssl rand -hex 16)/" .env
done
```

`.env` в репозиторий не попадает (он в `.gitignore`). Токены реальных платформ
(`EGE_API_TOKEN` и др.) вписываются туда же, когда их выдадут команды.

**3. Собрать окружение, данные и запустить:**

```bash
make install       # окружение .venv и зависимости (точные версии из requirements.txt)
make gen-medium    # синтетический набор: 430 участников на экзамен, ~1 минута
make dev           # база + миграции + загрузчик + тестовый API в Docker
make logs          # видно, как загрузчик забирает данные (Ctrl+C — выйти из журнала)
```

Первые результаты проверьте по журналу загрузчика и витринам. Время подготовки зависит от загрузки образов и зависимостей.

**4. Посмотреть данные** — в DBeaver: новое соединение PostgreSQL,
host `localhost`, port `5432`, database `sma`, user `sma_reader`,
password — `SMA_READER_PASSWORD` из `.env`. Начать с `mart.region_results` и `mart.live`.
Или в консоли: `make psql`.

**5. Проверить:**

```bash
make gen-small gen-medium
make test ARGS="-q -rs"   # полный набор; требования к тестовой БД приведены ниже
make lint          # оформление кода
make quality       # отчет о качестве данных в reports/
```

### Windows

Для локального стенда команд нужны Ubuntu 24.04 в WSL2, работающий пользовательский systemd, Python 3.12 и PostgreSQL 16 внутри Ubuntu. Docker Desktop потребуется для сценария Compose. На новом компьютере установите Ubuntu командой `wsl --install -d Ubuntu-24.04` из PowerShell администратора, перезагрузитесь по запросу Windows и создайте пользователя Linux. В терминале Ubuntu:

```bash
sudo apt update
sudo apt install -y git make python3.12-venv postgresql-16 curl openssl util-linux
systemctl --user is-system-running
```

Поместите рабочую копию СоМаА в домашнюю папку Ubuntu, перейдите в неё и выполните `make install`. Распакуйте папку `oge-backend` из поставки команды, затем следуйте шагам ниже. При другом пути к проекту замените аргумент `--cd` в командах PowerShell.

#### Локальное подключение команды ОГЭ

В Ubuntu 24.04 / WSL2 с включённым systemd выполните из каталога СоМаА:

```bash
make oge-up       # API ОГЭ, первое чтение всех адресов и дальнейший опрос
make oge-load     # внеочередная загрузка с возобновлением опроса
# make oge-down   # выполнить после демонстрации для остановки стенда
```

Для первой установки нужны зависимости СоМаА (`make install`), PostgreSQL 16
(`sudo apt install postgresql-16`) и распакованный backend команды в
`~/SoMaA-oge-backend` (внутри должен быть `app/routers/giac.py`).
Другую папку можно указать как `make oge-up OGE_BACKEND=/путь/к/oge-backend`.
Скрипт использует учебный режим SQLite поставщика и создаёт ему отдельное
Python-окружение. API доступен только на этом компьютере по
`http://127.0.0.1:8011/docs`. Данные СоМаА сохраняются в отдельной базе
`somaa_oge` на `127.0.0.1:15439`. Учётные данные и базы находятся в
`${XDG_STATE_HOME:-$HOME/.local/state}/somaa-oge`. При первом запуске нужен интернет
для установки зависимостей. После перезагрузки снова выполните `make oge-up`.

Проверка служб: `systemctl --user status somaa-oge-api somaa-oge-loader`.
Журнал опроса: `journalctl --user -u somaa-oge-loader -n 40`.
Изначально backend создаёт учебные назначения; ответы и оценки появляются
по мере прохождения экзамена. Загрузчик получает данные по API с токеном.

#### Загрузка опубликованных данных НИКО

При работающем локальном стенде выполните `make niko-load` из той же папки.
Команда скачивает десять JSON-файлов с публичной витрины команды НИКО
(`https://sgxtgr.github.io/niko.hub/api/v1/analytics/`), проверяет снимок
и загружает его в ту же базу `somaa_oge`. Токен не требуется. Чтобы получить
следующую опубликованную версию, повторите команду. Результаты загрузки
сохраняются в `ops.load_log` с платформой `NIKO`.

#### Стенд генератора с Docker Desktop в Windows

Проект запускается в **WSL2** — настоящем Linux (Ubuntu) внутри Windows. Docker Desktop
в Windows и так работает поверх WSL2, а в Ubuntu все команды этого README работают без изменений.
Нужны Windows 10 (версия 2004 и новее) или Windows 11.

**1. Установить WSL2 и Ubuntu.** PowerShell **от имени администратора**:

```powershell
wsl --install -d Ubuntu-24.04
```

Перезагрузить компьютер. При первом запуске Ubuntu (меню «Пуск» → Ubuntu 24.04) придумать
имя пользователя и пароль Linux — пароль понадобится для `sudo`.

**2. Установить Docker Desktop для Windows** и включить интеграцию с Ubuntu:
Docker Desktop → Settings → Resources → WSL integration → включить **Ubuntu-24.04** →
Apply & restart. Docker Desktop должен быть запущен, когда вы работаете с проектом.

**3. В терминале Ubuntu** установить инструменты (Python 3.12 в Ubuntu 24.04 уже есть):

```bash
sudo apt update
sudo apt install -y make git python3.12-venv openssl
docker run --rm hello-world          # проверка: Docker виден из Ubuntu
```

**4. Клонировать проект в домашнюю папку Linux** — не на диск `C:` (`/mnt/c/...`): там все
работает в разы медленнее, а Windows-программы меняют окончания строк.

```bash
cd ~
git clone <адрес репозитория> sma-pipeline
cd sma-pipeline
cp .env.example .env
for name in POSTGRES_PASSWORD SMA_LOADER_PASSWORD SMA_READER_PASSWORD SMA_APP_PASSWORD \
            MOCK_API_TOKEN MOCK_ADMIN_TOKEN; do
  sed -i "s/^$name=$/$name=$(openssl rand -hex 16)/" .env      # в Linux — sed -i без ''
done
```

Для демонстрации с тестовым API выполните `make install`, `make gen-small gen-medium`, затем `make dev`. По умолчанию mock API открывает набор `medium`. Для полного pytest подготовьте отдельный экземпляр PostgreSQL и обе утилиты резервного копирования по [инструкции тестирования](#полный-прогон-тестов).

**Редактор.** VS Code: установить расширение **WSL**, затем в терминале Ubuntu в папке проекта
выполнить `code .` — VS Code откроет проект внутри Linux, и его терминал тоже будет терминалом
Ubuntu. Файлы проекта из Проводника Windows: адрес `\\wsl$\Ubuntu-24.04\home\<имя>\sma-pipeline`
(открывать можно, но редактировать лучше в VS Code с расширением WSL).

**DBeaver и браузер** — обычные Windows-программы: `localhost:5432` (база),
`localhost:8000` (тестовый API), `localhost:8501` (дашборд Streamlit) из WSL видны в Windows.

**Частые проблемы в Windows**

| Симптом | Что делать |
|---|---|
| `docker: command not found` в Ubuntu | Docker Desktop не запущен или не включена интеграция с Ubuntu-24.04 (шаг 2) |
| `Makefile: *** missing separator` или `$'\r': command not found` | файлы получили окончания строк Windows (CRLF): проект клонирован в Windows, а не в Ubuntu. Клонировать заново в `~` из терминала Ubuntu (шаг 4) |
| порт 5432 занят | в Windows установлен свой PostgreSQL: остановить службу `postgresql-x64-…` (Win+R → `services.msc`) |
| все очень медленно | проект лежит на `/mnt/c/...` — перенести в `~` |
| `python3.12: command not found` | Ubuntu старше 24.04: `wsl --install -d Ubuntu-24.04` (шаг 1) |
| `make install` падает на `ensurepip` | не установлен `python3.12-venv` (шаг 3) |

## Полный прогон тестов

Используйте выделенный тестовый экземпляр PostgreSQL 16. Фикстура пересоздаёт `SMA_TEST_DB` (обычно `sma_test`), тест восстановления пересоздаёт `sma_test_restore`. Учётной записи нужны права создания баз и ролей. В окружении тестов задаются адрес, порт и пароли этого экземпляра; для проверки резервных копий `pg_dump` и `pg_restore` версии 16 должны быть в PATH.

На подготовленном компьютере откройте Ubuntu и выполните:

```bash
cd ~/SoMaA-tests
pg_isready -h 127.0.0.1 -p 15438
# Если выделенный тестовый кластер остановлен:
/usr/lib/postgresql/16/bin/pg_ctl -D "$PWD/.pgtest" status
# Для существующего кластера, только если он остановлен:
# /usr/lib/postgresql/16/bin/pg_ctl -D "$PWD/.pgtest" -l "$PWD/.venv/postgres.log" -o "-h 127.0.0.1 -p 15438 -k $PWD/.pgsocket" -w start
make gen-small gen-medium
make test ARGS="-q -rs"
```

В этой копии порт 15438 настроен в `.env`. В отдельном терминале тестов используйте её тестовые настройки; переменные из сеанса дашборда могут их переопределить. Для нового тестового стенда путь к кластеру и порт задаёт владелец. Генерация обновляет эталонный ключ. Тест T-70 самостоятельно строит снимок из `timeline/`. Прогон 4 декабря 2026 года: 860 тестов за 153,80 с, четыре предупреждения pandas, без ошибок и пропусков.

## Команды

| Команда | Что делает |
|---|---|
| `make oge-up` / `oge-load` / `oge-down` | локальный API ОГЭ и опрос / внеочередная загрузка / остановка с сохранением данных |
| `make niko-load` | импорт текущего снимка НИКО в работающий локальный стенд |
| `make up` | база, миграции и загрузчик по расписанию (источники — `config/platforms.yaml`) |
| `make dev` | то же плюс тестовый API; загрузчик берет данные из него |
| `make db-up` | только база и миграции |
| `make down` | остановить все (данные сохраняются) |
| `make db-reset` | удалить базу и создать заново (только при разработке!) |
| `make logs`, `make psql` | журналы сервисов, консоль SQL |
| `make gen-small` / `gen-medium` / `gen-large` | синтетические наборы в `data/generated/` |
| `make load-files DATA=data/generated/medium` | разовая загрузка набора из файлов |
| `make loader` | загрузчик на этом компьютере (Ctrl+C — остановка) |
| `make loader-mock` | загрузчик на этом компьютере из тестового API на localhost:8000 |
| `make mock-api` | тестовый API на http://localhost:8000 (снимок набора medium) |
| `make mock-replay SPEED=10` | тестовый API «проигрывает» экзамен в 10 раз быстрее |
| `make quality` | проверки качества (раздел 13 спецификации), отчет в `reports/` |
| `make backup` | одна резервная копия в `backups/` |
| `make restore FILE=backups/sma_….dump TARGET=sma_restore` | восстановить копию в новую базу |
| `make backup-service` | копии каждые 30 минут в фоне (на время экзамена) |
| `make rules` | расчет аналитики аномалий по базе, результаты — в схему `analytics` |
| `make dashboard` | дашборд Streamlit на http://localhost:8501 |
| `make teams` | страница «Команды» (контрольные точки и репозитории GitHub) |
| `make test`, `make test-backup`, `make cov` | тесты, тест копий в контейнере, покрытие |
| `make lint`, `make format` | проверить и поправить оформление кода |
| `make migrate` | применить новые миграции |

## Как устроено

| Папка | Что там |
|---|---|
| `db/migrations/` | SQL-схема: `001` схемы и права ролей, `002` core, `003` ops, `004` analytics и app, `005` витрины, `006` результаты аналитики и витрины для дашборда, `007` живой экран считает только действующие аномалии |
| `sma/contract.py` | описание формата данных платформ (формат v2) — одно на валидатор, генератор и тесты |
| `sma/loader/` | загрузчик: источники (файлы, HTTP), проверка, запись, планировщик |
| `sma/generator/` | генератор: население, модель Раша, версии записей во времени, закладка аномалий |
| `sma/reference/rules.py` | эталонные правила А1–А3, П1–П4 — только для самопроверки генератора |
| `sma/mockapi/` | тестовый API: снимок или воспроизведение экзамена, режимы сбоев |
| `sma/quality/` | проверки качества и отчет |
| `sma/backup/` | резервные копии и восстановление |
| `sma/sma_anomalies/` | правила аномалий А1–А3, П1–П4 и индекс (код аналитика) |
| `sma/analytics_job.py` | запуск аналитики: витрины → модуль аналитика → схема `analytics`; по расписанию его вызывает загрузчик |
| `dashboard/` | дашборд Streamlit: 8 страниц, вход пользователей ([README дашборда](dashboard/README.md)) |
| `visualization/` | контрольный расчет чисел графиков на pandas и страница «Команды» ([README](visualization/README.md)) |
| `config/` | платформы для загрузчика, профили генератора, параметры экзаменов |

Роли базы: `sma_owner` — миграции; `sma_loader` — загрузчик (пишет в core и ops, обновляет
витрины); `sma_reader` — только чтение core и mart (аналитики, Streamlit); `sma_app` —
чтение mart, запись analytics и app.

## Синтетические данные

`make gen-medium` создает в `data/generated/medium/`:

- `ege/`, `oge/`, `vpr/`, `niko/` — ответы API платформ в формате v2 (снимок после апелляций);
- `*/timeline/*.jsonl` — все версии записей во времени (для воспроизведения);
- `answer_key.json` — **ключ**: какие аномалии А1–А3, П1–П4 и ловушки заложены, где,
  и что нашли эталонные правила. По нему аналитик проверяет свои правила;
- `manifest.json` — параметры, seed, время экзамена, контрольные суммы.

Данные **синтетические**: шкалы и коды кодификатора условные. Одинаковые профиль и seed
дают побайтно одинаковые файлы.

**Репетиция экзамена:** `make db-reset` и `make gen-medium`, затем в одном терминале
`make mock-replay SPEED=10`, в другом — `make loader-mock`. Экзамен «идет» в 10 раз быстрее:
сессии начинаются, ответы появляются по мере «сдачи», потом приходят оценки экспертов.

## Подключение к реальной платформе

1. В `config/platforms.yaml` у платформы: `source: api`, `base_url:` — адрес платформы
   (без `/api/v1/analytics`), `token_env:` — имя переменной с токеном.
2. В `.env` вписать токен в эту переменную.
3. `make down && make up`, затем `make logs` — ошибки запросов видны в журнале
   и в `mart.data_freshness` (`last_error_reason`: `http_401` — неверный токен,
   `timeout`, `network`, `bad_json`, `no_wrapper`).
4. `make quality` — отклоненные записи с причинами: `ops.rejected_records`.

## Перезапуск во время экзамена (≤ 5 минут)

```bash
make down          # загрузчик дожидается конца текущей страницы и выходит
make up            # продолжает с водяных знаков: ничего не теряется и не дублируется
```

Проверка: `SELECT * FROM mart.data_freshness;` — `last_ok_at` обновляется, `lag_sec` < 120.
Перед экзаменом: `make backup-service` (копии каждые 30 минут), восстановление —
`make restore` (на наборе medium — секунды; норма — 10 минут).

## Если что-то не так

| Симптом | Что делать |
|---|---|
| `failed to connect to the docker API` | запустить Docker Desktop |
| `failed to resolve host 'db'` | команды запускать через `make` (он подставляет `localhost`) |
| порт 5432 занят | остановить другой PostgreSQL на этом компьютере |
| после смены набора данные загрузились не все | `make db-reset`, затем загрузить заново: водяные знаки старого набора отсекают записи нового |
| тесты: «Нет подключения к PostgreSQL» | `make db-up` |
| тест копий пропущен | на компьютере нет pg_dump 16 — `make test-backup` (в контейнере) |

### Живой экран

Живой экран показывает данные, только пока работает загрузчик (`make dev` или `make up`).
После разовой `make load-files` новых загрузок нет, и через 2 минуты экран предупреждает,
что загрузка задерживается. Так и должно быть.

| Симптом | Что делать |
|---|---|
| «Пока не подключены данные: оперативные аномалии» | код дашборда старше миграции 006 — обновить; витрины по умолчанию — `mart.anomalies` и др., переменные `SMA_DASHBOARD_*_VIEW` в `.env` не обязательны |
| счетчики А1–А3 нулевые, лента пустая | расчета аналитики еще не было: загрузчик запускает его, когда в базе появились сессии, затем раз в 10 минут; сразу — `make rules`. Проверка: `SELECT * FROM mart.analysis_runs` |
| сводка платформы не меняется после смены набора или перехода к `make mock-replay` | в `core.live_status` сводка не заменяется более ранней по `generated_at`, а время экзамена в replay раньше момента снимка. Перед репетицией — `make db-reset` |
| «Сводка старше 120 с» во время репетиции | в replay время сводки — модельное время экзамена (05.12.2026 с утра), а не настоящее; пока часы replay отстают от настоящих, экран считает сводку старой |
| «Нет сводки платформы» | загрузчик ни разу не получил `/live-status`: `SELECT * FROM mart.data_freshness WHERE endpoint = 'live-status'` — причина в `last_error_reason` |
| после обновления кода нет витрин или ошибки чтения | `make migrate` — применить новые миграции (сейчас последняя — `007`) |
