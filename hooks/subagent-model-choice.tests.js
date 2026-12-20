#!/usr/bin/env node
// Tests for subagent-model-choice.js.
//
// Pin: встроенный агент без модели (general-purpose, Plan, claude, пустой
// subagent_type) получает deny; с моделью — проходит; агенты со своим
// frontmatter, fork и чужие тулы не трогаются; кривой вход — fail-open.
//
// Usage: node hooks/subagent-model-choice.tests.js

const path = require('path');
const { spawnSync } = require('child_process');
const { evaluate } = require('./subagent-model-choice.js');

let passed = 0;
let failed = 0;

function check(name, actual, expected) {
    if (actual === expected) {
        console.log(`  PASS ${name}`);
        passed++;
    } else {
        console.log(`  FAIL ${name}`);
        console.log(`    expected: ${expected}`);
        console.log(`    actual:   ${actual}`);
        failed++;
    }
}

function denied(input, tool = 'Agent') {
    return evaluate({ tool_name: tool, tool_input: input }) !== null;
}

console.log('=== deny: builtin without model ===');
check('general-purpose', denied({ subagent_type: 'general-purpose', prompt: 'x' }), true);
check('Plan', denied({ subagent_type: 'Plan', prompt: 'x' }), true);
check('claude', denied({ subagent_type: 'claude', prompt: 'x' }), true);
check('missing subagent_type = general-purpose', denied({ prompt: 'x' }), true);
check('blank model string', denied({ subagent_type: 'general-purpose', model: '  ' }), true);
check('legacy Task tool name', denied({ subagent_type: 'general-purpose' }, 'Task'), true);

console.log('=== pass ===');
check('general-purpose + sonnet', denied({ subagent_type: 'general-purpose', model: 'sonnet' }), false);
check('Plan + opus', denied({ subagent_type: 'Plan', model: 'opus' }), false);
check('custom agent without model', denied({ subagent_type: 'feature-expert' }), false);
check('Explore (own file) without model', denied({ subagent_type: 'Explore' }), false);
check('fork ignores model', denied({ subagent_type: 'fork' }), false);
check('web-fetch fixed model', denied({ subagent_type: 'web-fetch' }), false);
check('other tool', denied({ subagent_type: 'general-purpose' }, 'Bash'), false);
check('empty payload', evaluate(null), null);

console.log('=== reason content ===');
const reason = evaluate({ tool_name: 'Agent', tool_input: { subagent_type: 'Plan' } }) || '';
check('names the agent', reason.startsWith('`Plan`'), true);
check('lists haiku/sonnet/opus', /`haiku`[\s\S]*`sonnet`[\s\S]*`opus`/.test(reason), true);

console.log('=== process output ===');
const hook = path.join(__dirname, 'subagent-model-choice.js');
const res = spawnSync(process.execPath, [hook], {
    input: JSON.stringify({ tool_name: 'Agent', tool_input: { subagent_type: 'general-purpose', prompt: 'x' } }),
    encoding: 'utf8',
});
const out = JSON.parse(res.stdout || '{}').hookSpecificOutput || {};
check('exit 0', res.status, 0);
check('event name', out.hookEventName, 'PreToolUse');
check('decision deny', out.permissionDecision, 'deny');
check('reason present', Boolean(out.permissionDecisionReason), true);
const ok = spawnSync(process.execPath, [hook], {
    input: JSON.stringify({ tool_name: 'Agent', tool_input: { subagent_type: 'general-purpose', model: 'haiku' } }),
    encoding: 'utf8',
});
check('allowed call prints nothing', ok.status === 0 && ok.stdout === '', true);
const bad = spawnSync(process.execPath, [hook], { input: '{not json', encoding: 'utf8' });
check('malformed input fails open', bad.status === 0 && bad.stdout === '', true);

console.log(`\n${passed} passed, ${failed} failed`);
process.exitCode = failed ? 1 : 0;
