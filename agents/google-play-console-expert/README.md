# google-play-console-expert — публикация и статистика Google Play

Эталонные ресурсы субагента `@google-play-console-expert` (бывший `google-play-publisher`,
поглотил его функционал). Цель — **официальные механизмы** работы с Google Play Console,
переносимые между проектами: публикация сборок + выгрузка crash/ANR vitals и отчётов.

## Почему официальные API (а не GPP / Fastlane)

- **Официального Gradle-плагина у Google НЕТ.** Официальный путь — Google Play Developer API v3
  + официальные client-библиотеки. `play_publish.py` использует именно их
  (`google-api-python-client` + `google-auth`).
- **Gradle Play Publisher (GPP)** — сторонний, в **maintenance mode** (последний релиз янв 2025,
  bus-factor=1, исторически отставал от новых AGP). Отвергнут как основной.
- **Fastlane** — куплен Google в 2017, **заброшен в 2021**, с 2023 под Mobile Native Foundation.
  Зрелый, но тянет Ruby и история надёжности неровная.
- Статистика: **Play Developer Reporting API v1beta1** — единственный официальный программный
  доступ к Android vitals (crash/ANR rate, error issues). Установки, рейтинг, acquisition,
  подписки и отзывы Reporting API не отдаёт — они идут из GCS-экспорта и reviews API (`play_stats.py`).

## Состав папки

```
google-play-console-expert/
  scripts/
    play_publish.py     # публикация: Play Developer API v3 (standalone)
    play_vitals.py      # статистика: Reporting API v1beta1 — crash/ANR rate, error issues (standalone)
    play_stats.py       # данные стора: GCS-экспорт (установки, рейтинг, acquisition, подписки, отзывы) + reviews API
    test_play_stats.py  # тесты логики play_stats.py без сети: python scripts/test_play_stats.py
    requirements.txt    # пинованные версии библиотек Google
  templates/
    gitlab-ci.play.snippet.yml   # пример build+publish jobs для .gitlab-ci.yml
  README.md             # этот файл
```

## Модель переиспользования

`scripts/` здесь — **эталон**. На конкретном проекте:

- **Локально (Claude Code):** можно запускать скрипты прямо отсюда
  (`python ~/.claude/agents/google-play-console-expert/scripts/<script>.py …`) — `~/.claude` доступен.
- **CI:** раннер клонирует только репозиторий проекта и **не видит `~/.claude`** →
  скопируй нужный скрипт + `requirements.txt` в репо проекта (рекоменд. `ci/play/`) и
  закоммить. CI-job ссылается на `ci/play/<script>.py`.

## Разовый setup: service account (ручной, делает владелец аккаунта)

1. **GCP Console → IAM → Service Accounts** → создать SA (напр. `play-automation`).
2. SA → **Keys → Add key → JSON** → скачать. **Секрет — в репо/гит НЕ класть.**
3. **Play Console → Users & permissions → Invite new user** → email SA →
   роль **Release manager** (публикация) или право **View app information** (только stats/vitals).
4. В GCP-проекте SA включить нужные API:
   `gcloud services enable androidpublisher.googleapis.com playdeveloperreporting.googleapis.com --project <SA_PROJECT>`.
5. ⚠️ Права пропагируются **до 24–48 часов** — учитывай при первом запуске.
6. ⚠️ **Первый релиз приложения заливается вручную** через Play Console UI.
   API работает только для последующих публикаций (требование Google).

## Публикация (play_publish.py)

```bash
pip install -r scripts/requirements.txt

python scripts/play_publish.py \
  --package com.example.app \
  --aab app/build/outputs/bundle/release/app-release.aab \
  --track internal \
  --service-account ~/secrets/play-sa.json \
  --release-notes "@release-notes.txt"
```

Сначала прогон с `--dry-run` (всё кроме commit — ничего не публикуется).

Promote / ramp без загрузки AAB, несколько языков и треков в одном edit:

```bash
python scripts/play_publish.py \
  --package com.example.app \
  --version-codes 124 \
  --track production \
  --status inProgress --user-fraction 0.2 \
  --release-notes "en-US=@notes/en.txt" \
  --release-notes "ru-RU=@notes/ru.txt"
```

