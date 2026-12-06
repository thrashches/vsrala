# VSRALA

Сервис для велотренировок (аналог Strava): загрузка GPX/FIT, карта трека, лента активности.

## Структура репозитория

```
backend/          # Django: API, admin, Celery
frontend/
  app/            # React SPA (Vite)
  landing/        # статический SEO-лендинг
nginx/            # reverse proxy / TLS
docker-compose.yml
scripts/          # Let's Encrypt helpers
```

## Архитектура

- **Лендинг** (`/`) — статическая HTML-страница (SEO)
- **Приложение** — React SPA: `/feed/`, `/activities/…`, `/people/…`, `/routes/…`, `/settings/`, `/login/`
- **Backend** — Django: `/api/`, `/admin/`, media/static
- **nginx** — маршрутизация, TLS, раздача SPA/landing

## Docker Compose

```bash
cp .env.example .env
docker compose up --build
```

Открыть: http://localhost — лендинг; приложение: http://localhost/feed/

Регистрация в SPA: `/register/` (закрытый бета-тест: опрос → подтверждение email →
одобрение заявки в `/admin/` → доступ). Сброс пароля: `/forgot-password/`.

Заявки: Django Admin → «Заявки на регистрацию» (действия «Одобрить» / «Отклонить»).

Создать суперпользователя вручную:

```bash
docker compose exec backend python manage.py createsuperuser
```

### Почта (Яндекс для домена)

В `.env` на сервере задайте SMTP:

```env
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.yandex.ru
EMAIL_PORT=465
EMAIL_USE_SSL=1
EMAIL_HOST_USER=noreply@your-domain.example
EMAIL_HOST_PASSWORD=<пароль приложения или ящика>
DEFAULT_FROM_EMAIL=VSRALA <noreply@your-domain.example>
```

Локально по умолчанию письма пишутся в консоль Django (`console` backend при `DEBUG=1`).
Отправка идёт через Celery. В настройках профиля можно отключить все email-уведомления или отдельные типы (комментарии, реакции, подписки). Письма подтверждения email и сброса пароля приходят всегда.

## Деплой на сервер (домен + HTTPS)

Домен задаётся только в `.env` на сервере — в репозиторий его класть не нужно.

### 1. DNS

Создайте A-запись (и при необходимости AAAA) на IP сервера:

```
your-domain.example  →  <IP сервера>
```

Дождитесь распространения DNS (`dig +short your-domain.example`).

### 2. Сервер

Нужны Docker и Docker Compose plugin. Откройте порты **80** и **443**.

```bash
git clone <url-репозитория> vsrala
cd vsrala
cp .env.example .env
```

Заполните `.env`:

```env
DOCKER_IMAGE_OWNER=<ваш-github-username>
APP_VERSION=1.0.0

DOMAIN=your-domain.example
CERTBOT_EMAIL=you@example.com
ENABLE_SSL=0
ENABLE_LEGACY_UI=0

DEBUG=0
SECRET_KEY=<длинная-случайная-строка>
ALLOWED_HOSTS=your-domain.example,backend,nginx

POSTGRES_PASSWORD=<надёжный-пароль>
```

`CSRF_TRUSTED_ORIGINS` подставится из `DOMAIN` автоматически.

### 3. Первый запуск и сертификат

```bash
chmod +x scripts/init-letsencrypt.sh
./scripts/init-letsencrypt.sh
```

Скрипт:

1. Поднимет стек по HTTP
2. Получит сертификат Let's Encrypt (webroot)
3. Пропишет `ENABLE_SSL=1` в `.env`
4. Перезапустит nginx с HTTPS и включит автообновление сертификатов

Проверка: https://your-domain.example

Автообновление сертификатов (раз в неделю):

```bash
chmod +x scripts/renew-certs.sh
crontab -e
# добавить:
0 3 * * 1 cd /path/to/vsrala && ./scripts/renew-certs.sh >> /var/log/vsrala-certbot.log 2>&1
```

