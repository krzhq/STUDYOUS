# Vercel + Render + Supabase

Frontend — статический Vite/React на Vercel. Backend — один бесплатный Python Web Service на Render с одним worker и WebSocket. PostgreSQL и пользовательские файлы — в Supabase. Облачный деплой и миграция сами не запускаются.

## 1. Supabase

Схему и старые записи импортируйте как раньше (`supabase_schema.sql`, затем приватный `supabase_data.sql`), если это ещё не сделано. Повторно поверх данных схему не запускайте. Затем выполните **`supabase_storage.sql`** в SQL Editor: он создаёт public bucket `studyous-media` с ограничением 16 MB и разрешёнными MIME-типами.

Публичные ссылки доступны любому, у кого есть URL, включая оригиналы презентаций. Запись в Storage выполняется серверным ключом. Скрипт не создаёт разрешений для загрузки из браузера. Не добавляйте широкие INSERT/UPDATE/DELETE-политики для `anon`.

## 2. Render

Создайте Blueprint из репозитория — используется корневой **`render.yaml`**, план `free`. Сервис устанавливает только Python-зависимости и запускает:

Выберите регион Render рядом с регионом Supabase PostgreSQL: это ускоряет вход, загрузку комнат и сохранение результатов. Физика активного матча от задержки БД не зависит.

```sh
python -m alembic -c backend/alembic.ini upgrade head && python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --no-access-log
```

Заполните `DATABASE_URL` из Supabase **Session pooler** с `sslmode=require`, `FRONTEND_URL=https://ВАШ-ПРОЕКТ.vercel.app`, `SUPABASE_URL=https://PROJECT_REF.supabase.co`, `SUPABASE_SECRET_KEY` и `AI_API_KEY`. Вместо нового secret key можно использовать legacy service-role JWT (через `SUPABASE_SERVICE_ROLE_KEY`, либо в поле secret key). JWT_SECRET генерируется Blueprint. Если переносите существующий backend, сохраните его JWT_SECRET; иначе потребуется повторный вход.

`COOKIE_SECURE=true`, `COOKIE_SAMESITE=none`, `STORAGE_BACKEND=supabase`, `SERVE_FRONTEND=false` уже заданы. Не увеличивайте число worker: игровой hub живёт в одном процессе. CORS и WebSocket проверяют точный `FRONTEND_URL`; дополнительные доверенные frontend-домены перечисляются в `ALLOWED_ORIGINS`. Wildcard `*.vercel.app` не разрешается. `/api/health` должен вернуть `{"status":"ok"}`.

Пул PostgreSQL на один процесс: `pool_size=5`, `max_overflow=5`, `pool_timeout=5`, `pool_recycle=180`, `pool_pre_ping=True`. У psycopg отключены server-side prepared statements (`prepare_threshold=None`), поэтому поддерживается и Transaction Pooler на порту 6543. HTTP-операции с БД выполняются через `def` в worker threads; AI, Storage и очередь сохранения передают SQL-работу в `run_db` (`asyncio.to_thread`). Каждая задача открывает и закрывает собственную сессию. Сообщения отправляются после освобождения соединений.

Любой синхронный SQL из event loop блокируется диагностическим обработчиком. В логах `studyous.database` появляются предупреждения `Slow DB checkout` при удержании соединения дольше 2 секунд (без SQL, токенов и паролей). Временные ошибки подключения/пула возвращают HTTP 503, WebSocket отвечает повторяемым закрытием 1013 при недоступности БД во время подключения. Они не считаются неверной авторизацией: frontend сохраняет вход при ошибках refresh, кроме настоящего 401. Регрессионный тест держит десять настоящих WebSocket в лобби и проверяет `engine.pool.checkedout() == 0` после завершения запросов, а также ограничивает число SELECT при рассылке независимо от числа получателей.

Активные комнаты, физика Last One Standing, ответы, здоровье, таймеры, результаты раундов и снимки для WebSocket живут в RAM. Игровой цикл работает с шагом 50 мс без SQL и Storage; проверенные при входе участники получают обновления комнаты и отправляют ответы без повторного чтения пользователя из БД (подпись и срок JWT проверяются на каждом HTTP-запросе). Медленные сокеты имеют отдельные ограниченные очереди и не задерживают физику.

