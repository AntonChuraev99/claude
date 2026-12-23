#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "telethon==1.46.0",
#   "keyring==25.7.0",
#   "qrcode==8.3.1",
# ]
# ///
"""Read-only access to the user's Telegram account through Telethon.

Subcommands:
  login                     QR login; a human runs it in their own terminal
  status                    logged in or not
  read    [--chat C]        latest messages, newest first
  search  [--chat C] -- Q   server-side search inside one chat
  dialogs                   list chats
  logout                    revoke the session and forget it

Exit codes: 2 arguments or chat not found, 3 interactive terminal required,
4 not logged in or session revoked, 5 network or API error, 130 cancelled.

The session key gives full access to the account, so it lives only in Windows
Credential Manager, and the client refuses every request outside a read list.
"""
import argparse
import asyncio
import datetime as dt
import getpass
import json
import logging
import os
import re
import struct
import sys

import keyring
import qrcode
from keyring.backends.Windows import WinVaultKeyring
from keyring.errors import PasswordDeleteError
from telethon import TelegramClient, errors, helpers, utils
from telethon.sessions import StringSession
from telethon.tl import functions, types

SERVICE = "claude-telegram-read"
ENTRY = "session"
SERVICE_CHAT_ID = 777000  # Telegram's own chat: it receives login codes
QR_ATTEMPTS = 5
PASSWORD_ATTEMPTS = 3
EMPTY_PASSWORD_LIMIT = 5  # empty answers do not use up attempts
LOGOUT_TIMEOUT = 30  # seconds
RUN_HINT = "uv run --script skills/telegram-read/scripts/tg.py"

READ_REQUESTS = frozenset({
    functions.help.GetConfigRequest,
    functions.updates.GetStateRequest,
    functions.updates.GetDifferenceRequest,
    functions.updates.GetChannelDifferenceRequest,
    functions.users.GetUsersRequest,
    functions.channels.GetChannelsRequest,
    functions.messages.GetChatsRequest,
    functions.contacts.ResolveUsernameRequest,
    functions.messages.GetDialogsRequest,
    functions.messages.GetHistoryRequest,
    functions.messages.SearchRequest,
})
MODE_REQUESTS = {
    "read": READ_REQUESTS,
    "login": READ_REQUESTS | {
        functions.auth.ExportLoginTokenRequest,
        functions.auth.ImportLoginTokenRequest,
        functions.account.GetPasswordRequest,
        functions.auth.CheckPasswordRequest,
    },
    "logout": READ_REQUESTS | {functions.auth.LogOutRequest},
}
# Errors that mean the server no longer accepts this session. AuthKeyNotFound is
# not one of them: Telethon documents that it can be temporary.
REVOKED_ERRORS = (errors.UnauthorizedError, errors.AuthKeyError)


class Failure(Exception):
    def __init__(self, message, code):
        super().__init__(message)
        self.code = code


class DamagedEntry(Failure):
    def __init__(self):
        super().__init__("the stored entry is damaged; run logout, then login", 4)


class ReadOnlyViolation(Exception):
    pass


class ReadOnlyClient(TelegramClient):
    """Telethon client that sends only allow-listed requests.

    `client(request)` and every high-level method go through `_call`. Telethon
    adds its InvokeWithoutUpdates wrapper after this check, so a wrapper passed
    in by a caller is rejected like any other unlisted type.
    """

    def __init__(self, *args, mode="read", **kwargs):
        self._allowed = MODE_REQUESTS[mode]
        super().__init__(*args, **kwargs)

    async def _call(self, sender, request, ordered=False, flood_sleep_threshold=None):
        if utils.is_list_like(request):
            request = list(request)  # a generator must not be consumed by the check
        for item in request if isinstance(request, list) else [request]:
            if type(item) not in self._allowed:
                raise ReadOnlyViolation(f"request {type(item).__name__} is not allowed")
        return await super()._call(sender, request, ordered=ordered,
                                   flood_sleep_threshold=flood_sleep_threshold)


def make_client(creds, mode):
    try:
        session = StringSession(creds.get("session"))
    except (ValueError, struct.error):
        raise DamagedEntry() from None
    return ReadOnlyClient(
        session, creds["api_id"], creds["api_hash"],
        mode=mode,
        # QR login is signalled by an update. Logout needs them on too: with
        # them off Telethon wraps the request, and it confirms the ack-only
        # answer to auth.logOut just for a bare LogOutRequest.
        receive_updates=mode in ("login", "logout"),
        flood_sleep_threshold=0,
        device_model=SERVICE,  # recognisable in Telegram's list of active sessions
    )