| Флаг | Назначение |
|---|---|
| `--package` | applicationId (обязателен) |
| `--aab` | путь к `.aab` — загрузить новый bundle. Ровно одно из `--aab` / `--version-codes` |
| `--version-codes` | `123,124` — без загрузки, release из уже загруженных versionCode: promote между треками, смена `--user-fraction` (ramp), `--status halted`. Если release с этими versionCode уже есть в треке — он копируется дословно, а `--release-notes` / `--release-name` переопределяют notes и name только когда переданы. Нет в треке, notes не переданы — notes берутся из того же versionCode в другом треке этого edit |
| `--track` | `internal` (default) / `alpha` / `beta` / `production` / имя custom closed-трека (должен уже существовать в консоли). Повторяемый: один release уходит в каждый трек одним edit и одним commit |
| `--service-account` | путь к SA JSON; иначе env `PLAY_SERVICE_ACCOUNT_JSON` (содержимое) / `GOOGLE_APPLICATION_CREDENTIALS` (путь) |
| `--status` | `completed` (default) / `draft` / `inProgress` / `halted`. `inProgress` сохраняет completed-релиз трека (база для невыкаченной аудитории) и вытесняет прежний inProgress/halted; `completed` оставляет в треке один release. Перед commit скрипт перечитывает трек внутри edit (read-back gate) и при расхождении удаляет edit без публикации |
| `--user-fraction` | доля раскатки 0..1 — обязателен при `--status inProgress` (staged rollout); с `completed` / `draft` — ошибка |
| `--release-notes` | `lang=текст` или `lang=@файл`, повторяемый (по одному на язык, дубль языка — ошибка). Старая форма — текст или `@путь_к_файлу` на языке `--release-notes-lang` |
| `--release-notes-lang` | язык для `--release-notes` без `lang=`, default `en-US` |
| `--mapping` | путь к `mapping.txt` для деобфускации (опц, только с `--aab`) |
| `--dry-run` | пройти всё кроме commit в любом режиме — ничего не публикуется; печатает итоговый release по каждому треку (read-back gate тоже проходит) |

## Статистика / vitals (play_vitals.py)

```bash
python scripts/play_vitals.py \
  --package com.example.app \
  --service-account ~/secrets/play-sa.json \
  --days 14 --by-version --issues 10
```

| Флаг | Назначение |
|---|---|
| `--package` | applicationId (обязателен) |
| `--service-account` | путь к SA JSON; иначе env `GOOGLE_APPLICATION_CREDENTIALS` |
| `--days` | окно timeline в днях, default 14 |
| `--by-version` | user-weighted разбивка crash/ANR по versionCode (последняя неделя) |
| `--issues N` | топ-N error-issue кластеров по report count, со ссылками в Play Console |
| `--json` | дополнительно вывести сырые данные JSON |

Что показывает: DAILY timeline `crashRate` / `userPerceivedCrashRate` / `distinctUsers`
(и то же для ANR) с флагом превышения **bad behaviour threshold** (user-perceived crash
≥ 1.09%, ANR ≥ 0.47% — за это Google режет видимость в сторе).

Особенности API (учтены в скрипте):
- DAILY-агрегация принимает **только** timezone `America/Los_Angeles`.
- Скрипт сам читает freshness и не запрашивает дни, которых ещё нет (DAILY отстаёт ~1-2 дня).
- `distinctUsers` округлён (приватность) — маленькие числа грубые.
- Для vitals достаточно права **View app information** (Release manager не нужен).

## Данные стора (play_stats.py)

```bash
python scripts/play_stats.py --package com.example.app --bucket pubsite_prod_<id> --list
python scripts/play_stats.py --package com.example.app --bucket pubsite_prod_<id> \
  --report acquisition --dimension traffic_source --months 3
python scripts/play_stats.py --package com.example.app --report reviews-api --top 30
```

| Флаг | Назначение |
|---|---|
| `--package` | applicationId (обязателен) |
| `--bucket` | имя бакета из Copy Cloud Storage URI; бывает `pubsite_prod_<devId>` и `pubsite_prod_rev_<id>` — не собирать руками |
| `--local-dir` | папка с CSV после `gcloud storage cp` — вместо `--bucket`, когда SA получает 403 на бакете |
| `--report` | `installs` / `ratings` / `crashes` / `acquisition` / `subscriptions` / `reviews` (GCS) / `reviews-api` |
| `--dimension` | суффикс файла: `overview`, `country`, `app_version`, `device`, `language`, `os_version`, `carrier`; у `acquisition` — `country` / `traffic_source` |
| `--months` | сколько последних месяцев, default 2 |
| `--daily` | timeline по дням вместо разбивки |
| `--top` | сколько строк вывести, default 20 |
| `--json` | сырые строки |

Агрегация за окно: колонки `Daily*`, `*events`, acquisitions, visitors, new/canceled — сумма;
`Daily Average Rating` — среднее по дням с оценками; остальное (`Active Device Installs`,
`Total Average Rating`) — последнее значение. CVR пересчитывается из acquisitions / visitors,
а не усредняется по дням.

