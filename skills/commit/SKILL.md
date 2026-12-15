---
name: commit
description: Create a Conventional Commits compliant git commit. Use it on your own, without asking, after each finished and verified step of a task on a working branch, and whenever the user says "commit", "create a commit", "git commit", "зафиксируй изменения", "сделай коммит", or asks to commit staged or unstaged changes. Stages relevant files and crafts a properly scoped commit message automatically.
allowed-tools: Bash(git status:*), Bash(git diff:*), Bash(git log:*), Bash(git add:*), Bash(git commit:*), Bash(git rev-parse:*), Bash(git stash:*), Bash(git worktree:*), Bash(python ~/.claude/skills/task-gate/scripts/gate-prep.py:*), Bash(python ~/.claude/scripts/branch-progress.py:*)
---

# Git Commit — Conventional Commits

Create a well-formed git commit following the [Conventional Commits](https://www.conventionalcommits.org/) specification.

No confirmation is needed to commit on a working branch (`CLAUDE.md` → «Git-коммиты»): one commit per finished, verified step. The user is asked only in step 0 (protected branch), 4a (unbacked TODO) and 4b (suspicious files). Push and merge are not part of this skill.

## Steps

0. **Защищённая ветка — до всего остального.** `git rev-parse --abbrev-ref HEAD`. Ветка защищена (`main`, `master`, `develop`, `release/*`; точный список проекта — `~/.claude/config/protected-branches.local.json`, ключ `repos.<путь>.protected`) → **не коммитить**, вынести развилку через `AskUserQuestion`:
   - *(Recommended)* перенести правки в отдельную ветку: WIP-коммит либо `git stash push -u -m "<тег>"` с SHA записи из `git stash list --format='%H %gs'` → `EnterWorktree({name: "<type>/<slug>"})` (тул переключает CWD сессии в worktree; `git worktree add` этого не делает) → `git stash apply <sha>` уже в worktree и `git stash drop` своей записи (найти по тегу) → коммит там → push + MR/PR. Голый `git stash`/`pop` нельзя: stash общий для всех сессий;
   - согласованный hotfix — коммитить в транк как есть.

   Без вопроса продолжать, если: каталог вне git; ветка не защищена; пользователь уже в этой сессии подтвердил работу в транке.

1. Run `git status` to see what has changed.
2. Run `git diff` (unstaged) and `git diff --staged` (staged) to understand the actual changes.
3. Run `git log --oneline -5` to match the style of recent commits in this project.
4. Decide which files belong in this commit — skip build artifacts, caches, lock files unless explicitly changed on purpose.
4a. **Deferred-work scan** (see `## Deferred-work scan` ниже) — блокирует stage, если в коммите есть `// TODO:` / `// FIXME:` / `// STOPSHIP:` без соответствующего `docs/todos/<...>.md`.
4b. **Секреты и лишние файлы** — поле `commit.suspicious` того же скана 4a (`.env*`, ключи, `credentials`/`secret` в имени, файлы больше 1 МБ). Файл из списка входит в коммит → не stage'ить, `AskUserQuestion`: исключить / показать / закоммитить как есть. Не входит — в коммит не брать, вопрос не нужен. Гейт закоммиченное уже не проверит, поэтому этот шаг — последний заслон до push.
5. Stage files with `git add <files>` if not already staged.
6. Write the message to a file in the session scratchpad and run `git commit -F <path>`. One-line messages may use `git commit -m "<message>"`. No HEREDOC: a worktree session rejects `$(...)` and heredocs.
7. **Оценка прогресса ветки** (see `## Branch progress estimate` ниже) — после успешного коммита на рабочей ветке.

## Commit Format

```
<type>(<scope>): <description>

[optional body]

[optional footer]
```

- Types: `feat`, `fix`, `refactor`, `perf`, `docs`, `style`, `test`, `chore`, `build`, `ci`.
- Description: max 50 characters, imperative mood ("add", not "added"), no period at the end. Type and scope in lowercase; scope only when it adds clarity.
- Never add `Co-Authored-By` or attribution trailers.
- Body — when the change touches 3+ files and the why isn't obvious from the title, the approach has trade-offs, or the step is unfinished (say what remains).
- Breaking change — `!` after type/scope and a `BREAKING CHANGE:` footer.
- Revert — `revert: <original title>` with `Refs: <sha>` in the body.

```
feat(catalog): add infinite scroll pagination

Load next page when user reaches 80% of list.
Replaces manual "Load more" button.
```

Arguments passed by the user (`/commit fix login bug`) are a hint for the description: check that the staged diff still matches.

## Deferred-work scan

Перед stage'ом — новые `// TODO:` / `// FIXME:` / `// STOPSHIP:` в файлах, которые войдут в коммит (staged + unstaged + новые):

```bash
python ~/.claude/skills/task-gate/scripts/gate-prep.py --todo-only
```

`todo.status`: `clean` или `anchors_valid` → идти к шагу 5 (Stage files). `unbacked` или `broken_anchor` → не stage'ить, процедура — `~/.claude/skills/task-gate/references/deferred-work-scan.md` → «Действие при unbacked TODO» (вопрос на файл, создание `docs/todos/<...>.md` и якоря `// Pending:`, override строкой в теле коммита). После правок — повторить скан. Скан и процедура живут в одном месте, `/task-gate` 2.8 использует те же.

## Deploy reminders

Some changes require a manual deploy step **after** commit — `git push` alone won't put them in production. Inspect the staged diff: if it matches a pattern below, append a single-line warning to the user **after** the commit succeeds.

| File pattern in diff | Print this warning |
|---|---|
| `firebase-functions/**/*.py` (or any path that resolves to Firebase Cloud Functions source) | `⚠️ This commit touches Cloud Functions. Push alone does not deploy — there is no CI for them. Run `firebase deploy --only functions:<list>` from repo root, then smoke-test with `curl -i -X OPTIONS <function-url>` (expect 204 + Access-Control-Allow-Origin).` |

Add a row only when a real deploy gap is observed in a project: false warnings train the user to ignore them.

## Branch progress estimate

Статус-бар показывает `🎯N%` — твою оценку готовности **всей фичи ветки** по всем сессиям, а не todo текущей. После коммита на рабочей ветке (не транк, не detached HEAD) обнови её:

```bash
python ~/.claude/scripts/branch-progress.py show
python ~/.claude/scripts/branch-progress.py set <0-100> "<что осталось, 3-8 слов>"
```

`show` — прошлая оценка, возможно из другой сессии; от неё и считай. Опора: исходный запрос фичи, `git log --oneline origin/<транк>..HEAD`, документ задачи в `docs/active/`, если есть. Неясный объём тянет процент вниз, а не вверх; не знаешь, что осталось, — так и напиши в «что осталось». Код готов и ждёт gate или merge — не больше 90; `100` — только после подтверждения пользователя по отчёту gate. Скрипт отклоняет процент меньше 100 без «что осталось». После merge оценку снимает `/task-gate` Step 6.

## Result Output

```bash
git log -1 --stat --format="%h %s"
```

Report the hash and the title in one line; the stat is for your own check of what went in.
