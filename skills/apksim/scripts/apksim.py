#!/usr/bin/env python3
"""Run an APK in apksim (headless, Docker inside WSL2) and expose it to Windows as an adb device.

  apksim.py start APP.apk [--fresh] [--minutes 60] [-- APKSIM_OPTION...]
  apksim.py status
  apksim.py stop [SERIAL | --all]

Exit codes: 0 ok, 1 failed, 2 setup is missing (the message names the command to run).
"""
import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path, PureWindowsPath

VERSION = "0.103.0"
# pinned by digest: the image runs as root inside WSL, so a re-pushed tag must not change it
IMAGE = (f"ghcr.io/aglose/apksim:{VERSION}"
         "@sha256:89b6428b09c7d28402acc9034adb8e73ce73696bface8c1d5d1bd748c6bb4da6")
DISTRO = os.environ.get("APKSIM_WSL_DISTRO", "Ubuntu")
LABEL = "claude.apksim"
CACHE_VOLUME = "apksim-cache"  # translated classes and app data survive between runs
CACHE_DIR = "/opt/apksim/work/cache"
PORTS = range(5600, 5620)
FIRST_FRAME_TIMEOUT = 120


class Failure(Exception):
    def __init__(self, message, code=1):
        super().__init__(message)
        self.code = code


# --- pure helpers (covered by tests) ---------------------------------------


def wsl_path(path):
    """C:\\a\\b.apk -> /mnt/c/a/b.apk"""
    p = PureWindowsPath(path)
    if not re.fullmatch(r"[A-Za-z]:", p.drive):
        raise Failure(f"нужен локальный путь с буквой диска, а не {path}")
    return "/".join(["/mnt", p.drive[0].lower(), *p.parts[1:]])


def serial(port):
    return f"127.0.0.1:{port}"


def port_of(value):
    m = re.fullmatch(r"(?:(?:127\.0\.0\.1|localhost):)?(\d+)", value)
    if not m:
        raise Failure(f"непонятный serial: {value}")
    return int(m.group(1))


def parse_ps(text):
    """`docker ps` lines '<id> <port> <until> <state> <apk name>' -> list of dicts"""
    rows = []
    for line in text.splitlines():
        parts = line.strip().split(" ", 4)
        if len(parts) == 5 and parts[1].isdigit() and parts[2].isdigit():
            rows.append({"id": parts[0], "port": int(parts[1]), "until": int(parts[2]),
                         "running": parts[3] == "running", "apk": parts[4]})
    return rows


def stale_serials(adb_devices):
    """our serials that adb still lists as offline: the time limit stops the container, not the adb entry"""
    found = re.findall(r"^127\.0\.0\.1:(\d+)\s+offline", adb_devices, re.M)
    return [serial(int(p)) for p in found if int(p) in PORTS]


def name_taken(stderr):
    return "is already in use by container" in stderr


def port_taken(stderr):
    return "port is already allocated" in stderr or "address already in use" in stderr


def expired(rows, now):
    """stopped containers past their time limit: their keeper died together with WSL"""
    return [r["id"] for r in rows if not r["running"] and r["until"] < now]


def docker_create_args(apk, port, fresh, extra, until):
    return [
        # the name reserves the port: docker refuses the second one, whoever asks first
        "docker", "create", "--init", "--name", f"apksim-{port}",
        "--label", f"{LABEL}.until={until}",
        "--label", f"{LABEL}.port={port}", "--label", f"{LABEL}.apk={PureWindowsPath(apk).name}",
        # loopback only: adb has no password
        "-p", f"127.0.0.1:{port}:{port}",
        "-v", f"{CACHE_VOLUME}:{CACHE_DIR}",
        "-v", f"{wsl_path(apk)}:/work/app.apk:ro",
        IMAGE, "--headless", "--adb", str(port),
        # without it adb listens inside the container only and the published port stays "offline" (checked)
        "--control-bind", "0.0.0.0",
        *(["--fresh"] if fresh else []), *extra, "/work/app.apk",
    ]


def keeper_script(container, minutes):
    """Holds WSL awake until `stop` removes the container, and removes it itself after the time limit.

    A crashed app is left in place: its logs are the evidence.
    """
    return (
        f"sleep 30; sync; echo 3 > /proc/sys/vm/drop_caches; "
        f"timeout {minutes * 60} sh -c 'while docker inspect {container} >/dev/null 2>&1; do sleep 10; done'; "
        f"docker rm -f {container}"
    )


