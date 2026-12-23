"""Unit tests for tg.py (no network, no real Credential Manager).

Run:
  uv run --no-project --with telethon==1.46.0 --with keyring==25.7.0 --with qrcode==8.3.1 \
      python -m unittest discover -s skills/telegram-read/tests
"""
import asyncio
import contextlib
import datetime as dt
import io
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import tg  # noqa: E402
from telethon import errors  # noqa: E402
from telethon.crypto import AuthKey  # noqa: E402
from telethon.sessions import StringSession  # noqa: E402
from telethon.tl import functions, types  # noqa: E402

SECRETS = {"api_id": 9182736, "api_hash": "HASHSECRET0123456789", "session": "SESSIONSECRET"}
NOW = dt.datetime(2026, 5, 10, 12, 0, tzinfo=dt.timezone.utc)


class FakeVault:
    def __init__(self, creds=None):
        self.data = {}
        if creds:
            self.data[(tg.SERVICE, tg.ENTRY)] = json.dumps(creds)

    def get_password(self, service, user):
        return self.data.get((service, user))

    def set_password(self, service, user, value):
        self.data[(service, user)] = value

    def delete_password(self, service, user):
        if self.data.pop((service, user), None) is None:
            raise tg.PasswordDeleteError()


class FakeClient:
    def __init__(self, me="default", messages=(), dialogs=(), call_error=None, connect_error=None):
        self.me = types.User(id=1, first_name="Tester", phone="15550001111") if me == "default" else me
        self.messages, self.dialogs = list(messages), list(dialogs)
        self.call_error, self.connect_error = call_error, connect_error
        self.sent, self.disconnected = [], False

    async def connect(self):
        if self.connect_error:
            raise self.connect_error

    async def disconnect(self):
        self.disconnected = True

    async def get_me(self):
        return self.me

    async def __call__(self, request):
        self.sent.append(request)
        if self.call_error:
            raise self.call_error

    async def iter_dialogs(self, limit=None):
        for d in self.dialogs[:limit]:
            yield d

    async def iter_messages(self, peer, limit=None, search=None):
        hits = [m for m in self.messages if search is None or search in m.message]
        for m in sorted(hits, key=lambda m: -m.id)[:limit]:
            yield m


def msg(mid, text="", date=NOW, **kw):
    fields = dict(id=mid, message=text, date=date, entities=None, media=None,
                  fwd_from=None, forward=None, from_id=None, saved_peer_id=None, reply_markup=None)
    return NS(**{**fields, **kw})


def run_main(argv, vault=None, client=None):
    out, err = io.StringIO(), io.StringIO()
    vault = vault if vault is not None else FakeVault(SECRETS)
    with mock.patch.object(tg, "vault", lambda: vault), \
            mock.patch.object(tg, "make_client", lambda creds, mode: client), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = tg.main(argv)
    return code, out.getvalue(), err.getvalue()


class GuardTest(unittest.TestCase):
    """The real client class, with only the network sender replaced."""

    def attempt(self, mode, request):
        sent = []

        async def go():
            client = tg.ReadOnlyClient(StringSession(), 1, "x", mode=mode, receive_updates=False)

            def send(req, ordered=False):
                sent.append(req)
                future = asyncio.get_running_loop().create_future()
                future.set_result(None)
                return future

            client._sender.send = send
            await client(request)

        try:
            asyncio.run(go())
        except tg.ReadOnlyViolation:
            return False, sent
        return True, sent

    def assert_blocked(self, mode, request):
        self.assertEqual(self.attempt(mode, request), (False, []), type(request).__name__)

    def history(self):
        return functions.messages.GetHistoryRequest(types.InputPeerSelf(), 0, None, 0, 1, 0, 0, 0)

    def test_writes_never_reach_the_sender(self):
        peer = types.InputPeerSelf()
        for request in (functions.messages.SendMessageRequest(peer, "hi"),
                        functions.messages.DeleteMessagesRequest([1]),
                        functions.messages.ReadHistoryRequest(peer, 0),
                        functions.channels.ReadHistoryRequest(types.InputChannelEmpty(), 0),
                        functions.auth.ExportAuthorizationRequest(2)):
            for mode in tg.MODE_REQUESTS:
                self.assert_blocked(mode, request)

    def test_batch_with_one_forbidden_item(self):
        self.assert_blocked("read", [self.history(), functions.messages.DeleteMessagesRequest([1])])
        self.assert_blocked("read", (r for r in [functions.messages.DeleteMessagesRequest([1])]))

    def test_wrapper_is_not_accepted(self):
        inner = functions.messages.DeleteMessagesRequest([1])
        self.assert_blocked("read", functions.InvokeWithoutUpdatesRequest(inner))

    def test_read_request_is_sent(self):
        allowed, sent = self.attempt("read", self.history())
        self.assertTrue(allowed)
        self.assertEqual(len(sent), 1)

    def test_high_level_calls_stay_inside_the_read_list(self):
        sent = []

        async def go():
            client = tg.ReadOnlyClient(StringSession(), 1, "x", receive_updates=False)

            def send(req, ordered=False):
                sent.append(req.query)  # Telethon's InvokeWithoutUpdates wrapper
                future = asyncio.get_running_loop().create_future()
                me = types.User(id=1, is_self=True, access_hash=1)
                future.set_result([me] if isinstance(req.query, functions.users.GetUsersRequest)
                                  else NS(messages=[], dialogs=[], users=[], chats=[]))
                return future

            client._sender.send = send
            await client.get_me()
            async for _ in client.iter_dialogs(limit=5):
                pass
            for extra in ({}, {"search": "q"}):
                async for _ in client.iter_messages(types.InputPeerSelf(), limit=5, **extra):
                    pass

        asyncio.run(go())
        self.assertEqual([type(r).__name__ for r in sent],
                         ["GetUsersRequest", "GetDialogsRequest", "GetHistoryRequest", "SearchRequest"])

    def test_auth_requests_only_in_their_mode(self):
        export = functions.auth.ExportLoginTokenRequest(1, "x", [])
        logout = functions.auth.LogOutRequest()
        self.assert_blocked("read", export)
        self.assert_blocked("read", logout)
        self.assert_blocked("read", functions.account.GetPasswordRequest())
        self.assert_blocked("logout", export)
        self.assert_blocked("login", logout)
        self.assertTrue(self.attempt("login", export)[0])
        self.assertTrue(self.attempt("logout", logout)[0])


