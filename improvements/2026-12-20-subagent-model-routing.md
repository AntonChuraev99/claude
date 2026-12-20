---
date: 2026-12-20
slug: subagent-model-routing
status: applied
goal: экономить лимит подписки — субагенты по умолчанию на Sonnet/Haiku, главный повышает до Opus по правилу
metric: доля Opus во взвешенных токенах субагентов (scripts/subagent-usage-by-agent.py, окно 14 дней); anti-target — повторы задач на Opus и fail-loop'ы специалистов
baseline_date: 2026-12-20
target_date: 2027-01-05
---

# Роутинг моделей субагентов

## Цель

Почти весь расход субагентов шёл на Opus. Пользователь хочет экономить лимит подписки: главный агент остаётся на Opus и решает, где хватит Sonnet или Haiku. Прежние отказы понижать модель (`2026-09-01-agents-refactor-effort-and-lazy-refs`, `2026-08-31-test-expert-scope-and-cost`) пользователь отменил 2026-12-20: «новые Sonnet и Haiku лучше».

## Baseline (2026-12-20, окно 30 дней, 810 запусков)

`python -I scripts/subagent-usage-by-agent.py ~/.claude 30`:

- по моделям: Opus 95,6%, Sonnet 3,9%, Haiku 0,5%;
- по агентам: `feature-expert` 25%, `general-purpose` 25% (322 запуска, все Opus), `compose-expert` 16%, `design-expert` 11%, `mobile-tester` 5%, `react-ui-expert` 4%, остальные 14%;
- `general-purpose`: 69% — работа в доменах без своего агента (боты, бэкенд), 31% — ревью диффа `/task-gate`;
- `Explore` работал на Opus: на подписке встроенный `Explore` берёт Opus, `general-purpose`/`Plan` — модель главного.

## Гипотеза

Источники (2026-12): Anthropic, «Optimizing for cost and intelligence» — Opus-оркестратор с Sonnet-субагентами на задачах шире одного контекста держит качество Opus `medium` примерно на треть дешевле; с Haiku-субагентами −32% стоимости и около −4 п. pass rate. Вывод: изолированные задачи — дешёвой модели, сложные и цепочки — Opus. Готового набора под модели 5.x нет (wshobson/agents, VoltAgent, better-model — под 4.x и без замеров), взяты только критерии.

## Изменения

- `agents/*.md` frontmatter:
  - Sonnet `medium`: feature, compose, react-ui, nextjs, wasmjs, core, android-platform, video, mobile-tester, test-expert;
  - Sonnet `high`: product, marketing, google-ads;
  - Haiku, effort прежний: knowledge-scout, jira-expert (`low`), google-play-console-expert (`medium`);
  - без изменений: `design-expert` (Opus, решение пользователя), `bug-pattern-reviewer` (Opus, судейская работа), `best-practices-scout` (Sonnet), `impeccable-*` (inherit).
- `agents/Explore.md` — новый, перекрывает встроенный `Explore`, Haiku.
- `hooks/subagent-model-choice.js` + тесты: `Agent` с `general-purpose`/`Plan`/`claude` без `model` → deny с таблицей выбора. Решение пользователя: модель встроенным агентам главный выбирает сам. `fork` не трогается — Claude Code всегда даёт ему модель родителя.
- `CLAUDE.md` → «Делегирование»: пункт «Модель субагента» — правило повышения до Opus (3+ модулей, миграция, архитектура, полный протокол systematic-debugging, повтор провала Sonnet). Рост компенсирован (`CONTRIBUTING.md` «CLAUDE.md must not grow»): пункты про ревью диффа и про бриф длиннее 8k слиты с соседними, убрана справочная фраза о хуке `bash-tool-discipline.js`.
- `skills/task-gate`: совмещённый ревьюер 2.3b и Spec — `model: "opus"`, отдельный Standards — `model: "sonnet"`. `skills/harness-doctor` — `general-purpose` на Sonnet.
- `scripts/subagent-usage-by-agent.py` — скрипт метрики.

## Target (2027-01-05, окно 14 дней)

- доля Opus в расходе субагентов ≤ 40%;
- `/usage` показывает меньшую долю субагентов в недельном лимите при сопоставимом числе задач.

Anti-target — откат конкретного агента на Opus: у него повторы на Opus (`model: "opus"` после провала Sonnet) больше 1 из 4 запусков, или пользователь отмечает просадку качества его результатов.

## Replay

<заполняется 2027-01-05>
