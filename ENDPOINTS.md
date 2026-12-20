# Эндпоинты PaintRent

При запуске через Docker Compose базовый адрес — `http://localhost`. Если задан `HTTP_PORT`, используй `http://localhost:<порт>`. Пути в таблицах указаны целиком. Значения в фигурных скобках нужно заменить на реальные ID, число или токен приглашения.

Для маршрутов с указанной ролью добавь заголовок `Authorization: Bearer <access_token>`. Токены можно получить через регистрацию или вход.

## Регистрация и вход

| Метод | Путь | Краткое описание |
|---|---|---|
| POST | `/api/v1/auth/signup` | Регистрирует клиента или партнёра и возвращает пару токенов. |
| POST | `/api/v1/auth/signup/{temp_link}` | Регистрирует администратора по одноразовому токену из приглашения. Возвращает пару токенов. |
| POST | `/api/v1/auth/login` | Проверяет email и пароль, возвращает access- и refresh-токены. |
| POST | `/api/v1/auth/refresh` | Принимает refresh-токен и выдаёт новую пару токенов. |
| DELETE | `/api/v1/auth/account` | Удаляет аккаунт клиента или партнёра и его refresh-токены по email и паролю. При удалении всех данных сначала удали профиль в Gateway. |
| POST | `/api/v1/invite/admin` | Создаёт ссылку для регистрации администратора. Доступ `ADMIN`, срок действия 24 часа. |

## Профили

| Метод | Путь | Роль | Краткое описание |
|---|---|---|---|
| POST | `/api/v1/clients/profile` | CLIENT | Создаёт профиль текущего клиента после регистрации. |
| GET | `/api/v1/clients/profile` | CLIENT | Возвращает профиль текущего клиента. |
| PATCH | `/api/v1/clients/profile` | CLIENT | Обновляет поля профиля текущего клиента. |
| DELETE | `/api/v1/clients/profile` | CLIENT | Удаляет свой профиль и корзину после удаления заказов. |
| POST | `/api/v1/partners/profile` | PARTNER | Создаёт профиль текущего партнёра после регистрации. |
| GET | `/api/v1/partners/profile` | PARTNER | Возвращает профиль текущего партнёра. |
| PATCH | `/api/v1/partners/profile` | PARTNER | Обновляет поля профиля текущего партнёра. |
| DELETE | `/api/v1/partners/profile` | PARTNER | Удаляет свой профиль после удаления картин. |

## Картины и изображения

| Метод | Путь | Роль | Краткое описание |
|---|---|---|---|
| GET | `/api/v1/paintings/` | Без токена | Возвращает каталог доступных картин. |
| GET | `/api/v1/paintings/recomendation/{count}` | Без токена | Возвращает до `count` рекомендованных картин. Gateway вызывает сервис рекомендаций по gRPC. |
| GET | `/api/v1/paintings/my` | PARTNER, ADMIN | Запрашивает картины текущего пользователя. |
| GET | `/api/v1/paintings/{painting_id}` | Без токена | Возвращает карточку картины по ID. |
| POST | `/api/v1/paintings/` | PARTNER, ADMIN | Добавляет картину в каталог. |
| PATCH | `/api/v1/paintings/{painting_id}` | PARTNER, ADMIN | Обновляет данные картины. |
| DELETE | `/api/v1/paintings/{painting_id}` | Владелец, ADMIN | Удаляет картину, если на неё нет ссылок из заказов. |
| POST | `/api/v1/media/upload` | PARTNER, ADMIN | Принимает изображение в поле `file` формы `multipart/form-data` и возвращает URL. |
| GET | `/static/paintings/{filename}` | Без токена | Отдаёт загруженное изображение через Nginx. |

Путь рекомендаций в коде написан как `recomendation`, с одной буквой `m`.

## Корзина

Все маршруты корзины требуют роль `CLIENT`.

| Метод | Путь | Краткое описание |
|---|---|---|
| GET | `/api/v1/cart/` | Возвращает корзину текущего клиента. |
| POST | `/api/v1/cart/items` | Добавляет картину в корзину. |
| DELETE | `/api/v1/cart/items/{item_id}` | Удаляет позицию по ID позиции корзины. |
| DELETE | `/api/v1/cart/` | Очищает корзину текущего клиента. |

## Заказы

| Метод | Путь | Роль | Краткое описание |
|---|---|---|---|
| POST | `/api/v1/orders/form` | CLIENT | Формирует заказ из корзины. Заказ и его позиции сразу получают статус `PAID`, партнёрам отправляется уведомление. |
| GET | `/api/v1/orders/my` | CLIENT | Возвращает заказы текущего клиента. |
| PATCH | `/api/v1/orders/{order_id}/cancel` | CLIENT, ADMIN | Переводит старый неоплаченный заказ в статус `CANCELED`. |
| DELETE | `/api/v1/orders/{order_id}` | Владелец, ADMIN | Удаляет отменённый заказ вместе с его позициями. |
| POST | `/api/v1/orders/{order_id}/test-reset` | Владелец (CLIENT) | Сбрасывает заказ и возвращает картины в каталог при `ENABLE_TEST_ORDER_RESET=true`. Эта настройка нужна для повторного прогона коллекции Lab 4 и по умолчанию выключена. |

## Уведомления партнёров

Подключитесь к `/api/v1/notifications/ws` по WebSocket и отправьте первым сообщением JSON с действующим access token партнёра.

```json
{"token":"<access_token>"}
```

Сервис отправляет `order.paid` партнёрам, которые подключены на момент обработки события. Уведомление содержит `type`, `order_id`, `customer_id`, `customer_full_name` и `painting_ids` с картинами текущего партнёра. При переподключении партнёр получает новые уведомления с момента подписки. Когда срок действия токена истекает, сервер закрывает соединение с кодом `1008`.

## Документация и служебные маршруты

| Где доступен | Метод и путь | Краткое описание |
|---|---|---|
| Через Nginx | `GET /api/v1/docs` | Swagger UI для Gateway. `GET /docs` перенаправляет сюда. |
| Через Nginx | `GET /api/v1/openapi.json` | OpenAPI-схема Gateway. `GET /openapi.json` перенаправляет сюда. |
| Напрямую в Gateway | `GET /db-check` | Выполняет `SELECT 1` для проверки связи с PostgreSQL. В текущем Compose доступен внутри сети по `http://gateway:8000/db-check`. |
| Напрямую в Gateway | `GET /redoc`, `GET /docs/oauth2-redirect` | ReDoc и служебный маршрут Swagger для OAuth2. |
| Напрямую в Auth | `GET /docs`, `GET /redoc`, `GET /openapi.json`, `GET /docs/oauth2-redirect` | Документация, схема Auth и служебный маршрут Swagger. В текущем Compose внутренний адрес Auth — `http://auth:8001`. |

Роутер `/admin/paintings/` объявлен в коде Gateway, но не подключён к приложению.

## Внутренний gRPC

| Адрес в Compose | Метод | Краткое описание |
|---|---|---|
| `recommendation:8002` | `rec_service.RecommendationService/GetRecommendation` | Принимает список ID картин и нужное количество. Возвращает список выбранных ID. |
