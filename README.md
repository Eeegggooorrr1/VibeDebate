# VibeDebate

## Локальный запуск

Нужны Docker с командой `docker compose` и GNU Make. Запустите из корня проекта.

```sh
make dev
```

При первом запуске Make создаёт `.env` из `.env.example`. Добавьте `DEEPSEEK_API_KEY`, если хотите проверять генерацию. Настройки приложения можно задать в `.env.application` по образцу `.env.application.example`. Прежняя команда `make up` также запускает dev.

- Приложение — http://localhost:5173
- Swagger — http://localhost:8000/docs
- Keycloak — http://localhost:8180

Make собирает образы, останавливает backend и frontend, запускает тесты в контейнерах, применяет миграции и загружает начальный каталог. Затем запускает приложение и ждёт готовности. Данные PostgreSQL и Keycloak остаются в именованных томах. При ошибке смотрите логи соответствующей задачи. Таймаут ожидания можно изменить через `make dev WAIT_TIMEOUT=300`.

## Серверный запуск

`make prod` поднимает отдельный стек с nginx, HTTPS и собственной базой. Один раз подготовьте `.env.production` и сертификат. Make создаёт `.env.application.production` из общего образца `.env.application.example`. Для готового локального HTTPS-профиля есть `make prod-local`. [Настройка prod и сертификатов](docs/production.md)

## Другие команды

```sh
make down
make ps
make logs
make test
make test-backend TEST_ARGS=tests/billing
make migrate
make seed
```

`make down` останавливает dev с сохранением данных. `make migrate` и `make seed` останавливают приложения. После них для запуска используйте `make dev`. Логи подготовки доступны через `docker compose logs test frontend-test migrate seed keycloak-theme`.

Бэкенд-тесты в `backend/tests` сгруппированы по функциональности. Общие фикстуры и вспомогательные модули лежат в `conftest.py` и `support/`. Тестовый PostgreSQL работает на `tmpfs`, без опубликованного порта и без тома приложения. Тесты регистрации используют временные аккаунты в локальном Keycloak и удаляют их после проверки.

Локальный стек описан в `docker-compose.yml`. Старые файлы `frontend/compose*.yml` оставлены как совместимые входные точки. [Документация фронтенда](frontend/README.md)

Redis кэширует чтение, а PostgreSQL хранит исходные данные. Настройки кэша находятся в `.env.application.example`. [Кэширование и инвалидация](backend/CACHING.md)