# ---------- credential store ----------

def vault():
    backend = keyring.get_keyring()
    if type(backend) is not WinVaultKeyring:
        raise Failure("keyring backend is not Windows Credential Manager "
                      f"({type(backend).__name__}); refusing to read or write the session", 4)
    # The default persistence roams with a domain profile.
    backend.persist = "local machine"
    return backend


def load_creds():
    raw = vault().get_password(SERVICE, ENTRY)
    if not raw:
        return None
    try:
        data = json.loads(raw)
        creds = {"api_id": int(data["api_id"]), "api_hash": str(data["api_hash"]),
                 "session": str(data["session"])}
    except (ValueError, KeyError, TypeError):
        raise DamagedEntry() from None
    if not creds["session"]:
        raise DamagedEntry()
    return creds


def delete_creds():
    try:
        vault().delete_password(SERVICE, ENTRY)
    except PasswordDeleteError:
        pass


def save_creds(creds):
    # WinVaultKeyring copies an existing entry to a second target before
    # overwriting it, which would leave an old session behind.
    delete_creds()
    vault().set_password(SERVICE, ENTRY, json.dumps(creds))


def require_creds():
    creds = load_creds()
    if not creds:
        raise Failure(f"not logged in. The user runs in their own terminal: {RUN_HINT} login", 4)
    return creds


# ---------- client helpers ----------

async def with_client(creds, mode, action):
    client = make_client(creds, mode)
    try:
        await client.connect()
        return await action(client)
    finally:
        await client.disconnect()


async def require_me(client):
    me = await client.get_me()
    if me is None:
        raise Failure("the session is revoked or expired; run logout, then login", 4)
    return me


def clean(text):
    """Drop control characters: message text must not drive the terminal."""
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]", "", text or "")


def peer_user_id(peer):
    return getattr(peer, "user_id", None)


def refuse_service_chat():
    raise Failure("the Telegram service chat holds login codes and is never read", 2)


def dialog_kind(entity):
    if isinstance(entity, types.User):
        return "bot" if entity.bot else "user"
    if isinstance(entity, types.Channel) and not entity.megagroup:
        return "channel"
    return "group"


def username_of(entity):
    name = getattr(entity, "username", None)
    if name:
        return name
    for item in getattr(entity, "usernames", None) or []:
        if item.active:
            return item.username
    return None


def dialog_row(dialog):
    return {"id": dialog.id, "type": dialog_kind(dialog.entity),
            "title": clean(dialog.name), "username": username_of(dialog.entity)}


async def resolve_chat(client, chat):
    """Input peer for 'me', '@username', a numeric id or an exact dialog title."""
    if chat == "me":
        return types.InputPeerSelf()
    if chat.startswith("@"):
        if not re.fullmatch(r"@\w{3,64}", chat, re.ASCII):
            raise Failure(f"not a username: {chat}", 2)
        try:
            found = await client(functions.contacts.ResolveUsernameRequest(chat[1:]))
        except (errors.UsernameNotOccupiedError, errors.UsernameInvalidError):
            raise Failure(f"chat not found: {chat}", 2) from None
        wanted = utils.get_peer_id(found.peer)
        for entity in [*found.users, *found.chats]:
            if utils.get_peer_id(entity) == wanted:
                peer = utils.get_input_peer(entity, allow_self=False)
                break
        else:
            raise Failure(f"chat not found: {chat}", 2)
    else:
        number = int(chat) if re.fullmatch(r"-?\d+", chat) else None
        if number == SERVICE_CHAT_ID:
            refuse_service_chat()
        matches = [d async for d in client.iter_dialogs()
                   if (d.id == number if number is not None else d.name == chat)]
        if not matches:
            raise Failure(f"chat not found: {chat}", 2)
        if len(matches) > 1:
            rows = "\n".join("  {id}  {type}  {title}  {username}".format(
                **{**r, "username": r["username"] or ""}) for r in map(dialog_row, matches))
            raise Failure(f"several chats are named '{chat}', pass an id:\n{rows}", 2)
        peer = matches[0].input_entity
    if peer_user_id(peer) == SERVICE_CHAT_ID:
        refuse_service_chat()
    return peer


# ---------- messages ----------

