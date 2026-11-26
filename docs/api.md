# Контракты API

## Внутренний контракт расчёта для ДЗ 7

`apps.planning.cost.calculate_cost(*, currency, places, fixed_ids, active_count) -> Cost` принимает именованные аргументы из одного состояния поездки. Типы параметров и предусловия приведены в [модели данных](data-model.md#данные-расчёта-для-дз-7). Возвращает неизменяемый объект `Cost` с полями строки `Cost` из таблицы ниже. Поле `places` внутри Python — кортеж объектов `PlaceForCost` в порядке входных мест. HTTP-слой сериализует его в массив.

| Результат | Правило |
| --- | --- |
| `basis`, `places`, `per_person` | При непустом `fixed_ids` берутся только соответствующие места, `basis="fixed"` (ФТ-44). При пустом — все места, `basis="all"` (ФТ-45). `per_person` — сумма заданных цен. |
| `participant_count`, `per_group` | `participant_count` передаётся слоем чтения в `active_count` вместе с владельцем (ФТ-47). `per_group = per_person × participant_count` (ФТ-46). |
| `unpriced_count`, `currency` | `None` даёт нулевой вклад и увеличивает счётчик только среди выбранных мест (ФТ-49). Валюта передаётся из состояния поездки без конвертации. |

У функции нет собственных кодов ошибок. Права доступа и валидность данных обеспечивают вызывающий слой и таблицы поездки. За пределами предусловий результат не определён. Будущий `GET /api/v1/trips/{trip_id}/cost` описан ниже: без тела и параметров запроса, отвечает `200 Cost` при действующем членстве. Общие ошибки перечислены в разделе HTTP. Для ФТ-50 вызывающий слой должен передавать актуальное состояние на каждом чтении и после своих изменений поездки. В ДЗ 7 HTTP-маршрут и вызовы после команд описаны для интеграции.

## Контракт HTTP API

Все пути в таблицах относительно `/api/v1`. JSON UTF-8, имена полей `snake_case`, даты `YYYY-MM-DD`, временные метки ISO 8601 UTC, идентификаторы UUID. В примерах A, Б, П1, М1…М3 и Г1 означают UUID записей из [testing.md](testing.md#1-общие-исходные-данные), а не литералы для отправки. Схема хранения — [data-model.md](data-model.md).

## Общие правила

- Сессия в HttpOnly cookie. Для POST, PUT, PATCH, DELETE требуется CSRF-токен, полученный при открытии HTML-страницы и переданный в `X-CSRFToken`. Ответы API содержат JSON, кроме HTTP 204 без тела. Для приватных ответов и приглашений — `Cache-Control: no-store`.
- Маршрут проверяет сессию, членство в поездке и соответствие дочернего ресурса этой поездке. Роль владельца и авторство проверяются по записи в БД. Просмотр приглашения — единственное публичное чтение данных поездки, ответ содержит только название. Приватные пути не используют токен приглашения вместо сессии.
- GET только читает. POST создаёт ресурс или выполняет действие. PUT передаёт конечное состояние голоса или зафиксированного списка, PATCH изменяет перечисленные поля. В PATCH отсутствие поля сохраняет прежнее значение. NULL очищает необязательное поле. DELETE используется после подтверждения в браузере, если оно предусмотрено в design.md.
- Ошибка: `{"error":{"code":"INVALID_INPUT","message":"Проверьте поля","fields":{"title":"Укажите название"}}}`. `fields` присутствует только при ошибках полей. Браузер выбирает представление по коду и показывает текст. После сетевого сбоя при изменении сначала перечитывает состояние. Записи не повторяются автоматически.

## Типы ответа

| Тип | Поля |
| --- | --- |
| Account | `id, name`. Почта только в запросах аккаунта. |
| Trip | `id, title, start_date, end_date, destination, currency, created_at, role, is_fixed`. Роль `owner/companion`, валюта `RUB/USD/EUR`. |
| Member | `user_id, name, role`. Выдаются только действующие членства. |
| Place | `id, title, description, price, author_id, author_name, created_at, in_fixed_list, can_edit`. `price` целое или NULL. `description` пустое или NULL фронт скрывает. `can_edit` одинаково применяется к редактированию и удалению. |
| VoteTotals | `for_count, against_count`. |
| Poll | `id, started_at, status, places, can_vote, can_start, can_close`. Статус `active/closed`. `places` — массив `{place_id,title,for_count,against_count,my_choice}`. `my_choice` — `for/against/null`. Действия определяются с учётом роли, фиксации и наличия мест. |
| PollResults | `poll` и `voters_by_place`. Последнее — объект с ключами UUID мест и массивами `{user_id,name,choice}`. Не проголосовавшие в массив не входят. |
| Cost | `currency, basis, per_person, per_group, participant_count, unpriced_count, places`. `basis`: `fixed/all`. `places` — массив `{id,title,price}` из расчёта. Стоимость и счётчики — целые, нулевая цена не считается пропущенной. |
| Fixation | `is_fixed, fixed_ids, suggested_ids, places, cost`. У `places` элементы `{id,title,price,vote_totals}`, `vote_totals` равно NULL, если место не участвовало в последнем голосовании. При фиксации к редактированию предлагаются только просмотр и снятие. |

## Операции

`T` = `/trips/{trip_id}`, `M` = `T/places/{place_id}`, `G` = `T/polls/{poll_id}`. В таблице указаны специфичные ошибки. Общие ошибки сессии, прав и формата применяются ко всем соответствующим операциям.

| Метод и путь | Вход | Успех | ФТ и специфичные ошибки |
| --- | --- | --- | --- |
| POST `/account/register` | `email,password,name` | 201 Account и новая сессия | ФТ-1, 2, 56. `EMAIL_TAKEN`, `INVALID_INPUT`. |
| POST `/account/login` | `email,password` | 200 Account и новая сессия | ФТ-3, 4, НФТ-9. `BAD_CREDENTIALS`, `LOGIN_LIMIT`. |
| POST `/account/logout` | Пустое тело | 204, сессия удалена | ФТ-5, 57. Без действующей сессии также 204. |
| GET `/trips` | — | 200 `{trips: Trip[]}`, по дате создания от новых к старым | ФТ-9. |
| POST `/trips` | `title,start_date?,end_date?,destination?,currency?` | 201 Trip владельца | ФТ-6–8, 58. `INVALID_INPUT`. |
| GET `T` | — | 200 Trip с ролью текущего участника | ФТ-6, 7, 14, 27, 43. |
| PATCH `T` | Любые поля формы создания | 200 `{trip:Trip,cost:Cost}` | ФТ-7, 8, 10, 58. `OWNER_REQUIRED`, `INVALID_INPUT`. |
| DELETE `T` | — | 204 | ФТ-11. `OWNER_REQUIRED`. |
| GET `T/invitation` | — | 200 `{invite_url}` для кнопки копирования | ФТ-12. `OWNER_REQUIRED`. |
| GET `/invitations/{token}` | — | 200 `{title:"Казань"}` | ФТ-13, 59. `INVITATION_NOT_FOUND`. |
| POST `/invitations/{token}/join` | Пустое тело | 200 `{trip_id,role,already_member}` | ФТ-13–15, 19, 59. `TRIP_FULL`, `MEMBER_EXCLUDED`, `INVITATION_NOT_FOUND`. |
| GET `T/members` | — | 200 `{members:Member[]}`, владелец первым, затем имена | ФТ-16. |
| POST `T/members/self/leave` | Пустое тело | 204, перейти к списку поездок | ФТ-17, 18, 47, 60. `OWNER_CANNOT_LEAVE`. |
| POST `T/members/{user_id}/exclude` | Пустое тело | 200 `{members:Member[],cost:Cost}` | ФТ-17, 18, 47, 60. `OWNER_REQUIRED`, `OWNER_CANNOT_LEAVE`, `RESOURCE_NOT_FOUND`. Повтор по уже исключённому возвращает текущее состояние. |
| GET `T/places` | — | 200 `{places:Place[],cost:Cost}`, по времени добавления | ФТ-27, 43, 46. |
| POST `T/places` | `title,description?,price?` | 201 `{place:Place,cost:Cost}` | ФТ-20, 21, 26, 50, 58, 61. `INVALID_INPUT`, `PLACE_LIMIT`. |
| GET `M` | — | 200 Place | ФТ-28, 29, 60. `RESOURCE_NOT_FOUND`. |
| PATCH `M` | Любые поля формы места | 200 `{place:Place,cost:Cost}` | ФТ-21, 29, 50, 58, 60, 61. `PLACE_EDIT_FORBIDDEN`, `INVALID_INPUT`, `RESOURCE_NOT_FOUND`. |
| DELETE `M` | — | 200 `{is_fixed,cost:Cost}` | ФТ-29, 30, 50, 55, 60. `PLACE_EDIT_FORBIDDEN`, `RESOURCE_NOT_FOUND`. |
| GET `T/polls/latest` | — | 200 `{poll:Poll|null,can_start}` | ФТ-31, 35, 41, 54. |
| POST `T/polls` | `place_ids: UUID[]` | 201 Poll | ФТ-31, 33, 34, 54. `OWNER_REQUIRED`, `NO_PLACES_SELECTED`, `POLL_ACTIVE`, `FIXED_CANNOT_START`, `INVALID_PLACE_IDS`. |
| GET `G/results` | — | 200 PollResults | ФТ-18, 37, 52. `RESOURCE_NOT_FOUND`. |
| PUT `G/places/{place_id}/my-vote` | `choice: for/against/null` | 200 `{choice,totals:VoteTotals,cost:Cost}` | ФТ-31, 35, 36, 41, НФТ-4. `FIXED_CANNOT_VOTE`, `POLL_CLOSED`, `RESOURCE_NOT_FOUND`, `INVALID_INPUT`. |
| POST `G/close` | Пустое тело | 200 PollResults, в том числе при повторе | ФТ-52. `OWNER_REQUIRED`, `RESOURCE_NOT_FOUND`. |
| GET `T/fixation` | — | 200 Fixation, доступ у владельца | ФТ-39, 42, 55. `OWNER_REQUIRED`. |
| PUT `T/fixation` | `place_ids: UUID[]` | 200 Fixation | ФТ-39, 40, 43, 50. `OWNER_REQUIRED`, `NO_PLACES_SELECTED`, `INVALID_PLACE_IDS`, `ALREADY_FIXED` при попытке изменить действующий список без снятия. |
| DELETE `T/fixation` | — | 200 Fixation, в том числе если фиксации уже нет | ФТ-42, 43, 50. `OWNER_REQUIRED`. |
| GET `T/cost` | — | 200 Cost | ФТ-44–47, 49, 50. |

Регистрация по приглашению и вступление — последовательные операции. После входа браузер возвращается к своему URL приглашения и выполняет POST join. Аккаунт и сессия сохраняются при отказе join. Сервер не принимает произвольный URL возврата. Уже состоящий получает `already_member:true`, даже при 30 участниках. Для оставившего поездку возобновляется то же членство. Выход и исключение проверяют действующую фиксацию до очистки голосов.

Для запуска и фиксации передаются уникальные ID мест одной поездки. Неверные или чужие ID не раскрываются в ответе. Пустой список для этих команд отклоняется. Завершённое голосование остаётся закрытым при снятии фиксации. При фиксации ошибка ФТ-41 приоритетна для голосования, ФТ-54 — для запуска. Последовательность кликов в Э-8: выбрать `for`, выбрать `against` вместо него либо отправить `null` повторным нажатием выбранной кнопки. Одинаковые параллельные запросы с одним конечным значением дают один голос.

## Ошибки

| HTTP | Код | Текст интерфейса |
| --- | --- | --- |
| 400 | `INVALID_INPUT` | «Проверьте поля». Для полей: «Некорректная почта», «Укажите имя», «Пароль должен быть не короче 8 символов», «Слишком длинное значение», «Укажите название», «Дата окончания раньше даты начала», «Цена — целое число от 0 до 10 000 000». |
| 400 | `INVALID_PLACE_IDS` | «Список мест изменился. Обновите страницу» |
| 400 | `NO_PLACES_SELECTED` | «Отметьте хотя бы одно место» |
| 401 | `BAD_CREDENTIALS` / `AUTH_REQUIRED` | «Неверная почта или пароль» / «Войдите снова» |
| 403 | `TRIP_ACCESS_DENIED` / `OWNER_REQUIRED` | «У вас нет доступа к поездке» / «Это может сделать только владелец поездки» |
| 403 | `PLACE_EDIT_FORBIDDEN` | «Это может сделать только автор места или владелец поездки» |
| 403 | `MEMBER_EXCLUDED` / `CSRF_FAILED` | «Вы исключены из поездки» / «Обновите страницу и повторите действие» |
| 404 | `INVITATION_NOT_FOUND` / `RESOURCE_NOT_FOUND` | «Поездка не найдена» / текст ресурса, например «Место не найдено» |
| 409 | `EMAIL_TAKEN` / `TRIP_FULL` / `PLACE_LIMIT` | «Почта уже зарегистрирована» / «Поездка заполнена» / «В поездке уже 100 мест — это максимум» |
| 409 | `POLL_ACTIVE` / `POLL_CLOSED` | «Голосование уже идёт» / «Голосование завершено» |
| 409 | `FIXED_CANNOT_VOTE` / `FIXED_CANNOT_START` | «Список зафиксирован — голоса менять нельзя» / «Список зафиксирован — новое голосование запустить нельзя» |
| 409 | `ALREADY_FIXED` / `OWNER_CANNOT_LEAVE` | «Сначала снимите фиксацию» / «Владелец не может покинуть поездку» |
| 429 | `LOGIN_LIMIT` | «Слишком много попыток входа. Попробуйте через 15 минут» |
| 500 | `INTERNAL_ERROR` | Сообщение об ошибке загрузки или сохранения из design.md §2.2 |

## Пример С-1 на П1

```mermaid
sequenceDiagram
  actor A as Анна
  participant F as Браузер
  participant P as API
  A->>F: Регистрация
  F->>P: POST /account/register, затем GET /trips
  P-->>F: Account и сессия, затем пустой список
  F->>P: POST /trips
  P-->>F: Казань, роль owner
  F->>P: GET /trips/П1/invitation
  P-->>F: Ссылка-приглашение
  F->>P: POST /trips/П1/places
  P-->>F: Кремль, 500 ₽
  F->>P: POST /trips/П1/polls
  P-->>F: Г1 и выбранные места
  F->>P: GET и PUT /trips/П1/fixation
  P-->>F: Предотметки, затем Кремль и Кафе
  F->>P: GET /trips/П1/cost
  P-->>F: 500 ₽ на человека, 1500 ₽ на группу
```

В С-1.5 Анна может выбрать все три места. Для приведённых снимков Г1 запускается по Кремлю и Музею ИЗО, как задано в design.md.

```json
{
  "currency": "RUB",
  "basis": "fixed",
  "per_person": 500,
  "per_group": 1500,
  "participant_count": 3,
  "unpriced_count": 1,
  "places": [
    {"id": "М1", "title": "Кремль", "price": 500},
    {"id": "М3", "title": "Кафе", "price": null}
  ]
}
```

Действия без отдельных HTTP-операций: копирование полученного URL (ФТ-12), переходы и отображение ошибок ввода, скрытие незаполненных полей (ФТ-28), оформление фиксации (ФТ-43), обновление суммы из ответа (ФТ-50). У ФТ-57 нет отдельной кнопки: срок действия проверяется для всех закрытых операций. ФТ-18 и ФТ-55 — эффекты команд, а не доступные пользователю самостоятельные операции.
