# HTTP API

Цены хранятся в PostgreSQL как неотрицательные целые `BIGINT` в минимальных единицах валюты (центы для USD, тиыны для KZT; делитель 100) и не смешиваются между регионами и валютами. Отсутствующая цена передаётся как `null` и не приравнивается к `0` (бесплатной раздаче). Поддерживаются регионы `US` (`USD`) и `KZ` (`KZT`). Интерактивная схема доступна по адресу `/docs`.

## Доступ и сессия

| Метод и путь | Результат |
| --- | --- |
| `GET /api/health`, `GET /api/ready` | Готовность приложения и PostgreSQL. При недоступной базе возвращает HTTP 503. |
| `GET /api/me` | Для гостя `{"authenticated":false,"user":null}`. После входа объект `user` содержит `name` и `email`. |
| `GET /auth/login?next=/` | Начало входа через Google. Параметр возврата допускает локальный путь. |
| `GET /auth/callback` | Проверка ответа Google, создание сессии и возврат в приложение. |
| `POST /auth/logout` | Отзыв текущей сессии. |

Для личных данных требуется действующая cookie сессии. Браузер передаёт её автоматически. Мутации с cookie требуют подтверждения того же источника запроса (кроме публичного webhook Telegram и вызова с заголовком `X-Cron-Secret`). Отсутствующая или истёкшая сессия на личных маршрутах даёт HTTP 401.

## Каталог

`GET /api/stores` возвращает `featured` и `all` со списком всех 10 поддерживаемых магазинов (`steam`, `gog`, `epic`, `xbox`, `playstation`, `nintendo`, `ea`, `ubisoft`, `battlenet`, `itch`). `GET /api/deals` возвращает `deals`, `next_page` и `unavailable_stores`. Значение `next_page: null` означает конец выдачи.

| Параметры | Назначение |
| --- | --- |
| `region`, `currency` | Регион (`US`, `KZ`) и валюта (`USD`, `KZT`). По умолчанию `US` / `USD`. Несовместимые или неизвестные значения дают HTTP 400. |
| `store_id`, `source` | Идентификатор магазина (`steam`, `gog`, `epic`, `xbox`, `playstation`, `nintendo`, `ea`, `ubisoft`, `battlenet`, `itch`) или пустое значение для объединённой выдачи. В регионе `KZ` выбор поддерживается для региональных витрин (`steam`, `epic`, `xbox`, `gog`), при этом цены строго фильтруются по запрошенной валюте. |
| `title` | Поиск по названию игры. |
| `min_discount`, `max_discount` | Границы скидки в процентах от 0 до 100. По умолчанию 10 и 100. |
| `max_price`, `free_only` | Верхняя граница цены (в единицах выбранной валюты) или только явные бесплатные предложения (`sale_price_minor == 0`, без `null`). |
| `hide_owned` | Скрыть игры из синхронизированной мультиплатформенной библиотеки пользователя. |
| `page`, `page_size` | Начальная страница 0. От 1 до 100 предложений за запрос. |

Каждое предложение содержит:
- `title`, `store_id`, `store_name`, `platform_game_id`, `deal_url`, `thumb`, `steam_app_id`, `source`, `owned`, `is_favorite`;
- `region`, `currency`, `sale_price_minor`, `normal_price_minor`, `sale_price`, `normal_price`, `savings`;
- `product_id`, `historical_low_minor`, `historical_low`, `is_historical_low`, `false_discount`, `false_discount_details`.

## История цен (SCD Type 2) и защита от ложных скидок

История цен хранится в таблице `price_history` с полуоткрытыми интервалами `[valid_from, valid_to)` в разрезе `(product_id, region, currency)`. При изменении итоговой цены, базовой цены (`regular_price`) или процента скидки текущий интервал закрывается и открывается новый; неизменные и устаревшие наблюдения не создают дублей.

| Метод и путь | Назначение |
| --- | --- |
| `GET /api/products/{product_id}/price-history` | История цен конкретного товара. Параметры: `region` (по умолчанию `US`), `currency` (опционально). |
| `GET /api/price-history` | Поиск истории цен по `store_id`, `external_id`, `deal_url`, `region`, `currency`. |