def from_service_chat(message):
    fwd = getattr(message, "fwd_from", None)
    peers = [getattr(message, "from_id", None), getattr(message, "saved_peer_id", None)]
    if fwd:
        peers += [fwd.from_id, fwd.saved_from_peer, getattr(fwd, "saved_from_id", None)]
    return any(peer_user_id(p) == SERVICE_CHAT_ID for p in peers)


def message_urls(message):
    urls = []
    text = helpers.add_surrogate(message.message or "")  # entity offsets are UTF-16
    for ent in getattr(message, "entities", None) or []:
        if isinstance(ent, types.MessageEntityTextUrl):
            urls.append(ent.url)
        elif isinstance(ent, types.MessageEntityUrl):
            urls.append(helpers.del_surrogate(text[ent.offset:ent.offset + ent.length]))
    page = getattr(getattr(message, "media", None), "webpage", None)
    urls.append(getattr(page, "url", None))
    for row in getattr(getattr(message, "reply_markup", None), "rows", None) or []:
        urls += [getattr(button, "url", None) for button in row.buttons]
    return list(dict.fromkeys(clean(u) for u in urls if u))


def media_kind(message):
    media = getattr(message, "media", None)
    if media is None:
        action = getattr(message, "action", None)
        return f"service: {type(action).__name__}" if action else None
    if isinstance(media, types.MessageMediaDocument):
        attrs = getattr(media.document, "attributes", None) or []
        kind = "document"
        for attr in attrs:
            if isinstance(attr, types.DocumentAttributeSticker):
                kind = "sticker"
            elif isinstance(attr, types.DocumentAttributeAnimated):
                kind = "gif"
            elif isinstance(attr, types.DocumentAttributeVideo) and kind == "document":
                kind = "video"
            elif isinstance(attr, types.DocumentAttributeAudio):
                kind = "voice" if attr.voice else "audio"
        names = [a.file_name for a in attrs if isinstance(a, types.DocumentAttributeFilename)]
        return f"{kind}: {clean(names[0])}" if names else kind
    return type(media).__name__.removeprefix("MessageMedia").lower()


def forward_info(message):
    header = getattr(message, "fwd_from", None)
    if not header:
        return None
    forward = getattr(message, "forward", None)
    source = getattr(forward, "chat", None) or getattr(forward, "sender", None)
    name = (utils.get_display_name(source) if source else "") or header.from_name or header.post_author
    username = username_of(source) if source else None
    url = f"https://t.me/{username}/{header.channel_post}" if username and header.channel_post else None
    return {"name": clean(name) or "unknown source", "url": url}


def message_row(message):
    return {"id": message.id,
            "date": message.date.astimezone().strftime("%Y-%m-%d %H:%M"),
            "forwarded": forward_info(message),
            "text": clean(getattr(message, "message", None)),
            "urls": message_urls(message),
            "media": media_kind(message)}


def format_message(row):
    lines = [f"#{row['id']}  {row['date']}"]
    fwd = row["forwarded"]
    if fwd:
        lines.append(f"forwarded from: {fwd['name']}" + (f" ({fwd['url']})" if fwd["url"] else ""))
    if row["media"]:
        lines.append(f"media: {row['media']}")
    # Indented so that message text cannot pass for a header line.
    lines += ["    " + line for line in row["text"].split("\n")] if row["text"] else []
    lines += [f"url: {u}" for u in row["urls"]]
    return "\n".join(lines)


async def collect(client, peer, limit, since, queries):
    """Messages of one chat, newest first, without duplicates across queries.

    Also returns the queries (None for a plain read) that left older messages
    behind the limit.
    """
    found, truncated = {}, []
    for query in queries or [None]:
        extra = {"search": query} if query is not None else {}
        received = 0  # hidden messages count too: the limit is about fetching
        # One message over the limit tells whether anything is left.
        async for message in client.iter_messages(peer, limit=limit + 1, **extra):
            if since and message.date < since:
                break
            if received == limit:
                truncated.append(query)
                break
            received += 1
            if not from_service_chat(message):
                found[message.id] = message
    return [message_row(found[i]) for i in sorted(found, reverse=True)], truncated


# ---------- commands ----------

def is_console(stream):
    """isatty() is also true for NUL on Windows, so ask for a console handle."""
    try:
        if not stream.isatty():
            return False
        if os.name != "nt":
            return True
        import ctypes
        import msvcrt
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        handle = msvcrt.get_osfhandle(stream.fileno())
        return bool(kernel32.GetConsoleMode(handle, ctypes.byref(wintypes.DWORD())))
    except (AttributeError, OSError, ValueError):
        return False


