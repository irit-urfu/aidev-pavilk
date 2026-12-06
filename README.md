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
