---
date: 2026-12-22
slug: opus-5-6-overlay
status: applied
goal: дать Opus 5.6 свой оверлей и убрать причину, по которой каждая новая версия 5.x получала оверлей Opus 5
metric: доля сессий на Opus 5.6, получивших opus-5-6.md
baseline_date: 2026-12-22
target_date: 2027-01-05
---

# Оверлей под Opus 5.6

## Цель
Opus 5.6 и Sonnet 5.6 вышли; алиасы `opus` и `sonnet` перешли на них сами. Нужно сверить промпты харнесса с гайдом Anthropic и починить места, где версия задана явно.

## Baseline (до изменений)
- `hooks/model-overlay.js` искал подстроки `opus-5-5`, затем `opus-5`. ID `claude-opus-5-6` попадал во вторую и получал `opus-5.md`. Сессия этой задачи стартовала так же. Тот же дефект был при выходе 5.5 (`2026-09-23-opus-5-5-calibration`).
- `claude-vertex-credits` закреплял Sonnet 5.5 и Opus 5.5.
- `subagent-authoring` утверждал, что Haiku не поддерживает `effort`.

## Изменения
- `hooks/model-overlay.js` — минорная версия разбирается числом. Неизвестная новая 5.x получает новейший оверлей, а не `opus-5.md`. Без модели и кеша тоже новейший, теперь `opus-5-6.md`.
- `hooks/model-overlay.tests.js` — +5 кейсов. В 5 кейсах «нет модели → новейший» ожидаемый файл сменился с `opus-5-5.md` на `opus-5-6.md`: контракт прежний, новейший файл другой.
- `model-overlays/opus-5-6.md` — копия оверлея 5.5 без пункта «Объём»: 5.6 пишет короче 5.5, и правило против многословности ему не нужно.
- `skills/subagent-authoring/SKILL.md` — раздел о чтении промпта под 5.6, строка про `effort` на Haiku.
- `skills/claude-vertex-credits` — Sonnet 5.6. Opus оставлен на 5.5: на Vertex Opus 5.6 отвечает 403, пока проект не разрешит передачу промптов в Anthropic.

## Сознательно не тронуто
- Строки из гайда (планы до начала, меньше остановок, узкий поиск): Anthropic советует добавлять их только при наблюдаемом поведении и пишет, что Claude Code они не нужны.
- `output-styles/ste-ru.md`: по гайду контролируемый язык делает текст суше, но стиль ограничен ответами в чате и выбран пользователем.
- `effort` агентов и главного: гайд советует начинать с `medium` и сравнивать уровни на своих задачах; замера пока нет.

## Target
100% сессий на Opus 5.6 получают `opus-5-6.md`, включая старт после `/clear`.

## Источники
- platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6
- platform.claude.com/docs/en/build-with-claude/claude-models-on-google-cloud/google-managed
- code.claude.com/docs/en/model-config

## Replay
Скан main-сессий на `claude-opus-5-6` по заголовку `# Model overlay — …` в SessionStart-контексте, как в replay `2026-09-23-opus-5-5-calibration`.