def show_qr(url):
    code = qrcode.QRCode(border=2)
    code.add_data(url)
    code.print_ascii(invert=True)
    sys.stdout.flush()


async def qr_sign_in(client):
    qr = await client.qr_login()
    for attempt in range(QR_ATTEMPTS):
        try:
            if attempt:
                await qr.recreate()
                print("The code expired, here is a new one.")
            waiting = asyncio.ensure_future(qr.wait())
            await asyncio.sleep(0)  # wait() must be listening before the scan
            print("Telegram on the phone: Settings > Devices > Link Desktop Device, then scan:")
            show_qr(qr.url)
            await waiting
            return
        except asyncio.TimeoutError:
            continue
        except errors.SessionPasswordNeededError:
            await password_sign_in(client)
            return
    raise Failure("the QR code was not scanned in time; run login again", 4)


def drain_console_input():
    """Drop keys pressed earlier: an Enter hit while the QR code was on screen
    would otherwise answer the password prompt with an empty string."""
    if os.name != "nt":
        return
    import msvcrt

    while msvcrt.kbhit():
        msvcrt.getwch()


async def password_sign_in(client):
    attempts = empty = 0
    while attempts < PASSWORD_ATTEMPTS and empty < EMPTY_PASSWORD_LIMIT:
        drain_console_input()
        password = getpass.getpass("Two-step verification password (typing is not shown): ")
        if not password:
            empty += 1  # sign_in("") raises ValueError in Telethon
            print("The password is empty: type it and press Enter.")
            continue
        attempts += 1
        try:
            await client.sign_in(password=password)
            return
        except errors.PasswordHashInvalidError:
            print("Wrong password.")
        except ValueError:
            # Raised by the SRP parameter checks, and also by Telethon when
            # it runs out of retries on a server error.
            raise Failure("Telethon could not use the password parameters from Telegram, "
                          "or Telegram kept failing; run login again later", 5) from None
    raise Failure("two-step verification failed", 4)


def cmd_login(args):
    if not (is_console(sys.stdin) and is_console(sys.stdout)):
        raise Failure("login needs an interactive terminal. Open your own terminal in the "
                      f"repository root and run: {RUN_HINT} login", 3)
    if load_creds():
        raise Failure("a session is already stored; run status, or logout before a new login", 2)
    print("Get api_id and api_hash at https://my.telegram.org (API development tools).")
    api_id = input("api_id: ").strip()
    api_hash = getpass.getpass("api_hash (hidden): ").strip()
    if not re.fullmatch(r"\d+", api_id) or not api_hash:
        raise Failure("api_id must be a number and api_hash must not be empty", 2)
    creds = {"api_id": int(api_id), "api_hash": api_hash}

    async def action(client):
        await qr_sign_in(client)
        try:
            save_creds({**creds, "session": client.session.save()})
        except Exception as e:
            raise Failure(f"logged in, but the session could not be stored ({type(e).__name__}). "
                          f"End the '{SERVICE}' session in Telegram: Settings > Devices", 4) from None
        print("Logged in. The session is stored in Windows Credential Manager.")

    asyncio.run(with_client(creds, "login", action))


def cmd_status(args):
    async def action(client):
        me = await require_me(client)
        print(f"logged in: yes ({clean(utils.get_display_name(me))})")

    creds = load_creds()
    if not creds:
        print("logged in: no")
        require_creds()
    asyncio.run(with_client(creds, "read", action))


def cmd_messages(args):
    queries = getattr(args, "query", None)
    if queries is not None and not all(q.strip() for q in queries):
        raise Failure("a search query must not be empty", 2)
    creds = require_creds()

    async def action(client):
        await require_me(client)
        peer = await resolve_chat(client, args.chat)
        return await collect(client, peer, args.limit, args.since, queries)

    rows, truncated = asyncio.run(with_client(creds, "read", action))
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        print("\n\n".join(map(format_message, rows)) if rows else "no messages")
    if truncated:
        named = ", ".join(f"'{clean(q)}'" for q in truncated if q is not None)
        print(f"note: --limit {args.limit} reached, older messages are not shown"
              + (f" (queries: {named})" if named else ""), file=sys.stderr)


def cmd_dialogs(args):
    creds = require_creds()

    async def action(client):
        await require_me(client)
        return [dialog_row(d) async for d in client.iter_dialogs(limit=args.limit)]

    rows = asyncio.run(with_client(creds, "read", action))
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return
    for r in rows:
        print(f"{r['id']}  {r['type']:7}  {r['title']}" + (f"  @{r['username']}" if r["username"] else ""))