Чего в API нет: Policy center, App content, детали listing experiments, Store analysis
(сравнение с пирами), последние 3-7 дней до выгрузки. У мелких приложений Play сворачивает
страны и поисковые запросы в `Other`.

### Оценки и отзывы

```bash
python scripts/play_stats.py --package com.example.app --bucket pubsite_prod_<id> \
  --report reviews --months 36 --json
python scripts/play_stats.py --package com.example.app --bucket pubsite_prod_<id> \
  --report ratings --dimension overview --months 36 --daily --top 1000
```

- `reviews_<package>_YYYYMM.csv` содержит и оценки без текста: `Star Rating` заполнен, `Review Text` пуст.
  Без `--json` скрипт считает их в распределении звёзд, но даты печатает только у записей с текстом.
- Файл создаётся только за месяц, в котором были записи. Дефолтные `--months 2` историю не покажут.
- `reviews.list` отдаёт отзывы, созданные или изменённые за последние 7 дней
  (developers.google.com/android-publisher/reply-to-reviews). Пустой ответ об истории не говорит.
- Записей в CSV бывает больше, чем оценок в Console. Учтённые совпали с днями, где
  `Daily Average Rating` не равен нулю (сверено 2026-12-23 на одном приложении с единицами оценок;
  причина расхождения неизвестна). День с несколькими оценками выглядит как один.
- Точное число — только в Console: «Мониторинг и улучшение» → «Оценки и отзывы» → «Оценки», поле
  «Пользователи». Там же CSV по дням за всё время.

## GCS-экспорт (месячные CSV, второй путь к статистике)

Play Console сам складывает отчёты в бакет `pubsite_prod_<devId>` или `pubsite_prod_rev_<id>`
(URI: Play Console → **Download reports** → Copy Cloud Storage URI).

```bash
gcloud storage ls gs://pubsite_prod_rev_<id>/stats/crashes/
gcloud storage cp "gs://pubsite_prod_rev_<id>/stats/crashes/crashes_<package>_202606*.csv" .
```

- Только `gcloud storage`, не `gsutil`: Google убирает `gsutil` из состава Cloud CLI после марта 2027
  (дальше — только standalone через PyPI), а `gcloud storage` как обычный `gcloud` получает
  `--account`/`--project` от хука `account-align` — `gsutil` своего флага аккаунта не имел.
- Wildcard в `gs://`-URI — в кавычках: раскрывает его сам `gcloud storage`, а не shell.

- Годится для: исторические месячные агрегаты, bulk-выгрузки, финансовые отчёты.
- Для оперативной статы — Reporting API выше (свежее, гранулярнее).
- CSV — **UTF-16 с BOM** (легаси), парсить с `encoding='utf-16'`.

## Использование в GitLab CI

1. Скопируй `scripts/play_publish.py` + `requirements.txt` в `ci/play/` проекта, закоммить.
2. Скопируй нужные jobs из `templates/gitlab-ci.play.snippet.yml` в `.gitlab-ci.yml`, подставь
   `<APP_MODULE>` (для KMP — `androidApp`), `<APPLICATION_ID>`, `<RELEASE_BRANCH>`, `<ANDROID_CI_IMAGE>`.
3. Заведи CI/CD Variables (Protected): `UPLOAD_KEYSTORE_BASE64`, `KEYSTORE_*`, `PLAY_SERVICE_ACCOUNT_JSON`.
4. `publish_production` стоит за ручным гейтом (`when: manual`) — прод не уедет автоматически.

## Pitfalls публикации (встроены в скрипт + расшифровка ошибок)

- **Первый релиз — вручную.** До первой ручной публикации API отдаёт ошибку.
- **`versionCode` уникален** — повтор того же кода → ошибка. Поднимай перед каждой публикацией.
- **AAB only** для новых приложений (APK не принимается).
- **Edit живёт ~7 дней** и один open-edit на пакет — параллельные CI-запуски конфликтуют.
- **Только официальный код Google** в зависимостях → supply-chain риск минимален; всё равно
  пинуй версии в `requirements.txt`.

## Безопасность

- Keystore (`.jks`) и SA JSON — **никогда в git**. Локально — вне репо; CI — Variables / Secure Files.
- SA — наименьшие права (Release manager / View app information на конкретное приложение).
- Прод — за ручным гейтом. По умолчанию трек `internal`.
- В CI — `set +x` перед операциями с секретами (Secure Files в логах не маскируются).
