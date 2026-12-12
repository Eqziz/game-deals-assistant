# Game Deals Assistant

Веб-сервис сравнения скидок на игры из Steam, GOG, Epic Games Store, Xbox и других магазинов с поддержкой регионов и валют (`KZ / KZT` и `US / USD`), историей цен (SCD Type 2), отметкой «Исторический минимум», защитой от ложных скидок, уведомлениями в Telegram по `target_price` и автоматической мультиплатформенной синхронизацией библиотеки. Построен на `FastAPI`, `psycopg` (PostgreSQL), SQL-миграциях `app/migrations/` и статическом фронтенде `app/static/`, полностью совместим с Render Free tier.

## Основные возможности

- **Регионы и валюты (`KZ / KZT`, `US / USD`)**: переключение региона обновляет выдачу каталога, форматирование цен, историю цен и отметку «Исторический минимум» строго в рамках `(product, region, currency)` без смешивания валют. Денежные суммы хранятся как `BIGINT` в минимальных единицах (тиыны/центы, делитель 100); отсутствие цены (`NULL`) никогда не отображается как бесплатная раздача.
- **История цен (SCD Type 2) и «Исторический минимум»**: таблица `price_history` с полуоткрытыми интервалами `[valid_from, valid_to)`. При единственной точке наблюдения отображаются только цена и дата без выдуманной динамики; при двух и более точках строится ступенчатый SVG-график.
- **Защита от «ложных скидок»**: отслеживает повышение базовой цены (`regular_price`) в окне наблюдения перед распродажей и показывает предупреждение на карточке игры и в модальном окне истории цен.
- **Уведомления в Telegram по `target_price`**: привязка бота через deep-link `/start <token>` (webhook или `check-link`), фоновый воркер и endpoint `/api/alerts/check` (для ручного запуска или внешнего cron с `ALERTS_CRON_SECRET`). Перед отправкой выполняется финальная проверка актуальной цены, а `notification_log` гарантирует отсутствие дублей.
- **Мультиплатформенная библиотека**: вход через Google и привязка профилей (Steam, GOG, Epic Games, Xbox, Battle.net, itch.io, EA, Ubisoft Connect, PlayStation Network, Nintendo Switch). Интерфейс доступен на русском и английском языках.

## Локальный запуск

1. Установите Docker с Compose. Скопируйте `.env.example` в `.env` и заполните настройки из примера.
2. Зарегистрируйте OAuth-клиент Google типа Web application. Для локальной разработки укажите `PUBLIC_BASE_URL=http://localhost:8000` и разрешённый адрес возврата `http://localhost:8000/auth/callback`.
3. Для уведомлений в Telegram создайте бота через `@BotFather` и укажите `TELEGRAM_BOT_TOKEN` и `TELEGRAM_BOT_USERNAME` (при использовании webhook также `TELEGRAM_WEBHOOK_SECRET`, для внешнего cron — `ALERTS_CRON_SECRET`).
4. Запустите `docker compose up --build` и откройте http://localhost:8000.

Для запуска напрямую установите зависимости из `requirements.txt`, экспортируйте переменные окружения, задайте `DATABASE_URL` для PostgreSQL и выполните `python -m uvicorn app.main:app --port 8000`. Для `SESSION_SECRET` используйте случайное значение длиной не менее 32 символов:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## Проверки и изоляция тестовых данных

Для интеграционных тестов создайте отдельную базу PostgreSQL и задайте `TEST_DATABASE_URL` (тестовый пользователь должен иметь права создавать схемы). Фикстура `isolated_database` запускает каждый тестовый прогон во временной схеме `qa_<uuid>` и удаляет её после завершения, не затрагивая рабочую схему и данные продакшена.

```bash
python -m pip install pytest
python -m pytest -q
node --check app/static/script.js
```

## Выпуск в Render (Free tier)

Подключите репозиторий как Blueprint из `render.yaml` (`plan: free`, `runtime: docker`, `healthCheckPath: /api/ready`). Задайте предоставленный внешним PostgreSQL `DATABASE_URL` (включая TLS-параметры), `PUBLIC_BASE_URL` с публичным HTTPS-адресом сервиса, а также секреты Google OAuth и Telegram (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`, `TELEGRAM_WEBHOOK_SECRET`, `ALERTS_CRON_SECRET`).

При необходимости настройте webhook Telegram:
`https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/setWebhook?url=https://<your-app>.onrender.com/api/telegram/webhook&secret_token=<TELEGRAM_WEBHOOK_SECRET>`
или запускайте периодическую проверку по расписанию запросом `POST /api/alerts/check` с заголовком `X-Cron-Secret: <ALERTS_CRON_SECRET>` (внутри приложения также работает встроенный фоновый цикл с интервалом `PRICE_ALERT_INTERVAL_SECONDS`).

[Справочник API](API.md)
