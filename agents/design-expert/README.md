# design-expert — сторонние скиллы

Сверено 2026-12-11. Агент читает эти скиллы через `Read` по путям из таблиц «Экспертные источники» в `agents/design-expert.md`. Без установки таблица ведёт на отсутствующие файлы, и агент работает только на своих playbook'ах и `mobile-canon.md`.

Источники делятся на общее ядро, мобильную ветку и веб-ветку. Правило одной ветки на другую не переносится. При конфликте действует лестница из тела агента: бриф и дизайн-система → первоисточник платформы → `mobile-canon.md` → платформенный скилл → скиллы вкуса.

## Установка

Глобально (их видят и главный, и `@react-ui-expert`):

```bash
npx skills add vercel-labs/agent-skills --skill web-design-guidelines -g -a claude-code -y
npx skills add emilkowalski/skills --skill emil-design-eng --skill break-ui --skill review-animations --skill mobile-native -g -a claude-code -y
npx skills add pbakaus/impeccable --skill impeccable -g -a claude-code -y
```

**impeccable: замени копию на вариант для Claude Code.** На 2026-11-29 (commit `89dd7ea`) `npx skills` берёт из репозитория вариант `.agents/skills/impeccable` для Codex: команды `$impeccable`, агенты `.toml`. Вариант для Claude Code лежит в `.claude/skills/impeccable`:

```bash
git clone --depth 1 https://github.com/pbakaus/impeccable /tmp/impeccable
rm -rf ~/.claude/skills/impeccable && cp -r /tmp/impeccable/.claude/skills/impeccable ~/.claude/skills/impeccable
```

`npx skills update` снова поставит вариант для Codex. После обновления повтори замену.

Только для агента — копия в gitignored `~/.claude/agent-memory/design-expert/vendor/`, чтобы описания не попадали в контекст главного (схема как у `video-expert`):

```bash
git clone -q --depth 1 https://github.com/emilkowalski/skills /tmp/emil-skills          # 2026-12-11: 8191efe
git clone -q --depth 1 https://github.com/asimawdah/material-expressive-skill /tmp/m3e   # 2026-12-11: 626f534
V=~/.claude/agent-memory/design-expert/vendor
mkdir -p $V/emil-skills/skills/fix-layout-shift $V/material-expressive/references
cp -r /tmp/emil-skills/skills/{choreograph,gestures,apple-design} $V/emil-skills/skills/
cp /tmp/emil-skills/skills/fix-layout-shift/CATALOG.md $V/emil-skills/skills/fix-layout-shift/
cp /tmp/emil-skills/LICENSE $V/emil-skills/
cp /tmp/m3e/references/{expressive-principles,api-version-matrix}.md $V/material-expressive/references/
cp /tmp/m3e/LICENSE $V/material-expressive/
```