SQL используется при создании/входе в комнату и явных действиях вне игрового цикла. На границах раундов и при завершении матча независимый worker сохраняет снимки и достижения. Ошибки сохранения повторяются; очередь объединяет устаревшие снимки и сохраняет все накопленные ответы. Результаты появляются в общей статистике после успешной записи. Нужен **один worker и один экземпляр Render**: память процессов не разделяется.

Переподключение к работающему процессу восстанавливает актуальные позиции из RAM. При перезапуске процесса промежуточные движения и ещё не сохранённые данные теряются: последний сохранённый раунд загружается из PostgreSQL, прерванный вопрос начинается заново с исходных островов. Закончившиеся комнаты удаляются из памяти через 30 минут без обращений после сохранения итогов; лобби — через двое суток без обращений. Новые SQL-миграции не нужны.

## 3. Vercel

Root Directory — **`frontend`**, Framework — **Other**. Конфиг находится в `frontend/vercel.json`. В этой папке выполняются `rm -rf node_modules package-lock.json && npm install --no-workspaces --include=optional`, затем `npm run build`; публикуется `dist`. Python-функций нет. После изменения команды сделайте Redeploy без использования старого Build Cache.

В Vercel задайте только публичную переменную **`VITE_API_URL=https://ВАШ-СЕРВИС.onrender.com`**, затем пересоберите frontend. Backend получает `/api/...`, WebSocket автоматически использует `wss://ВАШ-СЕРВИС.onrender.com/ws`. Каталог персонажей тоже загружается с Render. Аватары открываются по ссылкам Storage; старые `/media` перенаправляются backend.

Supabase secret/service-role, пароль БД, JWT_SECRET и AI_API_KEY должны быть только на Render. Их нельзя добавлять в `VITE_` или frontend-файлы. `.env.example` описывает серверные настройки, `frontend/.env.example` — клиентские.

## 4. Перенос uploads.zip

На компьютере задайте серверные настройки Supabase и **целевой** `DATABASE_URL` в `.env` (после импорта пользователей). Активируйте venv. Укажите фактический путь к архиву:

```powershell
# Проверка: читает файлы и целевую БД, ничего не загружает и не меняет
python scripts/migrate_media.py --zip private_exports/studyous_20261203_181059_UTC/uploads.zip
# Загрузка объектов и обновление users.avatar / presentations.path
python scripts/migrate_media.py --zip private_exports/studyous_20261203_181059_UTC/uploads.zip --apply
```

Для распакованной папки используйте `--directory backend/uploads` вместо `--zip`. Утилита проверяет пути архива и наличие всех файлов, загружает объекты с сохранением имён, затем обновляет только ещё не изменившиеся пути. Прежние значения сохраняются в приватный `private_exports/media_paths_*.json`. Повторный запуск безопасен; локальные файлы не удаляются. Если загрузка прервалась, пути в БД не меняются; повторите команду. При первом запуске `--apply` создаёт Storage-объекты, поэтому выполняйте его только для своего проекта Supabase.

## Локальная проверка и ограничения free

Для локальной разработки без Storage явно задайте `STORAGE_BACKEND=local`. На Render оставьте `supabase`. Соберите `npm run build`, запустите `npm test`, `npm run test:browser`, `npm run test:games`. Тесты используют временную локальную БД и не загружают файлы в настоящее облако.

Render Free засыпает после 15 минут без HTTP/WS-трафика; первый запрос может ждать около минуты. Перезапуски закрывают сокеты — клиент переподключается, комната восстанавливается из последнего записанного checkpoint с повтором прерванного вопроса. Это бесплатная конфигурация без гарантии непрерывной доступности, а не замена тарифу с SLA. Локальный диск Render для пользовательских файлов не используется.

На разных сайтах Vercel/Render refresh cookie является сторонней. `SameSite=None; Secure` и `credentials: include` настроены, но браузер может блокировать сторонние cookies своей политикой. Для устойчивого входа в таких браузерах используйте frontend и API на поддоменах одного своего домена либо отдельный same-origin proxy. Не сохраняйте refresh token в localStorage ради обхода блокировки.

Источники: [Render Free](https://render.com/docs/free), [Render Blueprint](https://render.com/docs/blueprint-spec), [Supabase API keys](https://supabase.com/docs/guides/getting-started/api-keys), [Storage public URLs](https://supabase.com/docs/guides/storage/serving/downloads).
