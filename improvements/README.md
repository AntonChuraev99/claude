# Claude Code System Improvements

Лог изменений конфигурации, агентов и правил — и их влияния на метрики.

## Зачем

Каждое изменение глобальных правил (`CLAUDE.md`, агенты, скиллы, хуки) — гипотеза. Без записи baseline и target **до** правки и replay-аудита через N дней невозможно понять, что сработало, а что нет: остаётся впечатление «вроде стало лучше», которым нельзя ни воспользоваться, ни поспорить.

Этот каталог — журнал таких гипотез.

## Структура файла улучшения

`<YYYY-MM-DD>-<slug>.md` — один файл на одно изменение или на группу изменений, объединённых общей целью.

```markdown
---
date: YYYY-MM-DD
slug: <slug>
status: applied | reverted | partially-applied
goal: <одна строка>
metric: <что меряем — hit rate / cost per task / итерации>
baseline_date: YYYY-MM-DD
target_date: YYYY-MM-DD | none  # когда replay-аудит; none — у правки нет метрики
---

# <Название>

## Цель
<что хотим улучшить и почему>

## Baseline (до изменений, на дату <date>)
<метрики на момент перед применением; числа есть — числа, нет — честно «нечем измерить» и чем это лечится>

## Гипотеза
<почему думаем, что это поможет>

## Изменения
<какие файлы как изменены, со ссылками на конкретные правки>

## Target
<какой результат ожидаем после <target_date>>

## Replay (заполняется через N дней)
<реальные метрики после внедрения, выводы>
```

## Как использовать

Запись нужна правке, которая меняет поведение агента. Опечатки, ссылки, форматирование, удаление мёртвого и перенос текста без смены смысла идут без записи.

1. Перед применением правки — создать файл, заполнить всё **до** Replay.
2. Применить правки в указанные файлы.
3. Метрика считается скриптом или по транскриптам — поставить `target_date` через 7–14 дней. Метрики нет — `target_date: none`, `replay_status: n/a`: такую запись не реплеят.
4. Replay — пакетом через `/agent-audit`, когда просроченных набралось 10 и больше (SessionStart-дайджест в репозитории харнесса показывает их число). Заполнить **Replay** у каждой.
5. Гипотеза не подтвердилась → `status: reverted`, откатить. Подтвердилась → `status: applied`, оставить как практику.

## Публикация и анти-утечка

Каталог публикуется вместе с репозиторием, чтобы улучшение ехало в MR рядом с правкой, которую оно объясняет. Отсюда требование к каждой новой записи — **писать её санитизированной с первой строки** (`CLAUDE.md` → «Публичный репозиторий»):

- имена проектов и приложений → `<your-project>`, `com.example.*`;
- пути с username → `~/...` или `YOUR_USERNAME`;
- API-ключи, токены, числовые project ID → плейсхолдер или gitignored `config/*.local.md`.

Прецедент ценен датой, механизмом и цифрой — не именем проекта, в котором случился. Anti-leak pre-commit хук — страховка, а не замена правилу: сработал → почистить и пере-добавить, не обходить `--no-verify`.

**Записи эпохи приватного каталога (195 штук) лежат в `archive/` и остаются приватными.** Граница — происхождение записи, а не дата: они писались до перехода на публикацию, когда обобщать имена было незачем, и половина называет реальные проекты, числовые ID и личные пути. Запись, написанная до перехода, остаётся в архиве, даже если датирована самим днём перехода. Их индекс — `archive/INDEX.md`, тоже приватный (его нет в опубликованном дереве — это ожидаемо). Переносить оттуда запись в публичную часть можно только после чистки.

Правила ссылаются на архивные записи путями вида `improvements/archive/<дата>-<slug>.md`. Такой путь в опубликованном дереве не разрешается — он адресует приватный файл; подробнее — [`ARCHIVE.md`](ARCHIVE.md).

## Index — публичные улучшения (DESC by date)

Колонки: дата создания файла, slug (ссылка на сам improvement-файл), `status` (frontmatter), `target_date` (когда делать replay-аудит), `replay_status` (`pending` = шаблонные placeholders / `interim <дата>` = есть промежуточный срез / `replayed` = заполнено реальными метриками / `n/a` = метрики нет / `superseded` / `reverted` / `deferred`).

