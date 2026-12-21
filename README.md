# Разработка с помощью ИИ
**Преподаватель:** Шадрин Денис Борисович · ИРИТ-РТФ УрФУ · 2026/27, осенний семестр

## О курсе
Проходим жизненный цикл разработки — анализ, дизайн, проектирование, разработка, тестирование, развёртывание, сопровождение — и на каждом этапе учимся отдавать работу ИИ и проверять результат. К концу семестра в этом репозитории — ваши задания по учебному проекту, его спецификация, требования к качеству и правила для ИИ-агента.

## Начало работы
1. Репозиторий получен на https://ai-info.ru/?c=aidev (личный, приватный).
2. `git clone <ваш репозиторий>` и `cd` в него.
3. Нужны Git и браузер. Агента в IDE и облако подключим позже — инструкция будет в задании.
4. Проверка: `git status` — ветка `main`, рабочее дерево чистое.

## Структура репозитория
| Путь | Что там |
|---|---|
| `lab/labN/task.md` | задание N |
| `lab/labN/report.md` | ваш отчёт по заданию N |
| `docs/spec.md` | спецификация учебного проекта |
| `docs/nfr-checklist.md` | требования к качеству (нефункциональные) |
| `AGENTS.md` | правила проекта для ИИ-агента |

## Задания
| № | Задание | Срок |
|---|---|---|
| 0 | [Приложение одним промптом](lab/lab0/task.md) | 05.10.2026, 23:59 |
| 1 | [Приложение по техническому заданию](lab/lab1/task.md) | 12.10.2026, 23:59 |
| 2 | [Требования к сервису для путешественников](lab/lab2/task.md) | 18.10.2026, 23:59 |
| 3 | [Навыки для работы со спецификацией](lab/lab3/task.md) | 25.10.2026, 23:59 |
| 4 | [Макеты сервиса по спецификации](lab/lab4/task.md) | 01.11.2026, 23:59 |
| 5 | [Бизнес- и продуктовый анализ ТЗ, макеты в Figma через агента](lab/lab5/task.md) | 08.11.2026, 23:59 |

## Как выполнять и сдавать
Ветка `labN` → коммиты → Pull request в `main`, в описании `Closes #<номер задачи>`. Сдано в срок, если PR открыт до срока (время GitHub). Подробно — https://ai-info.ru


## Локальный запуск планировщика

Нужны Python 3.12 или новее и PostgreSQL 14 или новее. Для отдельной базы разработки администратор PostgreSQL может создать роль и базу командами в `psql`:

```sql
CREATE ROLE trip_planner LOGIN CREATEDB;
\password trip_planner
CREATE DATABASE trip_planner OWNER trip_planner;
```

`CREATEDB` нужно локальной роли, с которой Django создаёт отдельную тестовую БД. На стенде выдайте приложению доступ к его базе и задайте `TRIP_PLANNER_ALLOWED_HOSTS` со списком адресов через запятую. Секреты передаются через окружение.

Из корня репозитория в PowerShell 7:

```powershell
py -3 -m venv .venv
$labPython = ".\.venv\Scripts\python.exe"
& $labPython -m pip install -r requirements.txt

$env:PGHOST = "127.0.0.1"
$env:PGPORT = "5432"
$env:PGDATABASE = "trip_planner"
$env:PGUSER = "trip_planner"
$env:PGPASSWORD = Read-Host "Пароль роли PostgreSQL" -MaskInput
$env:TRIP_PLANNER_SECRET_KEY = & $labPython -c "import secrets; print(secrets.token_urlsafe(48))"
$env:TRIP_PLANNER_DEBUG = "1"

pg_isready -h $env:PGHOST -p $env:PGPORT
& $labPython manage.py check
& $labPython manage.py migrate
& $labPython manage.py makemigrations --check --dry-run
& $labPython manage.py test tests -v 2
& $labPython manage.py runserver
```

