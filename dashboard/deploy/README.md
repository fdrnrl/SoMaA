# Локальный стенд дашборда в Ubuntu/WSL с запуском из Windows

Для текущего стенда команд (`Ubuntu-24.04`, ОГЭ на 8011, база ОГЭ и НИКО на 15439) используйте [команды запуска и загрузки](../../README.md) и [подключение дашборда](../README.md#стенд-огэ-и-нико). Ниже описан другой стенд, который запускает генератор и mock API в Docker Compose и подключает дашборд к 15432. Его Windows-лаунчер обращается к дистрибутиву с точным именем `Ubuntu`; список имён показывает `wsl -l -v`.


Для тех, кто работает в Windows: проект живет в отдельной Linux-копии в Ubuntu (WSL2),
а запускается и останавливается двойным щелчком из Windows. Установка WSL2, Docker Desktop
и инструментов — раздел «Windows» в README проекта. Дашборд использует обычный вход
через app.users; тестовый `tests/dashboard/browser_app.py` здесь не запускается.

| Компонент | Адрес |
|---|---|
| Дашборд | http://localhost:8501 |
| PostgreSQL 16.4 стенда | 127.0.0.1:15432, база sma |
| Тестовый API | 127.0.0.1:8000 |

База стенда слушает порт 15432, а не 5432, чтобы не мешать PostgreSQL, установленному
в Windows: порт меняет `compose.local.yml` через COMPOSE_FILE, имя проекта Docker Compose —
somaa-local. Порты около 55432 могут попасть в зарезервированный Windows диапазон.

## Настройка

Linux-копия по умолчанию — путь `RUNTIME` в `local.py`. Свой путь (внутри домашней папки
Linux) задается переменной окружения Windows `SOMAA_LOCAL_RUNTIME`, например
`/home/<имя>/SoMaA-local`. `local.py` обращается к дистрибутиву WSL с именем `Ubuntu`.

```powershell
python -B dashboard/deploy/local.py sync     # скопировать проект в Linux-копию
```

`sync` копирует рабочее дерево Windows (в том числе незакоммиченные изменения), при первом
запуске создает в копии `.env` со случайными паролями ролей и токенами (права 600, в Docker
build не попадает), сохраняет уже существующие `.env`, сгенерированные данные и кэш
`visualization/cache/`. Папки `dashboard/.local/`, `.venv`, `artifacts` не копируются.
Затем один раз в терминале Ubuntu в папке копии: `make install` и `make gen-medium`.

## Управление

- Двойной щелчок по `start.cmd` — запустить сервисы и открыть браузер.
- `stop.cmd` — остановить приложение и его контейнеры; том базы сохраняется.
- Или из терминала в корне проекта:

```powershell
python -B dashboard/deploy/local.py start
python -B dashboard/deploy/local.py status
python -B dashboard/deploy/local.py stop
```

`start` ждет Docker в Ubuntu (до 3 минут), запускает `start.sh` — `make dev` (база,
миграции, загрузчик, тестовый API) и Streamlit — и ждет ответа дашборда (до 10 минут:
первая сборка образов идет дольше). При ошибке выводится код выхода и путь к журналу
`%LOCALAPPDATA%\SoMaA-local\application.log`. Не запускайте несколько копий команды
одновременно. Журнал Streamlit — `.local-run/dashboard.log` в Linux-копии.

## Первый администратор

Аккаунт при запуске автоматически не создается. На пустой базе — из Windows,
в интерактивном терминале (пароль вводится скрыто и никуда не сохраняется):

```powershell
wsl.exe -d Ubuntu --cd <путь Linux-копии> --exec env SMA_DB_HOST=127.0.0.1 SMA_DB_PORT=15432 .venv/bin/python -B -m dashboard.manage_users bootstrap-admin --login admin
```

Не храните пароль в файлах проекта. Если нужно записать его локально — только
в `dashboard/.local/` (исключена из Git и из Linux-копии) и с правами только для своей
учетной записи Windows. Сеанс завершается после 30 минут бездействия.

## Если изменены файлы в VS Code

```powershell
python -B dashboard/deploy/local.py stop
python -B dashboard/deploy/local.py sync
python -B dashboard/deploy/local.py start
```

Новые миграции (например, `007`) применяются при `start`: `make dev` запускает сервис
migrate. Новые зависимости из requirements.txt нужно отдельно установить в Linux-копии
(`make install`): синхронизация кода их не ставит.

## Данные и ограничения

- `make dev` загружает набор medium через тестовый API в режиме снимка after_appeal —
  завершенный экзамен, поэтому счетчики живого экрана не меняются. Репетиция «живого»
  экзамена — `make mock-replay` и `make loader-mock` (README проекта, раздел «Живой экран»).
- Данные помечены как синтетические (`SMA_DASHBOARD_SYNTHETIC=true` в `start.sh`).
- Результаты аналитики считает `sma/analytics_job.py` (загрузчик — по расписанию,
  вручную — `make rules`); дашборд читает их из `mart.anomalies`, `mart.analysis_runs`,
  `mart.school_index`, `mart.p1_groups`. Ключ генератора результаты не подменяет.
- HTTPS и внешний доступ не настраиваются: стенд только для просмотра на своем компьютере.
- Результаты проверки маршрутов при первом развертывании (12.11.2026) — `verification.json`.
