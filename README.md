# DarkSide. — сайт-визитка альянса

Статический сайт-визитка EVE Online альянса **DarkSide.** (тиккер `.-D-.`,
[alliance 99004804](https://zkillboard.com/alliance/99004804/)).
Хостинг: GitHub Pages, домен **dark-side.space**. Бэкенда нет — только статика
и автоснапшот zKillboard/ESI.

## Структура

```
index.html                    # страница (CSS/JS инлайн, рендерит всё из data.json)
data.json                     # снапшот: stats, kill_feed[12], top_groups[6], corporations[], site-конфиг
scripts/update_data.py        # обновление data.json (Python stdlib only)
.github/workflows/update-data.yml  # cron */20 * * * * + ручной запуск
CNAME                         # dark-side.space (GitHub Pages custom domain)
og.png                        # картинка для соцсетей 1200×630 (сейчас placeholder)
```

## Как это работает

- `index.html` при загрузке делает `fetch('data.json')` и рендерит статистику,
  kill feed, корпорации и специализацию целиком на клиенте.
- `scripts/update_data.py` тянет свежий снапшот с zKillboard (stats + последние
  киллы) и ESI (имена кораблей/систем/пилотов/корпов, состав альянса), после
  чего атомарно перезаписывает `data.json`.
- Если zKill/ESI недоступны — скрипт падает с ошибкой и **не трогает**
  `data.json` (в Actions старый снапшот остаётся опубликованным).

## Обновление данных

Автоматически: workflow `update-data` каждые 20 минут (GitHub Actions cron
дрейфует ±15 минут — это норма). Коммит `data: snapshot <UTC>` создаётся
только если `data.json` изменился.

Вручную: **Actions → update-data → Run workflow**. Проверить, что появился
коммит `data: snapshot …` и на сайте свежие киллы.

Локально (dry-run):

```bash
python3 scripts/update_data.py
```

## Чек-лист владельца: публикация (один раз, руками)

1. **Создать public-репозиторий на GitHub** (например `darkside-site`) и
   запушить содержимое этой папки в ветку `main`.
2. **Settings → Pages → Build and deployment → Source**: `Deploy from a branch`
   → Branch: `main` / `/ (root)` → Save.
3. **Settings → Pages → Custom domain**: ввести `dark-side.space` → Save.
   В репо уже лежит `CNAME` с `dark-side.space`.
4. **DNS у регистратора домена** (⚠ `auth.dark-side.space` и прочие записи НЕ
   трогать — добавляем только записи для apex и www):
   - `dark-side.space` (apex) **A** →
     `185.199.108.153`, `185.199.109.153`, `185.199.110.153`, `185.199.111.153`
   - `www` **CNAME** → `<github-username>.github.io`
   - TTL любой; DNS проверяется Pages-ом при следующем запуске билда.
5. Дождаться выпуска сертификата (Settings → Pages, статус сертификата) и
   включить **Enforce HTTPS**.
6. **Actions → update-data → Run workflow** — вручную и убедиться, что
   `data.json` обновился (коммит `data: snapshot …`).
7. Открыть https://dark-side.space и проверить: hero, kill feed, корпорации.

## Контент

Все текстовые заглушки помечены в разметке классом `.changeme` и текстом
`[Заглушка …]` — слоган, блок рекрутинга, ссылка заявки, Wanderer/TS/DOTLAN
заполняются, когда альянс даст контент. Заменить `og.png` на финальную
картинку 1200×630.

## Данные и лицензии

Источник данных: [zkillboard.com](https://zkillboard.com/alliance/99004804/)
и EVE ESI (`esi.evetech.net`). EVE Online and the EVE logo are trademarks of
CCP hf. Сайт не аффилирован с CCP.
