<#
Открывает, показывает и закрывает сессии Claude Code для Claude Duet.
Сессия — обычное окно терминала с Remote Control в одном проекте.

  pwsh -NoProfile -File duet-link.ps1 start -Path <каталог проекта> [-Name <имя>]
  pwsh -NoProfile -File duet-link.ps1 status
  pwsh -NoProfile -File duet-link.ps1 stop [-Name <имя>] | [-All]

Коды выхода: 0 — готово, 2 — аргументы, 3 — нет claude, 4 — сессия не
подключилась к Remote Control за время ожидания, 5 — сессия не найдена.
#>
param(
    [Parameter(Mandatory, Position = 0)][ValidateSet('start', 'status', 'stop')][string]$Action,
    [string]$Path,
    [string]$Name,
    [switch]$All,
    [int]$TimeoutSec = 60
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$configDir = $env:CLAUDE_CONFIG_DIR ? $env:CLAUDE_CONFIG_DIR : (Join-Path $HOME '.claude')
$settingsFile = Join-Path (Split-Path $PSScriptRoot) 'session-settings.json'

function Stop-WithError([string]$Message, [int]$Code) {
    [Console]::Error.WriteLine("duet-link: $Message")
    exit $Code
}

# Свои сессии узнаём по полному хвосту командной строки, который пишет start:
# одно упоминание «--remote-control duet-x» в чужом промпте совпасть не должно.
function Get-DuetSession {
    Get-CimInstance Win32_Process -Filter "Name='claude.exe'" |
        Where-Object { $_.CommandLine -match '^"?[^"]*claude\.exe"?\s+--permission-mode auto --settings "[^"]*session-settings\.json" --name (duet-[A-Za-z0-9._-]+) --remote-control \1\s*$' } |
        ForEach-Object {
            $sessionName = $Matches[1]
            $registry = Join-Path $configDir "sessions/$($_.ProcessId).json"
            $info = $null
            if (Test-Path $registry) {
                try { $info = Get-Content $registry -Raw | ConvertFrom-Json } catch { $info = $null }
            }
            [pscustomobject]@{
                Name   = $sessionName
                Pid    = $_.ProcessId
                Cwd    = $info.cwd
                State  = $info.status
                Remote = $info.bridgeSessionId
            }
        }
}

function Write-Session($Session) {
    $remote = $Session.Remote ? 'подключён' : 'не подключён'
    $state = $Session.State ? $Session.State : 'запускается или ждёт ответа в окне'
    "$($Session.Name) | pid $($Session.Pid) | $($Session.Cwd) | $state | Remote Control: $remote"
}

if ($Action -eq 'status') {
    $sessions = @(Get-DuetSession)
    if (-not $sessions) { 'Открытых сессий для Duet нет.'; exit 0 }
    $sessions | ForEach-Object { Write-Session $_ }
    exit 0
}

if ($Action -eq 'stop') {
    $sessions = @(Get-DuetSession)
    if (-not $sessions) { Stop-WithError 'открытых сессий для Duet нет' 5 }
    if ($Name) {
        $Name = 'duet-' + ($Name -replace '^duet-', '')
        $sessions = @($sessions | Where-Object Name -eq $Name)
    }
    elseif ($sessions.Count -gt 1 -and -not $All) {
        $sessions | ForEach-Object { Write-Session $_ }
        Stop-WithError 'сессий несколько: укажи -Name или -All' 2
    }
    if (-not $sessions) { Stop-WithError "сессия $Name не найдена" 5 }
    foreach ($session in $sessions) {
        taskkill.exe /PID $session.Pid /T /F | Out-Null
        "Закрыта: $($session.Name)"
    }
    exit 0
}

# start
if (-not $Path) { Stop-WithError 'укажи -Path <каталог проекта>' 2 }
if (-not (Test-Path $Path -PathType Container)) { Stop-WithError "каталога нет: $Path" 2 }
$project = (Resolve-Path $Path).ProviderPath.TrimEnd('\', '/')
if (-not (Test-Path (Join-Path $project '.git'))) {
    Stop-WithError "это не корень git-репозитория: $project. Duet получает доступ к одному проекту, а не к диску" 2
}
$claude = (Get-Command claude.exe -ErrorAction SilentlyContinue).Source
if (-not $claude) { Stop-WithError 'claude.exe не найден в PATH' 3 }

if (-not $Name) { $Name = Split-Path $project -Leaf }
$Name = 'duet-' + (($Name -replace '^duet-', '') -replace '[^A-Za-z0-9._-]', '-').Trim('-', '.')
if ($Name -eq 'duet-') { Stop-WithError 'имя пустое после очистки: укажи -Name латиницей' 2 }

# После EnterWorktree сессия записана с путём worktree, но проект остаётся тем же.
$worktrees = Join-Path $project '.claude\worktrees\'
$opened = @(Get-DuetSession)
$existing = $opened | Where-Object {
    $_.Cwd -eq $project -or ($_.Cwd -and $_.Cwd.StartsWith($worktrees, 'OrdinalIgnoreCase'))
} | Select-Object -First 1
if (-not $existing) {
    $existing = $opened | Where-Object Name -eq $Name | Select-Object -First 1
    if ($existing.Cwd) {
        Write-Session $existing
        Stop-WithError "имя $Name занято другим проектом: задай другое через -Name" 2
    }
}
if ($existing) {
    'Сессия уже открыта:'
    Write-Session $existing
    if ($existing.Remote) { exit 0 }
    Stop-WithError "Remote Control не подключён: ответь на вопрос в окне или набери там /remote-control; не помогло — stop -Name $($existing.Name) и снова start" 4
}

# Remote Control работает только по входу через claude.ai, а переменные родительской
# сессии Claude Code сделали бы новую сессию вложенной. Меняется окружение этого процесса.
Get-ChildItem env: | Where-Object {
    $_.Name -match '^(CLAUDECODE$|CLAUDE_)' -and $_.Name -ne 'CLAUDE_CONFIG_DIR' -or
    $_.Name -in 'ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN'
} | ForEach-Object { Remove-Item "env:$($_.Name)" }

$arguments = "--permission-mode auto --settings `"$settingsFile`" --name $Name --remote-control $Name"
Start-Process -FilePath $claude -ArgumentList $arguments -WorkingDirectory $project | Out-Null

$deadline = (Get-Date).AddSeconds($TimeoutSec)
do {
    Start-Sleep -Seconds 2
    $session = Get-DuetSession | Where-Object Name -eq $Name | Select-Object -First 1
} until ($session.Remote -or (Get-Date) -gt $deadline)

if (-not $session) { Stop-WithError 'окно закрылось: запусти claude в проекте вручную и прочитай ошибку' 4 }
Write-Session $session
if (-not $session.Remote) {
    Stop-WithError "Remote Control не подключился за $TimeoutSec с: посмотри в окно, там может быть вопрос о доверии к каталогу" 4
}