# --- side effects ----------------------------------------------------------


def run(args, timeout=60):
    env = {**os.environ, "WSL_UTF8": "1"}
    return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, env=env,
                          encoding="utf-8", errors="replace")


def wsl(*args, timeout=60, check=True):
    # --exec: no shell in between, so arguments arrive as they are
    r = run(["wsl.exe", "-d", DISTRO, "-u", "root", "--exec", *args], timeout)
    if check and r.returncode != 0:
        raise Failure((r.stderr or r.stdout).strip() or f"команда упала: {' '.join(args)}")
    return r


def wsl_running():
    return DISTRO in run(["wsl.exe", "-l", "--running", "-q"]).stdout.split()


def spawn_hidden(args):
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = subprocess.SW_HIDE
    subprocess.Popen(args, startupinfo=si, creationflags=subprocess.CREATE_NEW_CONSOLE, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def adb(*args, timeout=20):
    exe = shutil.which("adb") or str(Path(os.environ.get("LOCALAPPDATA", ""), "Android/Sdk/platform-tools/adb.exe"))
    if not Path(exe).exists():
        raise Failure("adb не найден: поставь Android SDK Platform-Tools", 2)
    return run([exe, *args], timeout)


def disconnect(port):
    """best effort: a hung adb must not stop the cleanup that returns the memory"""
    try:
        adb("disconnect", serial(port))
    except (Failure, subprocess.TimeoutExpired) as e:
        print(f"apksim: adb disconnect {serial(port)} не прошёл: {e}", file=sys.stderr)


def forget_stale():
    for s in stale_serials(adb("devices").stdout):
        disconnect(port_of(s))


def windows_port_free(port):
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def launch(apk, args):
    """-> (port, container id). Takes the first port nobody holds, neither in Docker nor in Windows."""
    until = int(time.time()) + args.minutes * 60
    for port in PORTS:
        if not windows_port_free(port):
            continue
        r = wsl(*docker_create_args(apk, port, args.fresh, args.extra, until), check=False)
        if r.returncode != 0:
            if name_taken(r.stderr):
                continue
            raise Failure(r.stderr.strip())
        container = r.stdout.strip()
        r = wsl("docker", "start", container, check=False)
        if r.returncode == 0:
            return port, container
        wsl("docker", "rm", "-f", container, check=False)
        if not port_taken(r.stderr):
            raise Failure(r.stderr.strip())
    raise Failure(f"заняты все порты {PORTS.start}-{PORTS.stop - 1}: посмотри apksim.py status")


def check_setup():
    if DISTRO not in run(["wsl.exe", "-l", "-q"]).stdout.split():
        raise Failure(f"нет дистрибутива WSL «{DISTRO}»: wsl --install -d {DISTRO}", 2)
    if wsl("which", "docker", check=False).returncode != 0:
        raise Failure(f"в WSL нет Docker: wsl -d {DISTRO} -u root -- apt-get install -y docker.io", 2)
    for _ in range(20):  # right after WSL starts the service needs a few seconds
        if wsl("docker", "info", check=False).returncode == 0:
            break
        time.sleep(1)
    else:
        raise Failure(f"Docker в WSL не отвечает: wsl -d {DISTRO} -u root -- systemctl status docker", 2)
    if wsl("docker", "image", "inspect", IMAGE, check=False).returncode != 0:
        raise Failure(f"нет образа apksim (около 600 МБ): wsl -d {DISTRO} -u root -- docker pull {IMAGE}", 2)


def instances():
    label = lambda key: f'{{{{.Label "{LABEL}.{key}"}}}}'  # noqa: E731
    fmt = f"{{{{.ID}}}} {label('port')} {label('until')} {{{{.State}}}} {label('apk')}"
    return parse_ps(wsl("docker", "ps", "-a", "--filter", f"label={LABEL}.port", "--format", fmt).stdout)


def logs(container):
    r = wsl("docker", "logs", container, check=False)
    return r.stdout + r.stderr


def wait_first_frame(container):
    deadline = time.monotonic() + FIRST_FRAME_TIMEOUT
    while time.monotonic() < deadline:
        text = logs(container)
        m = re.search(r"first-frame\s+(\d+) ms", text)
        if m:
            return int(m.group(1))
        state = wsl("docker", "inspect", "-f", "{{.State.Running}} {{.State.ExitCode}}", container).stdout.split()
        if state[0] != "true":
            raise Failure(f"приложение завершилось с кодом {state[1]} до первого кадра:\n{tail(text)}")
        time.sleep(1)
    raise Failure(f"нет первого кадра за {FIRST_FRAME_TIMEOUT} с:\n{tail(logs(container))}")


def tail(text, lines=25):
    return "\n".join(line[:300] for line in text.strip().splitlines()[-lines:])


def start(args):
    apk = Path(args.apk).resolve()
    if not apk.is_file():
        raise Failure(f"файл не найден: {apk}")
    check_setup()
    forget_stale()
    for container in expired(instances(), time.time()):
        wsl("docker", "rm", "-f", container, check=False)
    port, container = launch(str(apk), args)
    try:
        spawn_hidden(["wsl.exe", "-d", DISTRO, "-u", "root", "--exec", "sh", "-c",
                      keeper_script(container, args.minutes)])
        frame = wait_first_frame(container)
        adb("connect", serial(port))
        if adb("-s", serial(port), "get-state").stdout.strip() != "device":
            raise Failure(f"adb не видит {serial(port)}")
        # Linux keeps the APK and the translated classes in its file cache; without this WSL holds about 1 GB more
        wsl("sh", "-c", "sync; echo 3 > /proc/sys/vm/drop_caches")
    except BaseException:
        wsl("docker", "rm", "-f", container, check=False)
        disconnect(port)
        raise
    print(json.dumps({"serial": serial(port), "apk": str(apk), "first_frame_ms": frame,
                      "auto_stop_minutes": args.minutes}, ensure_ascii=False))


def status(_args):
    forget_stale()
    if not wsl_running():
        print("apksim не запущен, WSL выключена")
        return
    rows = instances()
    if not rows:
        print("apksim не запущен")
        return
    used = wsl("docker", "stats", "--no-stream", "--format", "{{.ID}} {{.MemUsage}}").stdout
    memory = dict(line.split(" ", 1) for line in used.splitlines() if " " in line)
    for i in rows:
        print(f"{serial(i['port'])}  {i['apk']}  "
              f"{memory.get(i['id'], '?') if i['running'] else 'приложение завершилось, лог: docker logs ' + i['id']}")


def stop(args):
    if not args.serial and not args.all:
        raise Failure("укажи serial или --all: рядом может работать другая сессия")
    if not wsl_running():
        forget_stale()
        print("apksim не запущен, WSL выключена")
        return
    rows = [i for i in instances() if args.all or i["port"] == port_of(args.serial)]
    if not rows:
        raise Failure(f"нет запущенного {args.serial or 'apksim'}")
    for i in rows:
        wsl("docker", "rm", "-f", i["id"])
        disconnect(i["port"])
        print(f"остановлен {serial(i['port'])}  {i['apk']}")
    # WSL is not shut down by force: once nothing uses it, it stops by itself and returns the memory


def parse_args(argv):
    extra = []
    if "--" in argv:
        cut = argv.index("--")
        argv, extra = argv[:cut], argv[cut + 1:]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("start")
    p.add_argument("apk")
    p.add_argument("--fresh", action="store_true", help="стереть данные приложения")
    p.add_argument("--minutes", type=int, default=60, help="через сколько минут остановить самому")
    p.set_defaults(func=start)
    p = sub.add_parser("status")
    p.set_defaults(func=status)
    p = sub.add_parser("stop")
    p.add_argument("serial", nargs="?")
    p.add_argument("--all", action="store_true")
    p.set_defaults(func=stop)
    args = parser.parse_args(argv)
    args.extra = extra
    if args.command == "start" and args.minutes < 1:
        parser.error("--minutes: нужно число от 1")  # `timeout 0` would mean no limit at all
    return args


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        args.func(args)
    except Failure as e:
        print(f"apksim: {e}", file=sys.stderr)
        return e.code
    except subprocess.TimeoutExpired as e:
        print(f"apksim: команда не ответила за {e.timeout:.0f} с: {' '.join(map(str, e.cmd))[:200]}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
