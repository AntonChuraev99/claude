---
date: 2026-12-11
slug: design-expert-mobile-web-branches
status: applied
goal: design-expert даёт лучший мобильный дизайн — мобильные гайдлайны для мобильного, веб для веба, без устаревших и противоречащих правил
metric: доля мобильных DESIGN_SPEC, где у каждого перехода в «Флоу» указано поведение Back и нет правил чужой ветки (drawer на expanded, CSS-кривые на нативе), по транскриптам спавнов design-expert
baseline_date: 2026-12-11
target_date: 2026-12-25
---

# design-expert: развилка мобильный / веб и свежий мобильный канон

## Цель

Пользователь: «найти и установить лучшие скиллы для мобильного дизайна в субагента на дизайн», «цель — лучший дизайн», «отрефакторить субагента, удалить устаревшие инструкции и добавить актуальные», «развилка на мобильный и веб дизайн».

## Baseline (2026-12-11)

- Одна таблица источников на обе платформы; мобильные и веб-строки перемешаны, приоритета при конфликте нет, кроме строки «бриф, дизайн-система и Material 3 / HIG главнее».
- Устаревшее в мобильных источниках: drawer на expanded (`material-3-skill`, `impeccable/android.md`, playbook), `calculateWindowSizeClass`, legacy easing вместо `MotionScheme`, матрица снимков без fontScale 2.0. Classes Large/XL не упомянуты.
- Нет источника по поведению: push / replace / sheet, one-way doors, Back, predictive back, жесты, хаптика, разрешения, уведомления.
- `impeccable/reference/ios.md` установлен, но в таблице нет; iOS не описан вовсе.
- Индекс памяти агента `MEMORY.md` — 25 KB при лимите 15 KB: хвост агент не видит.
- Тело 11 950 символов, description 1 497.

## Гипотеза

Явная развилка по платформе с лестницей приоритетов и канон поправок поверх сторонних скиллов уберут перенос правил между платформами и устаревшие решения M3, а поле «Флоу» с Back закроет класс дефектов, которые не видно на скриншоте.

## Изменения

- Отбор: 3 параллельных агента сравнили кандидатов (skills.sh: `ehmo/platform-design-skills`, `wshobson/agents`, `ui-ux-pro-max`, `Appllama`, `ceorkm`, `wondelai/ios-hig-design`, `material-expressive-skill`, 18 новых скиллов Emil Kowalski и 4 поисковых) с текущим набором по UNIQUE / OVERLAP / CONTRADICTIONS. Отвергнутые и причины — `agents/design-expert/README.md`.
- Vendor-копия (gitignored `agent-memory/design-expert/vendor/`): Emil `choreograph`, `gestures`, `apple-design`, `fix-layout-shift/CATALOG.md`; `material-expressive-skill` `expressive-principles.md`, `api-version-matrix.md`.
- Новый `agents/design-expert/mobile-canon.md`: поправки M3 Expressive (expanded rail, `currentWindowAdaptiveInfoV2` и классы Large/XL, `MotionScheme`, snackbar над FAB, fontScale 2.0, ripple), навигация и Back, жесты, хаптика, числа, системные поверхности Android, цвет оболочки против акцента, анти-slop с подсчётом. Пересказ `ehmo` (android) и `Appllama` под Compose, MIT.
- `agents/design-expert.md`: таблица источников разделена на общее ядро, мобильную ветку (Android, iOS), веб-ветку и критику; лестница приоритетов при конфликте; числа motion на нативе — только платформа; поле «Флоу» требует Back у каждого перехода; experimental-компонент с fallback; в «Чем докажешь» — запрет правил чужой ветки и счёт анти-slop. Description: iOS-вид CMP. Тело 11 950 → 12 958 символов (зона исключения 11–13k: прирост — таблицы-каталоги ветвей, их по `subagent-authoring` не выносят); description 1 497 → 1 495.
- `agents/design-expert/README.md`: установка vendor-копий, таблица «что берёт агент» по ветвям, список отвергнутых 2026-12-11.
- `mobile-canon.md` разделён по области: iOS берёт из канона только навигацию без predictive back и анти-slop; Back, жесты, motion iOS — по HIG.
- Вне репо (gitignored), сразу после merge: playbook — drawer, `calculateWindowSizeClass`, easing заменяются ссылками на канон; индекс `MEMORY.md` сжимается до ≤ 15 KB.

## Target

К 2026-12-25: в ≥ 80 % мобильных DESIGN_SPEC у каждого перехода указан Back; ни одна мобильная спека не предлагает drawer на expanded и не берёт кривые Emil; веб-спеки не ссылаются на компоненты Material 3.

## Replay (заполняется через N дней)