При локальном запуске `runserver` выдаёт статику в режиме `TRIP_PLANNER_DEBUG=1`. Переменные окружения задаются в том же сеансе, где запускается приложение.

### Проверка поездок

Откройте `http://127.0.0.1:8000/`, зарегистрируйте тестовый аккаунт, например `a@example.test`, и создайте поездку «Казань» с датами 01.12.2026–05.12.2026. Откройте карточку в «Моих поездках». В карточке доступны места, участники, голосование и стоимость. Чтобы изменить направление или валюту, откройте «Редактировать поездку» и сохраните изменения.

Отдельный прогон текущего среза — `python manage.py test tests.trips -v 2`. Шаги проверки, возможности версии и известные ограничения описаны в [отчёте ДЗ 10](lab/lab10/report.md).

### Проверка приглашений и участников

В карточке поездки откройте «Участники» и скопируйте ссылку. Откройте её в новом профиле браузера и зарегистрируйте второй тестовый аккаунт. После вступления проверьте состав поездки и появление карточки в списке попутчика. Для проверок исключения и выхода используйте два независимых сеанса. Отдельный прогон — `python manage.py test tests.trips.test_memberships -v 2`.

### Показ MVP

Используйте отдельную тестовую базу и три тестовых аккаунта, например
a@example.test, b@example.test и c@example.test. Зарегистрируйте владельца,
создайте поездку, пригласите попутчиков и добавьте места с ценой и без неё.
Проведите голосование, зафиксируйте часть мест, проверьте стоимость до и
после выхода участника, затем снимите фиксацию и удалите поездку.

Подробный [маршрут показа](lab/lab10/report.md#маршрут-показа) и известные
ограничения приведены в [отчёте ДЗ 10](lab/lab10/report.md). Локальный
runserver и учебный экземпляр за SSH предназначены для проверки, не для
публичного развёртывания.

Браузерная проверка: `node lab/lab10/check-mvp-browser.cjs` из корня.
Нужны Node.js, пакет Playwright и установленные Chrome и Firefox.
Если тестовый экземпляр уже поднят, задайте `LAB10_EXISTING_ORIGIN`
адресом только тестового экземпляра, например адресом локального
SSH-туннеля. Скрипт создаёт собственные тестовые аккаунты и поездки.

### Нагрузочная проверка ДЗ 10

Создайте **отдельную пустую** PostgreSQL-базу `trip_planner_lab10` и
подключитесь к ней по `127.0.0.1`. Остальные настройки берутся из раздела
локального запуска выше; оставьте `TRIP_PLANNER_DEBUG=1`. Из корня:
```powershell
$env:PGDATABASE = "trip_planner_lab10"
$env:LAB10_LOAD_DATA = Join-Path (Resolve-Path .venv) "lab10-load-data.json"
& .\.venv\Scripts\python.exe manage.py migrate
& .\.venv\Scripts\python.exe manage.py shell -c "exec(open('lab/lab10/seed-load.py', encoding='utf-8').read())"
& .\.venv\Scripts\python.exe -m pip install --no-deps --target .venv/lab10-wsgi-deps waitress==3.0.2
$env:PYTHONPATH = (Resolve-Path .venv/lab10-wsgi-deps).Path
& .\.venv\Scripts\python.exe lab/lab10/serve-load.py 58010
```
Во втором PowerShell из корня:
```powershell
$env:LAB10_ORIGIN = "http://127.0.0.1:58010"
$env:LAB10_LOAD_DATA = Join-Path (Resolve-Path .venv) "lab10-load-data.json"
k6 run --summary-export .venv/lab10-load-summary.json lab/lab10/check-load.js
```
Прогон длится 6 минут. Файл фикстур содержит временные тестовые сессии;
не добавляйте его в Git. Измерение использует Waitress с 16 рабочими потоками и переиспользованием соединений. После прогона остановите локальный сервер.