class ServiceChatTest(unittest.TestCase):
    def dialogs(self):
        user = types.User(id=tg.SERVICE_CHAT_ID, first_name="Telegram", username="tgservice")
        return [NS(id=user.id, name="Telegram", entity=user,
                   input_entity=types.InputPeerUser(user.id, 1))]

    def test_refused_by_id_and_title(self):
        for chat in ("777000", "Telegram"):
            client = FakeClient(dialogs=self.dialogs(), messages=[msg(1, "code 12345")])
            code, out, err = run_main(["read", "--chat", chat], client=client)
            self.assertEqual((code, out), (2, ""), chat)
            self.assertIn("login codes", err)

    def test_refused_by_username(self):
        class Resolving(FakeClient):
            async def __call__(self, request):
                return NS(peer=types.PeerUser(tg.SERVICE_CHAT_ID), chats=[],
                          users=[types.User(id=tg.SERVICE_CHAT_ID, access_hash=1)])

        code, out, _ = run_main(["search", "--chat", "@tgservice", "--", "code"],
                                client=Resolving(messages=[msg(1, "code 12345")]))
        self.assertEqual((code, out), (2, ""))

    def test_forwards_from_it_are_hidden(self):
        fwd = types.MessageFwdHeader(date=NOW, from_id=types.PeerUser(tg.SERVICE_CHAT_ID))
        saved = types.MessageFwdHeader(date=NOW, saved_from_peer=types.PeerUser(tg.SERVICE_CHAT_ID))
        client = FakeClient(messages=[msg(1, "code 11111", fwd_from=fwd),
                                      msg(2, "code 22222", fwd_from=saved), msg(3, "code of conduct")])
        code, out, _ = run_main(["read"], client=client)
        self.assertEqual(code, 0)
        self.assertIn("code of conduct", out)
        self.assertNotIn("11111", out)
        self.assertNotIn("22222", out)


class ChatResolutionTest(unittest.TestCase):
    def test_ambiguous_title_lists_candidates(self):
        dialogs = [NS(id=i, name="Dup", entity=types.User(id=i), input_entity=None) for i in (5, 6)]
        code, _, err = run_main(["read", "--chat", "Dup"], client=FakeClient(dialogs=dialogs))
        self.assertEqual(code, 2)
        self.assertIn("5  user", err)
        self.assertIn("6  user", err)

    def test_unknown_chat(self):
        client = FakeClient()
        self.assertEqual(run_main(["read", "--chat", "nothing"], client=client)[0], 2)
        self.assertTrue(client.disconnected)


