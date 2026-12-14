---
date: 2026-12-14
slug: claude-md-trim-auto-commit
status: applied
goal: Убрать из CLAUDE.md то, у чего есть другой носитель, и ритуал Prompt Contract; разрешить агенту коммитить без подтверждения
metric: символы CLAUDE.md; доля сессий с правками кода, где вызван `/task-gate`; число коммитов на сессию; возвраты пользователя «сделал не то, что просил»
baseline_date: 2026-12-14
target_date: 2026-12-28
---

# CLAUDE.md: сокращение, коммиты без подтверждения, без Prompt Contract

## Цель

Решение пользователя по итогам аудита системного промпта: сократить файл, переписать правило коммитов по рекомендациям Anthropic, удалить Prompt Contract. Логика merge в транк не меняется.

## Baseline (2026-12-14, транскрипты с 2026-11-04: 440 основных сессий, 926 запусков субагентов)

- `CLAUDE.md` — 17 149 символов, `model-overlays/opus-5-5.md` — 4 103.
- Полный `CLAUDE.md` получили 713 запусков субагентов из 926.
- Основных сессий с правками кода — 98. Полный Prompt Contract текстом есть в 13% из них, `/task-gate` — в 78%, `/commit` — в 81%, `EnterWorktree` — в 69% (источник: разовый подсчёт по транскриптам `~/.claude/projects`, сессия 2026-12-14; сессии, где код правил только субагент, не входят).
- Оверлей утверждал, что у пользователя выставлен effort `xhigh`; в живом `~/.claude/settings.json` для Opus 5.5 стоит `high`.

## Гипотеза

- Контракт в чате не меняет работу: модель разбирает запрос сама, а в большинстве сессий с кодом блок и так не появлялся (см. Baseline). Его полезные части держат другие механизмы: impact scan — `/task-gate` 2.2, соответствие запросу — ось Spec в 2.3b, вызов скаутов — их `description`.
- Коммит локален и обратим. Anthropic разделяет действия по обратимости: локальные обратимые агент делает сам, трудно отменяемые и видимые другим — с подтверждением ([prompting best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices)); коммит прогресса с понятным сообщением — приём длинных прогонов ([effective harnesses](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents)).
- Своё правило коммитов спорит со встроенным «commit only when the user asks»; дока советует отключать встроенное ключом `includeGitInstructions` ([memory](https://code.claude.com/docs/en/memory)).

## Изменения

- `CLAUDE.md`: 17 149 → ~11 000 символов. Удалены Prompt Contract, раздел Jira, пометки «(прецедент …)» и пересказ процедур. Носители удалённого:

  | Удалено | Носитель |
  |---|---|
  | События статуса Jira | `agents/jira-expert.md`, `/task-gate` Step 6 (ключ в заголовке MR — п. 2, `EVENT: merged` — п. 6) |
  | Потолок одновременных субагентов и вложенности | `env` в `settings.example.json` |
  | Критерии `lite`/`full`, признаки документирования | `/task-gate` 1.1, 2.4 |
  | L1/L2 bug-pattern gate | `/task-gate` 2.9 |
  | Порядок цепочки Compose-фичи | `rules/compose-feature-chain.md` |
  | Проверка на устройстве, установка APK | `commands/mcp-mobile-test.md`, `commands/install-*.md` |
  | Поля и исключения записи improvements | `improvements/README.md` |
  | Решения о проектных правилах → `docs/decisions/` | `skills/instruction-routing` |
  | Лимит `## Open` в todos | `rules/docs-structure.md` |

- Из Prompt Contract сохранена одна граница: останавливаться за решением пользователя только перед необратимым и при двояком запросе (§ «Автономность»).
- § «Git-коммиты»: законченный и проверенный шаг главный коммитит сам в рабочей ветке. Подтверждение — на push и merge, защищённую ветку, `push --force`, `reset --hard`, переписывание опубликованной истории. Субагенты не коммитят.
- `skills/commit`, `skills/task-gate` (SKILL и references), `skills/doc-task`, оба скаута, `rules/user-feedback.md`, `README.md` — приведены к тому же. `/task-gate` 2.3 (сверка с FAILURE) удалён: Spec-ось 2.3b сверяет дифф с запросом пользователя.
- `skills/task-gate/scripts/gate-prep.py`: без `lastGateSha` и START_SHA база — точка ветвления от транка, если в ветке уже есть коммиты. Раньше базой было рабочее дерево: после коммита по ходу задачи режим, L1 и скан TODO увидели бы пустой дифф.
- `skills/commit` шаг 4b и `gate-prep.py --todo-only`: проверка на `.env`, ключи и крупные файлы переехала к коммиту. Раньше она стояла только на гейте, а он закоммиченные файлы не видит.
- `review-rules/run.py --base`: дифф от точки ветвления до рабочего дерева вместо `<base>...`, который не видел незакоммиченного. Красный репро — в `run.tests.py` и `gate-prep.tests.py`.
- `model-overlays/opus-5-5.md`: 4 103 → ~1 400 символов. Советы по промптам для модели перенесены в `skills/subagent-authoring`, устаревший абзац про effort удалён.
- `settings.example.json`: `includeGitInstructions: false`. Цена — в контексте нет и стартового снимка git status.
- Порог `claude-md-size-guard` (17 500) не опущен: хук меряет и проектные `CLAUDE.md`, и новый порог предупреждал бы о них в каждой сессии.

## Target

- Доля сессий с правками кода, где вызван `/task-gate`, — не ниже baseline.
- Незакоммиченных правок в конце задачи нет; коммитов в защищённые ветки без согласования — 0.
- Находок оси Spec «требование не реализовано» не стало больше.
- Ухудшение после удаления Prompt Contract видно по возвратам пользователя — тогда вернуть не блок, а конкретную строку.

## Replay (заполняется через N дней)

<!-- 2026-12-28 -->
