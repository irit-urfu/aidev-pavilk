# ДЗ 7. Расчёт стоимости поездки

## Границы и проверка документов до разработки

ДЗ 6 вошло в `main` через PR №20. Ветка `lab7` создана после обновления `main`. Павел передал задание и существующие требования. Codex предложил выбрать расчёт стоимости и выполнил работу в этих границах. [PR ДЗ 6](https://github.com/irit-urfu/aidev-pavilk/pull/20)

- Сверили БП-7 и ФТ-44–47, ФТ-49–50 с Э-11 и данными П1. При фиксации Кремля и Кафе получается 500 ₽ на человека и 1 500 ₽ на троих, без фиксации — 1 500 ₽ и 4 500 ₽. После выхода Веры при фиксации на группу получается 1 000 ₽.
- До тестов уточнили границу между будущим сервисом Б-5 и чистой функцией. Функция принимает данные поездки и число действующих участников от сервиса. Это позволяет проверить формулу и повторный расчёт без настройки Django. Для ФТ-46, ФТ-47 и ФТ-49 проверяются данные ответа, для ФТ-50 — повторное вычисление по изменившемуся входу. HTTP, отображение и получение состава участников проверяются при интеграции.
- Сверили фиксированный и свободный список, цену 0 и отсутствие цены, порядок мест в ответе и границы модели. Описали публичную функцию в API, типы входа — в модели, ожидания — в таблице модульных проверок. План перед кодом — T-000 → T-001 с падающим тестовым коммитом → реализация → независимое ревью.
- ADR не добавляли. Для функции достаточно стандартной библиотеки Python, расчёт вычисляется из существующих сущностей. Стек монолита, хранение и формат HTTP из ДЗ 6 сохраняются.

[Архитектура](../../docs/architecture.md) · [API](../../docs/api.md) · [Модель](../../docs/data-model.md) · [Проверки](../../docs/testing.md) · [План](../../docs/tasks.md)

## T-000. Запуск окружения

На Windows команда `python` в исходном окружении указывала на заглушку WindowsApps. Codex нашёл установленный Python 3.14.6, создал `.venv` и проверил запуск через `.\.venv\Scripts\python.exe`. Дополнительных пакетов нет. При пустом наборе на этом этапе `unittest` вывел `Ran 0 tests` и `NO TESTS RAN`, возвращён код 5. Уточнили критерий T-000 по этому выводу.

## T-001. Первый запуск тестов до реализации

Команда `python -m unittest discover -s tests -v` в окружении Python 3.14.6 завершилась с кодом 1. Модуль найден, но импорт требуемой функции падает. В выводе `Ran 1 test` относится к ошибке загрузки тестового модуля. Абсолютные пути в трассировке сокращены. Тесты зафиксированы в коммите `0605561` до реализации.

```text
planning.test_cost (unittest.loader._FailedTest.planning.test_cost) ... ERROR

======================================================================
ERROR: planning.test_cost (unittest.loader._FailedTest.planning.test_cost)
----------------------------------------------------------------------
ImportError: Failed to import test module: planning.test_cost
Traceback (most recent call last):
  File "<Python>\Lib\unittest\loader.py", line 426, in _find_test_path
    module = self._get_module_from_name(name)
  File "<Python>\Lib\unittest\loader.py", line 367, in _get_module_from_name
    __import__(name)
    ~~~~~~~~~~^^^^^^
  File "tests\planning\test_cost.py", line 5, in <module>
    from apps.planning.cost import calculate_cost, Cost, PlaceForCost
ImportError: cannot import name 'calculate_cost' from 'apps.planning.cost' (apps\planning\cost.py)


----------------------------------------------------------------------
Ran 1 test in 0.000s

FAILED (errors=1)
```

## Запросы и распределение работы

Павел передал текст задания. В нём указана последовательность «Сначала получите тесты» и «Реализуйте компонент тем же пишущим агентом». Codex выбрал расчёт стоимости, подготовил документы и работал по текстам [T-000](../../tasks/T-000.md) и [T-001](../../tasks/T-001.md). Эти файлы содержат задания для обоих этапов. Разработку и постановку выполняла одна сессия. Для проверки открыта отдельная сессия без правок.

Запрос на независимое ревью, с сокращёнными путями:

> Сверь ФТ-44–47, 49–50, БП-7, Э-11 и П1, новые разделы архитектуры, API, модели и проверок, T-001 с diff, тестами и кодом. Проверь, предшествуют ли тесты реализации, нет ли формальных тестов-заглушек, ожиданий под код или пробелов в контракте. Покажи конкретные замечания с приоритетом или явно зафиксируй их отсутствие, обозначь границы проверки. Ничего не редактируй, не коммить.

## Независимое ревью и исправление

Ревьюер в отдельной сессии сверил реализацию с требованиями, запустил девять исходных тестов и подтвердил, что тесты из `0605561` падают из-за отсутствия `calculate_cost`. Все тесты вызывают публичную функцию, а суммы и счётчики в ожиданиях заданы явно. В реализации замечаний в границах T-001 не найдено.

Ревьюер проверил две ошибочные подстановки в памяти. Исходные тесты пропускали сортировку результата по UUID и ограничение счётчика мест без цены до одного. Пишущий агент добавил в таблицу проверок и в тесты один случай с двумя выбранными местами без цены и входным порядком, отличным от порядка UUID. В повторной проверке обе ошибочные подстановки по отдельности вызвали падение нового теста. Реализация осталась прежней.

## Итоговый запуск

В корне проекта, Python 3.14.6 в активированном окружении:

```text
python -m unittest discover -s tests -v
```

Полный вывод, код завершения 0:

```text
test_empty_trip_keeps_currency_and_counts_owner (planning.test_cost.CalculateCostTests.test_empty_trip_keeps_currency_and_counts_owner) ... ok
test_fixed_list_includes_only_selected_places (planning.test_cost.CalculateCostTests.test_fixed_list_includes_only_selected_places) ... ok
test_fixed_places_keep_input_order_and_count_each_missing_price (planning.test_cost.CalculateCostTests.test_fixed_places_keep_input_order_and_count_each_missing_price) ... ok
test_recalculates_after_list_is_fixed (planning.test_cost.CalculateCostTests.test_recalculates_after_list_is_fixed) ... ok
test_recalculates_after_participant_leaves (planning.test_cost.CalculateCostTests.test_recalculates_after_participant_leaves) ... ok
test_recalculates_after_place_is_added (planning.test_cost.CalculateCostTests.test_recalculates_after_place_is_added) ... ok
test_recalculates_after_price_changes (planning.test_cost.CalculateCostTests.test_recalculates_after_price_changes) ... ok
test_supports_maximum_price_places_and_participants (planning.test_cost.CalculateCostTests.test_supports_maximum_price_places_and_participants) ... ok
test_without_fixation_includes_all_places (planning.test_cost.CalculateCostTests.test_without_fixation_includes_all_places) ... ok
test_zero_price_is_set_and_unselected_unpriced_place_is_excluded (planning.test_cost.CalculateCostTests.test_zero_price_is_set_and_unselected_unpriced_place_is_excluded) ... ok

----------------------------------------------------------------------
Ran 10 tests in 0.001s

OK
```

## Сбои и границы

- Сетевой запрос GitHub в песочнице упирался в DNS. На запуске с сетевым доступом GitHub подтвердил открытый PR ДЗ 6. При первой попытке слияния GitHub отклонил сокращённый SHA. Повтор с полным SHA прошёл.
- Дополнительная проба на встроенном в pgAdmin интерпретаторе Python 3.13 не загрузила пакет из корня репозитория. Основной прогон выполнен на обычном Python 3.14.6 в `.venv`.
- Подключение к Django и PostgreSQL, HTTP-обработчик, проверка членства, обновление экранов, команды изменения и выкладка остаются за рамками T-001. Модуль получает число действующих участников, которое на этапе интеграции рассчитает вызывающий слой.

## Время и расход

От чтения задания до итогового прогона прошло около шести минут по отметкам инструментов. Токены и нейрокредиты для этой работы сессия не показала.
