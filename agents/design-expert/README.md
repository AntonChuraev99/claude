# design-expert — сторонние скиллы

Сверено 2026-11-29. Агент читает эти скиллы через `Read` по путям из таблицы «Экспертные источники» в `agents/design-expert.md`. Без установки таблица ведёт на отсутствующие файлы, и агент работает только на своих playbook'ах.

## Установка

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

## Что берёт агент

| Скилл | Лицензия | Что агент читает |
|---|---|---|
| `impeccable` (pbakaus) | Apache-2.0 | `reference/*.md`: критика, craft-floor, аудит, адаптив, типографика, layout, тексты, Android |
| `web-design-guidelines` (Vercel) | MIT | `references/command.md`: 100+ правил web-интерфейса, аудит прототипа |
| `emil-design-eng`, `review-animations` (Emil Kowalski) | MIT | вкус и motion в web, стандарты аудита анимации |
| `break-ui` (Emil Kowalski) | MIT | `CATALOG.md`: реалистичные граничные данные |
| `mobile-native` (Emil Kowalski) | MIT | web-приложение на телефоне: viewport, touch, safe area |

## Почему агент не вызывает их через `Skill`

- `impeccable` в шаге Setup запускает лаунчер. Лаунчер скачивает бинарник движка в `~/.impeccable/bin/` (SHA-256 сверяется с `engine-checksums.txt`) и пишет `PRODUCT.md` / `DESIGN.md` в проект. Агенту-спецификатору нужны только справочные файлы.
- У скиллов Emil первый ответ без вопроса — приветствие вместо работы.

Главная сессия и `@react-ui-expert` могут вызывать `impeccable` через `Skill` при работе над кодом. Телеметрию выключает `npx impeccable telemetry off` или `DO_NOT_TRACK=1`.

## Отвергнуто при отборе

- `ui-ux-pro-max` — генератор стилей и палитр. Он дублирует `frontend-design` и тянет к шаблонным решениям.
- Плагин `design` из `anthropics/knowledge-work-plugins`: `design-critique` слабее критики impeccable, `accessibility-review` на WCAG 2.1 слабее установленного `accessibility` (2.2).
- `ehmo/platform-design-skills` — Android-часть дублирует `material-3-skill`, последний коммит 2026-03.