Для тестового прогона Let's Encrypt (без лимитов rate-limit):

```bash
STAGING=1 ./scripts/init-letsencrypt.sh
```

После успешного staging удалите тестовый сертификат и запустите скрипт без `STAGING`:

```bash
docker compose --profile ssl run --rm --entrypoint certbot certbot delete --cert-name "$DOMAIN"
./scripts/init-letsencrypt.sh
```

### 4. Смена домена

1. Новая DNS A-запись
2. В `.env`: новый `DOMAIN`, `ALLOWED_HOSTS`, `ENABLE_SSL=0`
3. Снова `./scripts/init-letsencrypt.sh`

### 5. Обычный перезапуск после обновления кода

Локально / вручную на сервере (сборка на месте):

```bash
git pull
docker compose up -d --build
```

На проде после настройки CI достаточно пуша в `master` (см. ниже): сервер только тянет готовые образы из GHCR.

### 6. CI/CD (GitHub Actions)

По пушу в `master` (или вручную через **Actions → Build and deploy → Run workflow**):

1. Считается следующая semver-версия (теги `vX.Y.Z`; если тегов нет — **1.0.0**)
2. Собираются образы `vsrala-backend` и `vsrala-frontend`, пушатся в GHCR (`:X.Y.Z` и `:latest`)
3. По SSH на сервере: `git reset --hard origin/master`, обновление `APP_VERSION` в `.env`, `docker compose pull && up -d`
4. Создаётся git-тег `vX.Y.Z` и GitHub Release

**Секреты репозитория** (Settings → Secrets and variables → Actions):

| Secret | Назначение |
|--------|------------|
| `SSH_HOST` | IP или hostname сервера |
| `SSH_USER` | SSH-пользователь |
| `SSH_PRIVATE_KEY` | приватный ключ (полный PEM) |
| `SSH_PORT` | порт SSH (обычно `22`) |
| `DEPLOY_PATH` | абсолютный путь к клону на сервере |

Секреты приложения (`SECRET_KEY`, БД, SMTP и т.д.) остаются только в серверном `.env`.

На сервере в `.env` один раз задайте `DOCKER_IMAGE_OWNER=<github-username>` (как в `.env.example`). После первого пуша в GHCR сделайте пакеты **Public** (Package settings), иначе сервер не сможет тянуть образы без логина.

**Правила версий** (смотрите subject/тело head-коммита; приоритет major > minor > patch):

| Уровень | Когда |
|---------|--------|
| major | `[major]` в subject, или `feat!:` / `fix!:`, или `BREAKING CHANGE:` в теле |
| minor | `[minor]` или сообщение начинается с `feat:` / `feat(` |
| patch | всё остальное |

Ручной bump: workflow_dispatch с выбором `patch` / `minor` / `major`.

Локальная разработка по-прежнему: `APP_VERSION=local` (дефолт) и `docker compose up --build`.

## Запуск для разработки (без полного Docker UI)

### Backend

```bash
cd backend
python3 -m venv venv
. venv/bin/activate
pip install -r requirements.txt
cd ..
docker compose up -d database redis
cd backend
python manage.py migrate
python manage.py runserver
```

API: http://127.0.0.1:8000/api/  
По умолчанию `ENABLE_LEGACY_UI=1` — старые Django-шаблоны доступны с runserver (для тестов).

В Docker backend слушает через **gunicorn** (`vsrala.wsgi`), не через `runserver`.

### Frontend (React SPA)

```bash
cd frontend/app
npm install   # Node ≥ 20
npm run dev
```

Vite: http://127.0.0.1:5173 — проксирует `/api` и `/media` на Django `:8000`.

Или из корня: `npm run dev:app`.

### Celery

```bash
cd backend
celery -A vsrala worker -l info
celery -A vsrala beat -l info
```

### Тесты

```bash
cd backend
python manage.py test -v2
```

После входа в SPA: **Загрузить** → файл `.gpx` или `.fit`.

Подключение Intervals.icu / Garmin: **Настройки** в приложении.
