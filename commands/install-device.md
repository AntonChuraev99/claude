---
allowed-tools: Bash(adb:*), Bash(./gradlew:*), Bash(./gradlew.bat:*), Bash(python:*), Bash(ls:*), Bash(file:*), Glob, Grep, Read, AskUserQuestion
description: Install debug APK on connected physical Android device — reinstalls an already built APK if it is newer than the last source edit, otherwise builds (auto-detects app module via com.android.application plugin — AGP 9 KMP split aware, handles multi-device; uninstalls the installed app on a version or signature conflict)
---

# Install APK on Physical Device

Установить debug APK текущего Android/KMP-проекта на подключённое **физическое** устройство (USB или Wi-Fi debugging). APK, собранный после последней правки, переустанавливается без сборки (Шаг 4); собирать — только когда его нет или он старше правок.

Команда выполняется только при явном запуске пользователя: он сам вызвал `/install-device` либо ответил «Установить на <MODEL> сейчас» на `AskUserQuestion` из `task-gate` 5.1b — этот ответ и есть явный запуск. Согласие относится к сборке после последней правки кода: просьба поставить, высказанная до правки, на следующую сборку не переносится. Все шаги — последовательно. На любом fail — понятное сообщение и stop, не пытаться обходить.

## Шаг 1. Проверить, что мы в Gradle-проекте

Через `Glob` найти в текущей рабочей директории `settings.gradle.kts` или `settings.gradle`. Если ни одного нет — вывести и завершить:

> ❌ Не похоже на Gradle-проект (нет `settings.gradle[.kts]` в текущей директории). Запусти команду из корня Android/KMP проекта.

## Шаг 2. Auto-detect app-модуля

**Источник истины — `com.android.application` plugin, а не имена директорий.** В современных KMP-проектах с AGP 9 module split распространённая ловушка: `composeApp` — это **KMP library** (без application plugin), а Android app лежит в отдельном модуле (`androidApp`, `app`). Полагаться на знакомое имя директории нельзя.

**Алгоритм:**

1. Через `Grep` собрать кандидатов:
   - pattern: `com\.android\.application|androidApplication`
   - glob: `**/build.gradle*`
   - output_mode: `content`, `-n: true` (нужны строки чтобы отфильтровать `apply false`)

2. **Отфильтровать декларации `apply false`.** Root `build.gradle.kts` обычно содержит `alias(libs.plugins.androidApplication) apply false` или `id("com.android.application") apply false` — это plugin-management, **не** активный application module. Для каждой найденной строки:
   - Если в строке есть `apply false` или `apply(false)` — пропустить.
   - Иначе считать файл кандидатом.

3. **Исключить root build** — если матч в `./build.gradle*` (нет директории-модуля перед именем файла), пропустить.

4. **Извлечь имена модулей** из путей кандидатов: `<module>/build.gradle.kts` → `MODULE = <module>` (для вложенных — `<group>/<module>` → Gradle path `:<group>:<module>`).

5. Случаи:
   - **1 кандидат** — это `MODULE`, продолжить.
   - **2+ кандидатов** (multi-app: app + benchmark; разные flavors модулей) — `AskUserQuestion`, options = найденные модули.
   - **0 кандидатов** — вывести и завершить:
     > ❌ Не найден модуль с активным плагином `com.android.application` (все упоминания — `apply false` или в root). Проверь, что это Android-проект и что есть модуль-app.

**Sanity-check (Recommended).** Если найденный `MODULE` совпадает с `composeApp`, **дополнительно** убедиться что в его `build.gradle.kts` нет `com.android.kotlin.multiplatform.library` или `kotlin("multiplatform")` без `com.android.application` — это сигнал что произошёл AGP 9 split и application module теперь где-то ещё. В этом случае повторить grep с фильтром, исключив `composeApp/build.gradle*` из списка кандидатов.

## Шаг 3. Найти физическое устройство

Запустить:

```bash
adb devices -l
```

Если команда не нашлась (`command not found` / `'adb' is not recognized`):

> ❌ `adb` не найден в PATH. Установи Android SDK Platform-Tools и добавь в PATH (`$ANDROID_HOME/platform-tools`).

**Парсинг.** Игнорировать первую строку `List of devices attached` и пустые строки. Каждая валидная строка — `<serial>  <state>  [product:... model:... device:... transport_id:...]`.

**Физическое устройство** = `state == "device"` И **serial НЕ начинается с `emulator-` и НЕ вида `127.0.0.1:56NN`** (это симулятор из скилла `apksim`).

Случаи:

- **0 физических** — вывести и завершить:
  > ❌ Физическое устройство не найдено. Проверь:
  > - USB-кабель подключён (или Wi-Fi debugging активен)
  > - На устройстве включена «Отладка по USB» (Developer options → USB debugging)
  > - На устройстве принято разрешение для этого хоста (state НЕ должен быть `unauthorized` или `offline`)
  > - Драйвер устройства установлен (Windows)
  >
  > Текущий вывод `adb devices -l`:
  > ```
  > <полный вывод>
  > ```

- **1 физическое** — использовать его, сохранить `SERIAL` и `MODEL` (из `model:` в выводе).

- **2+ физических** — `AskUserQuestion` с options = `<MODEL> (<SERIAL>)` для каждого.

## Шаг 4. Свежий APK — переустановить, иначе собрать

**Сначала — уже собранный APK.** `Glob` `<MODULE>/build/outputs/apk/debug/*.apk`. Нашёлся (несколько — выбрать как в Шаге 5) — проверить, собран ли он после последней правки:

