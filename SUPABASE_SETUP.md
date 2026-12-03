# Подключение Studyous к Supabase PostgreSQL

Подготовлены только локальные файлы. Удалённая база не изменялась. OAuth и Supabase Auth не добавлены: аккаунты, JWT, роли и проверки доступа остаются в существующем FastAPI. `public.users` — пользователи Studyous, а не `auth.users` Supabase.

1. Создайте новый проект Supabase. В **SQL Editor** вставьте весь `supabase_schema.sql` и выполните от имени `postgres`. Скрипт создаёт 19 таблиц (включая метаданные Alembic), ограничения, индексы, RLS и запрещающие политики. Пользовательских функций и триггеров в текущей схеме нет. Скрипт предназначен для пустой базы: повторное выполнение завершится ошибкой и откатится, существующие таблицы он не удаляет.
2. Откройте **Connect → Session pooler**. Скопируйте PostgreSQL URI в серверную переменную `DATABASE_URL`, добавьте `?sslmode=require`. Пароль в URI должен быть URL-encoded. Поддерживаются `postgres://`, `postgresql://` и `postgresql+psycopg://`. Если инфраструктура поддерживает IPv6, можно использовать Direct connection. Для проверки сертификата настройте `sslmode=verify-full` и `sslrootcert` согласно документации Supabase.
3. Задайте серверные переменные из `.env.example`: `DATABASE_URL`, случайный `JWT_SECRET` (32+ символа), `FRONTEND_URL` с точным HTTPS-доменом сайта, `COOKIE_SECURE=true`, `COOKIE_SAMESITE=none`. Файлы сохраняются в Supabase Storage; дополнительно выполните `supabase_storage.sql` и задайте серверный Storage key. См. `DEPLOYMENT.md`.
4. Запустите существующий backend с одним worker: `alembic -c backend/alembic.ini upgrade head`, затем `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1`. Нужен `PYTHONPATH=backend`. На базе, созданной SQL-файлом, Alembic уже отмечен актуальной версией. Для существующей базы применяйте миграции, а не SQL-снимок.
5. Таблицы и записи можно смотреть в Supabase **Table Editor**, отзывы — в `feedback`, пользователей — в `users`.

## Ключи и доступ

Для PostgreSQL сервер подключается через SQLAlchemy и `DATABASE_URL`. Для Storage нужны `SUPABASE_URL` и один из серверных ключей: `SUPABASE_SECRET_KEY` или `SUPABASE_SERVICE_ROLE_KEY`. `SUPABASE_ANON_KEY` не используется. Не добавляйте `VITE_` к секретам: такие переменные попадают в браузерную сборку. Пароль БД, `JWT_SECRET`, ключ AI и Storage key должны оставаться только на backend.

RLS включён на всех таблицах; для `PUBLIC` установлены запрещающие политики, привилегии отозваны у `PUBLIC` и существующих ролей Supabase `anon`, `authenticated`, `service_role`. Публичный Data API не используется. FastAPI подключается как владелец таблиц `postgres`, который обходит RLS, и проверяет JWT, роль, владельца записи и членство в комнате. Не используйте браузерный Supabase-клиент с этим SQL без отдельной реализации авторизации и новых политик.

Этот файл содержит **схему**, а не копию локальных пользователей/отзывов. Для переноса записей и файлов подготовлен `scripts/export_supabase_data.py`: он создаёт приватную папку `private_exports/studyous_…/` с проверенным `supabase_data.sql`, архивом файлов и `IMPORT.md`. Выполните SQL данных после схемы, только пока целевые таблицы пустые. Если `.env` уже переключён на Supabase, используйте `.venv\Scripts\python.exe scripts\export_supabase_data.py --local` для экспорта прежней локальной базы с паролем из `POSTGRES_PASSWORD`. Экспорт проверяет каждую строку восстановлением в отдельную локальную БД. Данные исключены из Git и Docker; токены входа и технические rate limits не переносятся.

## Проверки

```powershell
# Обычная frontend-сборка из корня проекта
npm run build --prefix frontend
# Проверка исходников, public и сборки на приватные ключи
.venv\Scripts\python.exe scripts\check_frontend_secrets.py
# Восстановление SQL и проверка RLS в отдельной локальной БД
.venv\Scripts\python.exe scripts\check_supabase_schema.py
# Перегенерировать снимок после новых миграций (только локальная PostgreSQL)
.venv\Scripts\python.exe scripts\export_supabase_schema.py
```

SQL-запросы приложения используют параметры SQLAlchemy; пользовательский ввод не вставляется в SQL-строки. Отдельный интеграционный сценарий проверяет SQL-подобные строки и изоляцию владельцев. Проверка ключей ищет известные форматы и реальные приватные значения из локального `.env`; это не формальное доказательство отсутствия всех возможных секретов.

Текущий деплой раздельный: frontend на Vercel, FastAPI/WebSocket на Render, файлы в Supabase Storage. Инструкция, переменные и миграция файлов — в `DEPLOYMENT.md`.

Официальные источники: [подключение PostgreSQL](https://supabase.com/docs/guides/database/connecting-to-postgres), [RLS](https://supabase.com/docs/guides/database/postgres/row-level-security), [TLS](https://supabase.com/docs/guides/database/psql).
