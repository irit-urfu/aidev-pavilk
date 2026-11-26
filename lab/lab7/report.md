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

Команда `python -m unittest discover -s tests -v` в окружении Python 3.14.6 завершилась с кодом 1. Модуль найден, но импорт требуемой функции падает. В выводе `Ran 1 test` относится к ошибке загрузки тестового модуля.

```text
planning.test_cost (unittest.loader._FailedTest.planning.test_cost) ... ERROR

======================================================================
ERROR: planning.test_cost (unittest.loader._FailedTest.planning.test_cost)
----------------------------------------------------------------------
ImportError: Failed to import test module: planning.test_cost
Traceback (most recent call last):
  File "C:\Users\Pavel\AppData\Local\Programs\Python\Python314\Lib\unittest\loader.py", line 426, in _find_test_path
    module = self._get_module_from_name(name)
  File "C:\Users\Pavel\AppData\Local\Programs\Python\Python314\Lib\unittest\loader.py", line 367, in _get_module_from_name
    __import__(name)
    ~~~~~~~~~~^^^^^^
  File "D:\vibe_code\aidev-pavilk\tests\planning\test_cost.py", line 5, in <module>
    from apps.planning.cost import calculate_cost, Cost, PlaceForCost
ImportError: cannot import name 'calculate_cost' from 'apps.planning.cost' (D:\vibe_code\aidev-pavilk\apps\planning\cost.py)


----------------------------------------------------------------------
Ran 1 test in 0.000s

FAILED (errors=1)
```
