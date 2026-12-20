"""Расход токенов субагентов по типу агента и модели за N дней.

Usage: python -I scripts/subagent-usage-by-agent.py <CLAUDE_CONFIG_DIR> [days=30]

Доля (share) — взвешенные токены в пропорциях цен API: input 1, cache write 1.25,
cache read 0.1, output 5. Это не лимит подписки, а относительный вес агентов.
Метрика improvements 2026-12-20-subagent-model-routing.
"""
import json, glob, os, sys, time
from collections import defaultdict

root = sys.argv[1]
days = int(sys.argv[2]) if len(sys.argv) > 2 else 30
cutoff = time.time() - days * 86400
stats = defaultdict(lambda: defaultdict(float))
models = defaultdict(lambda: defaultdict(int))
by_family = defaultdict(float)

files = glob.glob(os.path.join(root, 'projects', '*', '**', 'subagents', 'agent-*.jsonl'), recursive=True)
for f in files:
    if os.path.getmtime(f) < cutoff:
        continue
    meta = f[:-6] + '.meta.json'
    at = 'unknown'
    try:
        with open(meta, encoding='utf-8') as m:
            at = json.load(m).get('agentType') or 'unknown'
    except Exception:
        pass
    s = stats[at]
    s['runs'] += 1
    try:
        with open(f, encoding='utf-8') as fh:
            for line in fh:
                if not line.strip():
                    continue
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                msg = d.get('message') or {}
                u = msg.get('usage') or {}
                if not u:
                    continue
                s['in'] += u.get('input_tokens', 0) or 0
                s['out'] += u.get('output_tokens', 0) or 0
                s['cw'] += u.get('cache_creation_input_tokens', 0) or 0
                s['cr'] += u.get('cache_read_input_tokens', 0) or 0
                s['turns'] += 1
                models[at][msg.get('model', '?')] += 1
                family = next((f for f in ('opus', 'sonnet', 'haiku', 'fable') if f in str(msg.get('model', ''))), 'other')
                by_family[family] += ((u.get('input_tokens', 0) or 0) + 1.25 * (u.get('cache_creation_input_tokens', 0) or 0)
                                      + 0.1 * (u.get('cache_read_input_tokens', 0) or 0) + 5 * (u.get('output_tokens', 0) or 0))
    except Exception:
        pass

# weighted "cost units" approximating API price ratios: in 1, cw 1.25, cr 0.1, out 5
rows = []
for at, s in stats.items():
    w = s['in'] + 1.25 * s['cw'] + 0.1 * s['cr'] + 5 * s['out']
    rows.append((w, at, s))
rows.sort(reverse=True)
tot = sum(r[0] for r in rows) or 1
print(f"files={len(files)} window={days}d")
print(f"{'agent':32} {'runs':>5} {'turns':>6} {'out_M':>7} {'cw_M':>7} {'cr_M':>8} {'share':>6}  models")
for w, at, s in rows:
    mm = ','.join(f"{k.replace('claude-','')}:{v}" for k, v in sorted(models[at].items(), key=lambda x: -x[1])[:2])
    print(f"{at[:32]:32} {int(s['runs']):5} {int(s['turns']):6} {s['out']/1e6:7.2f} {s['cw']/1e6:7.1f} {s['cr']/1e6:8.1f} {100*w/tot:5.1f}%  {mm}")
ftot = sum(by_family.values()) or 1
print('by model: ' + ', '.join(f"{k} {100*v/ftot:.1f}%" for k, v in sorted(by_family.items(), key=lambda x: -x[1])))