Ответ содержит `product_id`, `region`, `currency`, `points` (`final_price_minor`, `regular_price_minor`, `final_price`, `regular_price`, `discount_percent`, `valid_from`, `valid_to`), `point_count`, `single_point`, `historical_low_minor`, `historical_low`, `is_historical_low`, `false_discount` и `false_discount_details`. Если `point_count === 1` (`single_point: true`), UI отображает только единственную цену и дату наблюдения без графика динамики. Предупреждение `false_discount` срабатывает, если в окне наблюдения (90 дней) перед текущей скидкой базовая цена (`regular_price`) была повышена.

## Избранное, профили и синхронизированная библиотека

| Метод и путь | Назначение |
| --- | --- |
| `GET /api/favorites` | Избранное текущего аккаунта с полями `region`, `currency`, `product_id`, `sale_price_minor`, `normal_price_minor`, `target_price_minor` и совместимыми полями `sale_price`, `normal_price`, `target_price`. |
| `POST /api/favorites` | Сохранить или обновить предложение (уникальность по `(user_id, deal_url, region, currency)`). Отклоняет предложения без цены (`HTTP 422`). |
| `DELETE /api/favorites/{id}` | Удалить предложение по идентификатору. |
| `POST /api/favorites/delete-by-url` | Удалить по `deal_url` (и опциональным `region`, `currency`). |
| `GET /api/accounts/providers` | Доступные игровые платформы (`steam`, `epic`, `gog`, `xbox`, `battlenet`, `itch`, `ea`, `ubisoft`, `playstation`, `nintendo`), режим подключения (`openid`, `oauth`, `profile`) и статус автосинхронизации. |
| `POST /api/accounts/{platform}/connect` | Начать верифицированную привязку профиля (OpenID 2.0 для Steam, OAuth 2.0 для остальных платформ при настроенных ключах). После подтверждения библиотека синхронизируется автоматически. |
| `POST /api/accounts/{platform}/profile` | Привязать профиль по нику, ID или ссылке (`identifier`), если для площадки не настроены OAuth-ключи. |
| `GET /api/accounts` | Подключённые игровые профили, число синхронизированных игр, `last_synced_at` и статус `sync_error` (без раскрытия токенов). |
| `POST /api/accounts/{platform}/sync` | Принудительно синхронизировать библиотеку конкретной привязанной платформы. |
| `DELETE /api/accounts/{id}` | Отвязать игровой профиль и удалить синхронизированные игры этой платформы из библиотеки. |
| `GET /api/owned-games` | Объединённая библиотека игр со всех подключённых платформ текущего пользователя. |
| `POST /api/library/sync` | Синхронизировать все подключённые платформы пользователя (необязательное поле `if_stale_seconds`). |

## Уведомления в Telegram

| Метод и путь | Назначение |
| --- | --- |
| `GET /api/notifications/telegram` | Статус привязки Telegram текущего пользователя (`connected`, `username`, `connected_at`). |
| `POST /api/notifications/telegram/link` | Создать одноразовый токен привязки (TTL 15 минут) и получить `deep_link` / команду `/start <token>`. |
| `POST /api/notifications/telegram/check-link` | Проверить привязку через `getUpdates` Telegram Bot API (для локальной работы или без webhook). |
| `DELETE /api/notifications/telegram` | Отвязать Telegram-аккаунт текущего пользователя. |
| `POST /api/telegram/webhook` | Webhook Telegram Bot API для обработки `/start <token>`. При заданном `TELEGRAM_WEBHOOK_SECRET` проверяет заголовок `X-Telegram-Bot-Api-Secret-Token`. |
| `POST /api/alerts/check` | Запустить проверку `target_price` для текущего авторизованного пользователя или для всех пользователей при передаче заголовка `X-Cron-Secret`, совпадающего с `ALERTS_CRON_SECRET`. Перед отправкой проверяет актуальную цену и дедуплицирует события в `notification_log`. |