| дата | slug | status | target_date | replay_status |
|---|---|---|---|---|
| 2026-12-24 | [gradle-parallel-first](2026-12-24-gradle-parallel-first.md) | applied | 2027-01-07 | pending |
| 2026-12-23 | [apksim-light-checks](2026-12-23-apksim-light-checks.md) | applied | 2027-01-06 | pending |
| 2026-12-23 | [telegram-read](2026-12-23-telegram-read.md) | applied | none | n/a |
| 2026-12-23 | [play-ratings-reviews-history](2026-12-23-play-ratings-reviews-history.md) | applied | none | n/a |
| 2026-12-22 | [opus-5-6-overlay](2026-12-22-opus-5-6-overlay.md) | applied | 2027-01-05 | pending |
| 2026-12-20 | [subagent-model-routing](2026-12-20-subagent-model-routing.md) | applied | 2027-01-05 | pending |
| 2026-12-15 | [branch-progress-statusline](2026-12-15-branch-progress-statusline.md) | applied | 2026-12-29 | pending |
| 2026-12-14 | [skill-agent-listing-trim](2026-12-14-skill-agent-listing-trim.md) | applied | 2026-12-28 | pending |
| 2026-12-14 | [claude-md-trim-auto-commit](2026-12-14-claude-md-trim-auto-commit.md) | applied | 2026-12-28 | pending |
| 2026-12-14 | [duet-link](2026-12-14-duet-link.md) | applied | 2026-12-28 | pending |
| 2026-12-11 | [design-expert-mobile-web-branches](2026-12-11-design-expert-mobile-web-branches.md) | applied | 2026-12-25 | pending |
| 2026-11-29 | [design-expert-expert-sources](2026-11-29-design-expert-expert-sources.md) | applied | 2026-12-13 | pending |
| 2026-11-27 | [gemini-generate](2026-11-27-gemini-generate.md) | applied | 2026-12-11 | pending |
| 2026-11-27 | [codex-second-opinion](2026-11-27-codex-second-opinion.md) | applied | 2026-12-11 | pending |
| 2026-11-24 | [setup-harness-doctor](2026-11-24-setup-harness-doctor.md) | applied | 2026-12-08 | pending |
| 2026-11-20 | [claude-vertex-credits](2026-11-20-claude-vertex-credits.md) | applied | 2026-12-04 | pending |
| 2026-11-20 | [google-ads-expert](2026-11-20-google-ads-expert.md) | applied | 2026-12-04 | pending |
| 2026-11-16 | [hooks-latency-2026-11](2026-11-16-hooks-latency-2026-11.md) | applied | 2026-11-30 | pending |
| 2026-11-16 | [agents-cleanup-2026-11](2026-11-16-agents-cleanup-2026-11.md) | applied | 2026-12-14 | pending |
| 2026-11-16 | [task-gate-trim](2026-11-16-task-gate-trim.md) | applied | 2026-11-30 | pending |
| 2026-11-16 | [harness-review-claude-md](2026-11-16-harness-review-claude-md.md) | applied | 2026-11-30 | pending |
| 2026-11-16 | [testtag-resource-id](2026-11-16-testtag-resource-id.md) | applied | 2026-11-30 | pending |
| 2026-11-16 | [android-tree-nav](2026-11-16-android-tree-nav.md) | applied | 2026-11-30 | pending |
| 2026-11-16 | [worktree-exit-holders](2026-11-16-worktree-exit-holders.md) | applied | 2026-11-30 | pending |
| 2026-11-13 | [app-icon](2026-11-13-app-icon.md) | applied | 2026-11-27 | pending |
| 2026-11-13 | [codex-imagegen](2026-11-13-codex-imagegen.md) | applied | 2026-11-27 | pending |
| 2026-11-06 | [scout-no-turn-limit](2026-11-06-scout-no-turn-limit.md) | applied | 2026-11-20 | pending |
| 2026-11-05 | [design-picker](2026-11-05-design-picker.md) | applied | 2026-11-19 | pending |
| 2026-11-04 | [gcloud-autoapprove](2026-11-04-gcloud-autoapprove.md) | applied | 2026-11-18 | pending |
| 2026-11-03 | [stageshow-vendor](2026-11-03-stageshow-vendor.md) | applied | 2026-11-17 | pending |
| 2026-10-29 | [android-preview-render](2026-10-29-android-preview-render.md) | applied | 2026-11-12 | pending |
| 2026-10-23 | [mcp-scope-subagents](2026-10-23-mcp-scope-subagents.md) | applied | 2026-11-06 | pending |
| 2026-10-22 | [ast-index-worktree](2026-10-22-ast-index-worktree.md) | applied | 2026-11-05 | pending |
| 2026-10-20 | [jira-status-flow](2026-10-20-jira-status-flow.md) | applied | 2026-11-03 | pending |
| 2026-10-20 | [claude-md-diet](2026-10-20-claude-md-diet.md) | applied | 2026-11-03 | pending |
| 2026-10-19 | [ste-ru-paths-links](2026-10-19-ste-ru-paths-links.md) | applied | 2026-11-02 | pending |
| 2026-10-16 | [release-secrets-screen-timeout](2026-10-16-release-secrets-screen-timeout.md) | applied | 2026-10-30 | pending |
| 2026-10-14 | [compose-perf-google-skill](2026-10-14-compose-perf-google-skill.md) | applied | 2026-10-28 | pending |
| 2026-10-13 | [reuse-built-apk](2026-10-13-reuse-built-apk.md) | applied | 2026-10-27 | pending |
| 2026-10-12 | [play-store-data-routing](2026-10-12-play-store-data-routing.md) | applied | 2026-10-26 | pending |
| 2026-10-12 | [opus-5-5-audit-followup](2026-10-12-opus-5-5-audit-followup.md) | applied | 2026-10-26 | pending |
| 2026-10-12 | [opus-5-5-prompt-audit](2026-10-12-opus-5-5-prompt-audit.md) | applied | 2026-10-26 | pending |
| 2026-10-12 | [play-publish-keep-completed-base](2026-10-12-play-publish-keep-completed-base.md) | applied | 2026-10-26 | pending |
| 2026-10-12 | [stale-capability-limits](2026-10-12-stale-capability-limits.md) | applied | 2026-10-26 | pending |
| 2026-10-09 | [paid-api-consent](2026-10-09-paid-api-consent.md) | applied | 2026-10-23 | pending |
| 2026-10-08 | [l2-precision-scope](2026-10-08-l2-precision-scope.md) | applied | 2026-10-22 | pending |
| 2026-10-08 | [replay-defects-fixes](2026-10-08-replay-defects-fixes.md) | applied | 2026-10-22 | pending |
| 2026-10-08 | [harness-latency-fixes](2026-10-08-harness-latency-fixes.md) | applied | 2026-10-22 | pending |
| 2026-10-06 | [revenuecat-plugin-rename](2026-10-06-revenuecat-plugin-rename.md) | applied | 2026-10-20 | pending |
| 2026-10-06 | [harness-contributing](2026-10-06-harness-contributing.md) | applied | 2026-10-20 | pending |
| 2026-10-06 | [video-expert-agent](2026-10-06-video-expert-agent.md) | applied | 2026-10-20 | pending |
| 2026-10-06 | [ste-ru-output-style](2026-10-06-ste-ru-output-style.md) | applied | 2026-10-20 | pending |
| 2026-10-06 | [docs-only-auto-merge](2026-10-06-docs-only-auto-merge.md) | applied | 2026-10-20 | pending |
| 2026-10-05 | [ui-demo-video-skill](2026-10-05-ui-demo-video-skill.md) | applied | 2026-10-19 | pending |
| 2026-10-01 | [sibling-elements-propose](2026-10-01-sibling-elements-propose.md) | applied | 2026-10-20 | pending |
| 2026-10-01 | [artemis-default-guard](2026-10-01-artemis-default-guard.md) | reverted | 2026-10-14 | superseded |
| 2026-09-30 | [artemis-primary-mobile-testing](2026-09-30-artemis-primary-mobile-testing.md) | partially-applied | 2026-10-14 | superseded |
| 2026-09-28 | [delegation-rule-relax](2026-09-28-delegation-rule-relax.md) | applied | 2026-10-12 | pending |
| 2026-09-28 | [worktree-shell-sweep-hook](2026-09-28-worktree-shell-sweep-hook.md) | applied | 2026-10-12 | pending |
| 2026-09-25 | [mcp-memory-on-demand](2026-09-25-mcp-memory-on-demand.md) | applied | 2026-10-09 | pending |
| 2026-09-23 | [opus-5-5-calibration](2026-09-23-opus-5-5-calibration.md) | applied | 2026-10-07 | replayed 2026-10-08 |
| 2026-09-23 | [claude-md-char-trim](2026-09-23-claude-md-char-trim.md) | applied | 2026-10-07 | replayed 2026-10-08 |
| 2026-09-23 | [backlog-triage-skills-and-guard-log](2026-09-23-backlog-triage-skills-and-guard-log.md) | applied | 2026-10-07 | replayed 2026-10-08 |
| 2026-09-18 | [gsutil-to-gcloud-storage](2026-09-18-gsutil-to-gcloud-storage.md) | applied | 2026-10-02 | replayed 2026-10-08 |
| 2026-09-18 | [branch-guard-deny-once](2026-09-18-branch-guard-deny-once.md) | applied | 2026-10-02 | replayed 2026-10-08 |
| 2026-09-15 | [gate-review-tests-relax](2026-09-15-gate-review-tests-relax.md) | applied | 2026-09-29 | replayed 2026-10-08 |
| 2026-09-15 | [hook-timeouts-are-paging](2026-09-15-hook-timeouts-are-paging.md) | applied | 2026-09-29 | replayed 2026-10-08 |
| 2026-09-15 | [doc-writer-dissolve](2026-09-15-doc-writer-dissolve.md) | applied | 2026-09-29 | replayed 2026-10-08 |
| 2026-09-14 | [agent-watchdog-zero-transcript](2026-09-14-agent-watchdog-zero-transcript.md) | applied | 2026-09-28 | replayed 2026-10-08 |
| 2026-09-14 | [task-gate-artifact-handoff](2026-09-14-task-gate-artifact-handoff.md) | applied | 2026-09-28 | replayed 2026-10-08 |
| 2026-09-09 | [workspace-session-control-preflight](2026-09-09-workspace-session-control-preflight.md) | applied | 2026-09-23 | replayed 2026-10-08 |
| 2026-09-09 | [split-compose-feature-expert](2026-09-09-split-compose-feature-expert.md) | applied | 2026-09-23 | replayed 2026-10-08 |
| 2026-09-07 | [account-align](2026-09-07-account-align.md) | applied | 2026-09-21 | replayed 2026-10-08 |
| 2026-09-03 | [harness-inventory-audit](2026-09-03-harness-inventory-audit.md) | applied | 2026-09-17 | replayed 2026-10-08 |
| 2026-09-03 | [fable-5-1-overlay](2026-09-03-fable-5-1-overlay.md) | applied | 2026-09-17 | replayed 2026-10-08 |
| 2026-09-01 | [agents-refactor-effort-and-lazy-refs](2026-09-01-agents-refactor-effort-and-lazy-refs.md) | applied | 2026-09-15 | replayed 2026-10-08 |
| 2026-08-31 | [anthropic-harness-alignment](2026-08-31-anthropic-harness-alignment.md) | applied | 2026-09-14 | replayed 2026-10-08 |
| 2026-08-31 | [worktree-shell-cleanup](2026-08-31-worktree-shell-cleanup.md) | applied | 2026-09-14 | superseded |
| 2026-08-31 | [test-expert-scope-and-cost](2026-08-31-test-expert-scope-and-cost.md) | applied | 2026-09-14 | replayed 2026-10-08 |
| 2026-08-31 | [review-threshold](2026-08-31-review-threshold.md) | applied | 2026-09-14 | replayed 2026-10-08 |
| 2026-08-29 | [device-mirror-skill](2026-08-29-device-mirror-skill.md) | applied | 2026-09-12 | deferred |
| 2026-08-27 | [caveman-lite-default](2026-08-27-caveman-lite-default.md) | reverted | 2026-09-10 | superseded |
| 2026-08-27 | [scroll-clip-rule-covers-rounded-clip](2026-08-27-scroll-clip-rule-covers-rounded-clip.md) | applied | 2026-09-10 | replayed 2026-10-08 |
| 2026-08-27 | [delegation-rule-erosion](2026-08-27-delegation-rule-erosion.md) | applied | 2026-09-10 | replayed |
| 2026-08-26 | [improvements-published](2026-08-26-improvements-published.md) | applied | 2026-09-09 | replayed 2026-10-08 |
| 2026-08-26 | [task-gate-review-fanout](2026-08-26-task-gate-review-fanout.md) | applied | 2026-09-09 | replayed 2026-10-08 |
| 2026-08-26 | [resident-context-trim](2026-08-26-resident-context-trim.md) | applied | 2026-09-09 | replayed 2026-10-08 |