```bash
python ~/.claude/scripts/apk-freshness.py "<APK>" --root .
```

- `FRESH` (exit 0) — сборку пропустить: `APK_PATH = <APK>`, сразу Шаг 6. В отчёт — строка `Сборка: пропущена, APK свежее правок (built <время>)`.
- `STALE` (exit 1), `ERROR` (exit 2) или APK нет — собрать ниже.
- Пользователь сказал «пересобери», «clean build», «с нуля» — собирать без проверки.

Скрипт сравнивает mtime APK со всеми не-ignored файлами репозитория и их каталогами: новее хоть один (правка, `git rm`/`git mv`, `git checkout` другой ветки, pull) — `STALE`. Проверка не видит gitignored-конфиги (`local.properties`, `secrets.properties`, `keystore.properties`, ignored `google-services.json`) и build-параметры вне репозитория (env, `~/.gradle/gradle.properties`): они правились после сборки — собирать.

```bash
./gradlew :$MODULE:assembleDebug
```

На Windows, если `./gradlew` падает с `command not found` — повторить через `./gradlew.bat`.

Если сборка упала — вывести последние ~30 строк вывода gradle и завершить:
> ❌ Сборка упала. См. вывод выше. Команда не продолжается.

## Шаг 5. Найти собранный APK

`Glob` `<MODULE>/build/outputs/apk/debug/*.apk`.

- Если ноль — вывести:
  > ❌ Сборка прошла, но APK не найден в `<MODULE>/build/outputs/apk/debug/`. Проверь конфигурацию buildTypes.

- Если один — взять.

- Если несколько (flavors) — `AskUserQuestion` с списком имён файлов.

Сохранить как `APK_PATH`.

## Шаг 6. Установка

```bash
adb -s "$SERIAL" install -r "$APK_PATH"
```

Если упало — обработать по причине:

| Ошибка | Действие |
|---|---|
| `INSTALL_FAILED_VERSION_DOWNGRADE` | На устройстве более новая версия (другой флейвор/сессия). **Сразу** `adb -s "$SERIAL" uninstall <package>`, затем повторить install. Не спрашивать. |
| `INSTALL_FAILED_UPDATE_INCOMPATIBLE` | Подпись установленной сборки отличается. **Сразу** `adb -s "$SERIAL" uninstall <package>`, затем повторить install. Не спрашивать. |
| `INSTALL_FAILED_INSUFFICIENT_STORAGE` | На устройстве нет места — сообщить и завершить. |
| `INSTALL_FAILED_USER_RESTRICTED` | Устройство блокирует установку из ADB — разреши на устройстве. |

`uninstall` при конфликте версии/подписи — **штатный шаг, делать автоматически** (данные того приложения теряются; для debug-проверки это норма). Устройство может быть общим с другой Claude-сессией — если install конфликтует, это чужая сборка; переустановка своей — ожидаемое поведение, подтверждение НЕ требуется. `<package>` для uninstall = `applicationId` (Шаг 7) или из `adb -s "$SERIAL" shell pm list packages | grep <hint>`. Сообщить в отчёте, что была переустановка (какая версия/подпись заменена), но не блокироваться на подтверждении.

## Шаг 7. Запуск приложения

После установки запусти приложение, не спрашивая: пользователь ставит APK, чтобы сразу проверить правку.

Через `Read` или `Grep` найти `applicationId` в `<MODULE>/build.gradle.kts` или `<MODULE>/build.gradle`:
- Kotlin DSL: `applicationId\s*=\s*"([^"]+)"`
- Groovy: `applicationId\s+"([^"]+)"`

Запустить LAUNCHER-activity через `am start`:

```bash
adb -s "$SERIAL" shell "am start -W -n \$(cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.LAUNCHER $PACKAGE | tail -n 1)"
```

Успех = `Status: ok` в выводе.

❌ Не запускать через `monkey -p ... 1`: после него у пользователя включается автоповорот (`accelerometer_rotation` 0 → 1). Проверено на Pixel 9, Android 17.

Fallback, если в выводе нет `Status: ok` (нет LAUNCHER-activity — тогда `am` пишет `Error` или `Bad component name`):

```bash
adb -s "$SERIAL" shell am start -n "$PACKAGE/.MainActivity"
```

`applicationId` не найден (`namespace` без `applicationId`, нестандартный DSL) ИЛИ оба запуска упали — сказать об этом в финальном отчёте строкой `Запуск: ❌ не удалось — <причина>, запусти из лаунчера`. Молча пропускать нельзя: пользователь ждёт запущенное приложение и будет смотреть на устройство.

Запуск приложения — часть установки. Навигация по экранам и проверка UI — не задача этой команды: их ведёт `/mcp-mobile-test`.

## Шаг 8. Финальный отчёт

Вывести в чат:

```
✅ APK установлен и запущен
   Устройство: <MODEL> (<SERIAL>)
   Модуль:     <MODULE>
   APK:        <APK_PATH>
   Сборка:     собран сейчас | пропущена, APK свежее правок (built <время>)
   Запущен:    <PACKAGE>
```

Запуск не удался (Шаг 7) — вместо `Запущен:` строка `Запуск: ❌ <причина> — запусти из лаунчера`, а заголовок остаётся `✅ APK установлен`.

## Запреты

- ❌ Не использовать `./gradlew installDebug` — он ставит на ВСЕ подключённые устройства разом, контроль теряется.
- ❌ Не запускать `adb kill-server` / `adb start-server` без явной просьбы.
- ❌ Не удалять APK-файлы сборки с диска.