class OutputTest(unittest.TestCase):
    def test_urls_include_hidden_preview_and_buttons(self):
        text = "\U0001F600 see https://a.example here"  # the emoji is two UTF-16 units
        message = msg(1, text, entities=[
            types.MessageEntityUrl(offset=7, length=17),
            types.MessageEntityTextUrl(offset=25, length=4, url="https://hidden.example")],
            media=NS(webpage=NS(url="https://preview.example")),
            reply_markup=NS(rows=[NS(buttons=[NS(url="https://button.example")])]))
        self.assertEqual(tg.message_urls(message), [
            "https://a.example", "https://hidden.example",
            "https://preview.example", "https://button.example"])

    def test_forward_source_and_link(self):
        channel = types.Channel(id=10, title="Droid News", photo=types.ChatPhotoEmpty(),
                                date=NOW, username="droidnews")
        message = msg(1, "post", fwd_from=types.MessageFwdHeader(date=NOW, channel_post=42),
                      forward=NS(chat=channel, sender=None))
        self.assertEqual(tg.forward_info(message),
                         {"name": "Droid News", "url": "https://t.me/droidnews/42"})
        self.assertIn("forwarded from: Droid News (https://t.me/droidnews/42)",
                      tg.format_message(tg.message_row(message)))

    def test_hidden_forward_source(self):
        message = msg(1, fwd_from=types.MessageFwdHeader(date=NOW, from_name="Somebody"))
        self.assertEqual(tg.forward_info(message), {"name": "Somebody", "url": None})

    def test_text_cannot_forge_a_header_or_send_escapes(self):
        out = tg.format_message(tg.message_row(msg(1, "a\n#999  fake\x1b[2J")))
        self.assertIn("\n    #999  fake[2J", out)
        self.assertNotIn("\x1b", out)

    def test_search_merges_without_duplicates(self):
        client = FakeClient(messages=[msg(1, "emulator"), msg(2, "emulator android"), msg(3, "android")])
        code, out, _ = run_main(["search", "--json", "--", "emulator", "android"], client=client)
        self.assertEqual(code, 0)
        self.assertEqual([r["id"] for r in json.loads(out)], [3, 2, 1])

    def test_since(self):
        old = msg(1, "old", date=NOW - dt.timedelta(days=40))
        code, out, _ = run_main(["read", "--since", "2026-05-01", "--json"],
                                client=FakeClient(messages=[old, msg(2, "new")]))
        self.assertEqual((code, [r["id"] for r in json.loads(out)]), (0, [2]))

    def test_bad_arguments(self):
        for argv in (["read", "--limit", "0"], ["read", "--since", "yesterday"], ["search"]):
            with self.assertRaises(SystemExit) as raised, contextlib.redirect_stderr(io.StringIO()):
                tg.main(argv)
            self.assertEqual(raised.exception.code, 2, argv)
        self.assertEqual(run_main(["search", "--", " "])[0], 2)


class SecretsTest(unittest.TestCase):
    def assert_clean(self, *texts):
        for text in texts:
            for secret in (SECRETS["api_hash"], SECRETS["session"], str(SECRETS["api_id"]),
                           "15550001111"):
                self.assertNotIn(secret, text)

    def test_status_shows_name_only(self):
        code, out, err = run_main(["status"], client=FakeClient())
        self.assertEqual((code, out), (0, "logged in: yes (Tester)\n"))
        self.assert_clean(out, err)

    def test_exception_text_is_not_echoed(self):
        leak = ValueError(" ".join(str(v) for v in SECRETS.values()))
        code, out, err = run_main(["status"], client=FakeClient(connect_error=leak))
        self.assertEqual(code, 5)
        self.assertNotIn("Traceback", err)
        self.assert_clean(out, err)

    def test_damaged_entry_is_not_echoed(self):
        vault = FakeVault()
        vault.set_password(tg.SERVICE, tg.ENTRY, "SESSIONSECRET not json")
        code, out, err = run_main(["read"], vault=vault)
        self.assertEqual(code, 4)
        self.assert_clean(out, err)

    def test_flood_wait_reports_seconds(self):
        client = FakeClient(connect_error=errors.FloodWaitError(request=None, capture=321))
        code, _, err = run_main(["status"], client=client)
        self.assertEqual(code, 5)
        self.assertIn("321 seconds", err)

    def test_no_login(self):
        for argv in (["status"], ["read"], ["search", "--", "x"], ["dialogs"]):
            code, _, err = run_main(argv, vault=FakeVault())
            self.assertEqual(code, 4, argv)
            self.assertNotIn("Traceback", err)

    def test_revoked_session(self):
        self.assertEqual(run_main(["read"], client=FakeClient(me=None))[0], 4)
        client = FakeClient(connect_error=errors.AuthKeyDuplicatedError(request=None))
        self.assertEqual(run_main(["read"], client=client)[0], 4)


