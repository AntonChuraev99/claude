#!/usr/bin/env node
// PreToolUse guard (Agent | Task): встроенный агент без явной модели -> deny.
//
// Problem: `general-purpose`, `Plan` и `claude` не имеют своего frontmatter и
// наследуют модель главного (Opus). Замер 2026-12-20: 322 запуска
// general-purpose за 30 дней, все на Opus, — четверть расхода субагентов.
// Решение пользователя: главный сам выбирает модель каждому встроенному агенту.
//
// Поведение: вызов Agent со subagent_type из BUILTIN_NO_MODEL (или без
// subagent_type — это general-purpose) и без `model` получает deny с таблицей
// выбора. Главный повторяет вызов с `model`. Агенты со своим frontmatter,
// `fork` (модель всегда родительская) и встроенные с фиксированной моделью
// (web-fetch, claude-code-guide, statusline-setup) не трогаются.
//
// Deny, а не updatedInput: подмена входа Agent в доках не подтверждена, а
// отказ заставляет выбрать осознанно. Fail-open: любая ошибка -> exit 0.

const fs = require('fs');

const AGENT_TOOL = /^(Agent|Task)$/;
const BUILTIN_NO_MODEL = new Set(['general-purpose', 'Plan', 'claude']);

const REASON =
    'Встроенный агент без `model` унаследует Opus главного. Повтори вызов с явным `model`:\n'
    + '- `haiku` — поиск и чтение кода или доков, сбор данных из API или CLI, конвертация формата;\n'
    + '- `sonnet` — реализация по ясной постановке, рутинные правки и тесты, скрипты, ревью Standards, сводка исследования;\n'
    + '- `opus` — архитектура, правка на 3+ модулей, миграция, багфикс по полному протоколу systematic-debugging, '
    + 'ревью со Spec-осью, повтор задачи, которую Sonnet уже провалил.\n'
    + 'Сомневаешься между двумя — бери дешёвую и повышай при провале.';

// Возвращает текст отказа либо null, если вызов проходит.
function evaluate(payload) {
    if (!payload || !AGENT_TOOL.test(String(payload.tool_name || ''))) return null;
    const input = payload.tool_input || {};
    const type = String(input.subagent_type || '').trim() || 'general-purpose';
    if (!BUILTIN_NO_MODEL.has(type)) return null;
    if (typeof input.model === 'string' && input.model.trim()) return null;
    return `\`${type}\`: ${REASON}`;
}

function main() {
    let raw = '';
    try {
        raw = fs.readFileSync(0, 'utf8');
    } catch (e) {
        return;
    }
    if (!raw || !raw.trim()) return;

    const reason = evaluate(JSON.parse(raw));
    if (!reason) return;

    process.stdout.write(JSON.stringify({
        hookSpecificOutput: {
            hookEventName: 'PreToolUse',
            permissionDecision: 'deny',
            permissionDecisionReason: reason,
        },
    }));
}

if (require.main === module) {
    try {
        main();
    } catch (e) {
        // Fail open.
    }
    process.exitCode = 0;
}

module.exports = { evaluate, BUILTIN_NO_MODEL };