Обновление копии — те же команды раз в месяц или когда `api-version-matrix.md` отстал от [release notes compose-material3](https://developer.android.com/jetpack/androidx/releases/compose-material3).

## Что берёт агент

| Скилл | Лицензия | Ветка | Что агент читает |
|---|---|---|---|
| `impeccable` (pbakaus) | Apache-2.0 | обе | `reference/*.md`: режимы, критика, craft-floor, типографика, layout, цвет, тексты; `android.md`, `ios.md`, `audit.native.md`, `adapt.native.md` — мобильная; `adapt.md` — веб |
| `material-3-skill` (hamen) | MIT | мобильная | токены, анатомия компонентов; поправки M3 Expressive — в `mobile-canon.md` §1 |
| `material-expressive-skill` (asimawdah) | MIT | мобильная | `expressive-principles.md` (когда применять Expressive), `api-version-matrix.md` (статус API) |
| `choreograph`, `gestures` (Emil Kowalski) | MIT | обе | хореография движения Steps 1–5; механика жестов без веб-разделов на нативе |
| `apple-design` (Emil Kowalski) | MIT | iOS — принципы без CSS-значений; веб — §12, §14, §15 | физика жестов и движения, материалы, reduced transparency, типографика |
| `emil-design-eng`, `review-animations`, `mobile-native` (Emil Kowalski) | MIT | веб; §1–2 `emil-design-eng` — обе | вкус и motion в web, аудит анимации, web на телефоне |
| `fix-layout-shift` (Emil Kowalski) | MIT | веб | `CATALOG.md`: сдвиги вёрстки для шага 7 |
| `break-ui` (Emil Kowalski) | MIT | обе | `CATALOG.md`: реалистичные граничные данные |
| `web-design-guidelines` (Vercel) | MIT | веб | `references/command.md`: аудит прототипа |

`mobile-canon.md` рядом с этим файлом — свой канон: поправки M3 Expressive, навигация и Back, жесты, хаптика, системные поверхности Android, анти-slop с подсчётом. Пересказ правил `ehmo/platform-design-skills` (android) и `Appllama/appllama-skills` (MIT) под Compose.

## Почему агент не вызывает их через `Skill`

- `impeccable` в шаге Setup запускает лаунчер. Лаунчер скачивает бинарник движка в `~/.impeccable/bin/` (SHA-256 сверяется с `engine-checksums.txt`) и пишет `PRODUCT.md` / `DESIGN.md` в проект. Агенту-спецификатору нужны только справочные файлы.
- Локальные копии скиллов Emil старше 2026-12: без запроса первый ответ — приветствие. В новых версиях приветствие только при пустом вызове, но и тогда агенту нужны правила, а не диалог.
- Vendor-копии `Skill` не видит намеренно.

Главная сессия и `@react-ui-expert` могут вызывать `impeccable` через `Skill` при работе над кодом. Телеметрию выключает `npx impeccable telemetry off` или `DO_NOT_TRACK=1`.

## Отвергнуто при отборе

2026-12-11, по сравнению с текущим набором на дубли и противоречия:

- `ui-ux-pro-max` — подбирает стиль, тему и палитру по категории продукта («Healthcare → Neumorphism», «Financial → не светлая тема»). Это прямо запрещает `craft-floor`. Отказ 2026-11-29 подтверждён.
- `wshobson/agents` `mobile-android-design`, `mobile-ios-design`, `ui-design/*` — в основном код; хардкод `RoundedCornerShape(N.dp)` и hex, цвета success/warning не проходят контраст, `calculateWindowSizeClass`, пружина с overshoot по умолчанию.
- `ehmo/platform-design-skills` целиком — §1–5 дублируют `material-3-skill` и содержат ошибки: snackbar «под FAB», dynamic color как дефолт, `calculateWindowSizeClass`, permanent drawer. Полезные §2.4, §5–10 пересказаны в `mobile-canon.md`.
- `ceorkm/mobile-app-ui-design` — советует свечение, glassmorphism, emoji в опциях; нет лицензии.
- `designed-by-ai/skills` `design-mobile-apps` — клиент платного Sleek API (`SLEEK_API_KEY`), React Native; 1,9M установок при 60★.
- `Appllama` целиком — Expo/RN, главный шаг требует платного MCP. Навигация, хаптика и анти-slop пересказаны в `mobile-canon.md`.
- iOS: `wondelai/ios-hig-design` (ошибки в шкале типографики, нет Liquid Glass), `ehmo/ios` (шаблонный онбординг-карусель). Для iOS хватает `impeccable/reference/ios.md` + `apple-design`; Liquid Glass — по HIG.
- Остальные 14 скиллов Emil Kowalski (`animate`, `learn-taste`, `prototype`, `improve-animations` и др.) — дубли `emil-design-eng`, код или интерактив с пользователем.
- `taste-skill`, `anti-slop`, `stitch taste-design`, `designer-skills` — генераторы лендингов или общие места.
- Плагин `design` из `anthropics/knowledge-work-plugins` (2026-11-29): слабее impeccable и `accessibility`.