class LogoutTest(unittest.TestCase):
    def logout(self, **client_args):
        vault = FakeVault(SECRETS)
        code, _, err = run_main(["logout"], vault=vault, client=FakeClient(**client_args))
        return code, bool(vault.data), err

    def test_success_removes_entry(self):
        self.assertEqual(self.logout()[:2], (0, False))

    def test_revoked_on_server_removes_entry(self):
        error = errors.AuthKeyUnregisteredError(request=None)
        self.assertEqual(self.logout(call_error=error)[:2], (0, False))

    def test_network_error_keeps_entry(self):
        code, kept, err = self.logout(connect_error=ConnectionError("down"))
        self.assertEqual((code, kept), (5, True))
        self.assertIn("kept", err)

    def test_flood_wait_keeps_entry(self):
        error = errors.FloodWaitError(request=None, capture=60)
        self.assertEqual(self.logout(call_error=error)[:2], (5, True))


class PasswordTest(unittest.TestCase):
    class Client:
        """sign_in as in Telethon 1.46.0: an empty password falls through to ValueError."""

        def __init__(self, error=None):
            self.error, self.passwords = error, []

        async def sign_in(self, password):
            self.passwords.append(password)
            if not password:
                raise ValueError("You must provide a phone and a code the first time")
            if self.error:
                raise self.error

    def sign_in(self, typed, client):
        events, out = [], io.StringIO()
        answers = iter(typed)

        def prompt(text):
            events.append("prompt")
            answer = next(answers)
            if isinstance(answer, BaseException):
                raise answer
            return answer

        with mock.patch.object(tg.getpass, "getpass", prompt), \
                mock.patch.object(tg, "drain_console_input", lambda: events.append("drain"),
                                  create=True), \
                contextlib.redirect_stdout(out):
            asyncio.run(tg.password_sign_in(client))
        return events, out.getvalue()

    def test_empty_password_is_asked_again(self):
        client = self.Client()
        events, out = self.sign_in(["", "right"], client)
        self.assertEqual(client.passwords, ["right"])
        self.assertEqual(events, ["drain", "prompt", "drain", "prompt"])
        self.assertIn("empty", out)

    def test_empty_input_does_not_use_up_attempts(self):
        client = self.Client(error=errors.PasswordHashInvalidError(request=None))
        with self.assertRaises(tg.Failure) as raised:
            self.sign_in(["", "a", "", "b", "c"], client)
        self.assertEqual((raised.exception.code, client.passwords), (4, ["a", "b", "c"]))

    def test_only_empty_input_ends(self):
        client = self.Client()
        with self.assertRaises(tg.Failure) as raised:
            self.sign_in([""] * 100, client)
        self.assertEqual((raised.exception.code, client.passwords), (4, []))

    def test_rejected_parameters_are_reported_without_secrets(self):
        client = self.Client(error=ValueError("bad g_b PASSWORDSECRET"))
        with self.assertRaises(tg.Failure) as raised:
            self.sign_in(["PASSWORDSECRET"], client)
        self.assertEqual(raised.exception.code, 5)
        self.assertIn("password parameters", str(raised.exception))
        self.assertNotIn("PASSWORDSECRET", str(raised.exception))
        self.assertNotIn("bad g_b", str(raised.exception))

    def test_interrupt_is_not_swallowed(self):
        for error in (KeyboardInterrupt(), EOFError()):
            with self.assertRaises(type(error)):
                self.sign_in([error], self.Client())


class LoginAndStoreTest(unittest.TestCase):
    def test_login_without_console(self):
        vault = mock.Mock()
        with mock.patch.object(tg, "is_console", lambda stream: False), \
                mock.patch("builtins.input") as prompt:
            code, _, err = run_main(["login"], vault=vault)
        self.assertEqual(code, 3)
        self.assertIn("login", err)
        prompt.assert_not_called()
        self.assertEqual(vault.method_calls, [])

    def test_string_stream_is_not_a_console(self):
        self.assertFalse(tg.is_console(io.StringIO()))

    def test_foreign_backend_is_refused(self):
        backend = mock.Mock()
        with mock.patch.object(tg.keyring, "get_keyring", lambda: backend), \
                self.assertRaises(tg.Failure) as raised:
            tg.save_creds(SECRETS)
        self.assertEqual(raised.exception.code, 4)
        self.assertEqual(backend.method_calls, [])

    def test_session_fits_one_credential(self):
        session = StringSession()
        session.set_dc(2, "2001:db8::1", 443)  # IPv6 gives the longest string
        session.auth_key = AuthKey(bytes(range(256)))
        blob = json.dumps({"api_id": 99999999, "api_hash": "f" * 32, "session": session.save()})
        self.assertGreater(len(session.save()), 300)
        self.assertLessEqual(len(blob.encode("utf-16-le")), 2560)


if __name__ == "__main__":
    unittest.main()