def cmd_logout(args):
    async def action(client):
        # Not client.log_out(): it returns False for a flood wait as well as for
        # a dead session, and only the second one may drop the stored key.
        await asyncio.wait_for(client(functions.auth.LogOutRequest()), LOGOUT_TIMEOUT)

    check = f"Telegram: Settings > Devices, end '{SERVICE}' if it is listed"
    try:
        creds = load_creds()
        if not creds:
            print("no stored session")
            return
        asyncio.run(with_client(creds, "logout", action))
        result = "logged out: the session is revoked and removed"
    except DamagedEntry:
        result = ("the stored entry was damaged and is removed; the session is not revoked "
                  f"on the server. Check {check}")
    except REVOKED_ERRORS:
        result = "the server no longer accepts this session; the stored entry is removed"
    except errors.AuthKeyNotFound:
        result = ("the server does not recognise this session, so it could not confirm a logout; "
                  f"the stored entry is removed. Check {check}")
    except Failure:
        raise
    except Exception as e:
        failure = describe_error(e)
        raise Failure(f"{failure}. The stored entry is kept: run logout again later, or end the "
                      f"'{SERVICE}' session in Telegram: Settings > Devices", 5) from None
    delete_creds()
    print(result)


# ---------- entry point ----------

def positive_int(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


def local_date(value):
    try:
        return dt.datetime.strptime(value, "%Y-%m-%d").astimezone()
    except (ValueError, OverflowError, OSError):
        raise argparse.ArgumentTypeError("expected YYYY-MM-DD") from None


def build_parser():
    ap = argparse.ArgumentParser(prog="tg.py", description="Read-only Telegram access.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("login", help="QR login, in your own terminal").set_defaults(fn=cmd_login)
    sub.add_parser("status", help="logged in or not").set_defaults(fn=cmd_status)
    for name, text in (("read", "latest messages"), ("search", "search inside one chat")):
        p = sub.add_parser(name, help=text)
        p.add_argument("--chat", default="me", help="me, @username, numeric id or exact title")
        p.add_argument("--limit", type=positive_int, default=50,
                       help="messages" + (" per query" if name == "search" else ""))
        p.add_argument("--since", type=local_date, help="YYYY-MM-DD, local time")
        p.add_argument("--json", action="store_true")
        if name == "search":
            p.add_argument("query", nargs="+", help="one or more queries, after --")
        p.set_defaults(fn=cmd_messages)
    d = sub.add_parser("dialogs", help="list chats")
    d.add_argument("--limit", type=positive_int, default=100)
    d.add_argument("--json", action="store_true")
    d.set_defaults(fn=cmd_dialogs)
    sub.add_parser("logout", help="revoke the session").set_defaults(fn=cmd_logout)
    return ap


def describe_error(e):
    """Never the exception text: it may carry a token or a request body."""
    if isinstance(e, (errors.FloodWaitError, errors.FloodPremiumWaitError)):
        return f"Telegram flood wait: retry in {e.seconds} seconds, not sooner"
    if isinstance(e, (ConnectionError, OSError, asyncio.TimeoutError)):
        return f"network error ({type(e).__name__})"
    return f"Telegram or internal error ({type(e).__name__})"


def main(argv=None):
    # Windows consoles default to a legacy code page; messages are often Cyrillic.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    # Telethon logs server data and tracebacks, and asyncio prints a traceback for
    # the sender's unread "disconnected" future; none of it belongs in the output.
    for name in ("telethon", "asyncio"):
        log = logging.getLogger(name)
        log.addHandler(logging.NullHandler())
        log.propagate = False

    args = build_parser().parse_args(argv)
    try:
        args.fn(args)
        return 0
    except Failure as e:
        message, code = str(e), e.code
    except ReadOnlyViolation as e:
        message, code = f"blocked by the read-only guard: {e}", 5
    except REVOKED_ERRORS:
        message, code = "the session is revoked or expired; run logout, then login", 4
    except errors.AuthKeyNotFound:
        message, code = ("the server does not recognise the session right now: retry later; "
                         "if it keeps happening, run logout, then login"), 5
    except (KeyboardInterrupt, EOFError):
        message, code = "cancelled", 130
    except Exception as e:
        message, code = describe_error(e), 5
    print(f"telegram-read: {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
