import asyncio
import base64
import gzip
import os
import subprocess
import sys
import traceback
from datetime import date

import pytest
from pdfs import pdf
from test_net import Site, answer, certified, here, names, unsized

from web_tool_service import keys as module
from web_tool_service.errors import ToolError
from web_tool_service.keys import HIDDEN, BadKeys, Hider, Keys, read_keys
from web_tool_service.net import ARCHIVE, Fetcher
from web_tool_service.search import Searcher
from web_tool_service.sites import NO_KEY, Entry
from web_tool_service.tools import INFO, Tools

# Invented, with characters that are written in another way in addresses, HTML and JSON.
KEY = 'invented/key&"1234'
SITE = f"""
[[sites]]
host = "api.test"
header = "Authorization"
prefix = "Bearer"
key = '{KEY}'
"""


def write(folder, text=SITE, mode=0o600):
    path = folder / "keys.toml"
    path.write_text(text)
    path.chmod(mode)
    return path


def wrong(path, **more) -> str:
    with pytest.raises(BadKeys) as error:
        read_keys(path, **more)
    # Neither what is said nor where it comes from has the key.
    assert KEY not in "".join(traceback.format_exception(error.value))
    return str(error.value).replace(str(path), "FILE")


@pytest.fixture(scope="module")
def certificates(tmp_path_factory):
    return certified(tmp_path_factory.mktemp("tls"), "api.test", "www.api.test", "b.test")


class Trial:
    """A site by https with several names, of which only api.test has a key."""

    def __init__(self, folder, certificates, monkeypatch):
        self.keys = read_keys(write(folder))
        self.tls, self.trusting = certificates
        self.monkeypatch = monkeypatch
        self.sites = ()

    def fetch(self, answers, path="/", host="api.test", scheme="https", usual=True, **arguments):
        """What the tool gives, or its error, and the key in each request."""

        async def run():
            async with Site(answers, self.tls if scheme == "https" else None) as site:
                for key, page in list(answers.items()):
                    if isinstance(page, bytes):
                        answers[key] = page.replace(b"PORT", str(site.port).encode())
                # The tests cannot have the usual port.
                if usual:
                    self.monkeypatch.setattr(module, "PORTS", (None, 443, site.port))
                known = dict.fromkeys(["api_test", "www_api_test", "b_test"], "127.0.0.1")
                fetcher = Fetcher(
                    names(**known), here, self.trusting, keys=self.keys, sites=self.sites
                )
                url = f"{scheme}://{host}:{site.port}{path}"
                try:
                    result = await Tools(fetcher).call("fetch_url", {"url": url, **arguments})
                except ToolError as error:
                    result = error
                sent = [f"\r\nAuthorization: Bearer {KEY}\r\n".encode() in r for r in site.requests]
                assert [KEY.encode() in request for request in site.requests] == sent
                return result, sent

        return asyncio.run(run())


@pytest.fixture
def trial(tmp_path, certificates, monkeypatch):
    return Trial(tmp_path, certificates, monkeypatch)


def test_a_key_goes_only_to_its_own_host(trial):
    page = {"/": answer(b"hello", Content_Type="text/plain")}
    result, sent = trial.fetch(page)
    assert sent == [True]
    assert result["text"] == "hello" and result["notes"] == ["the key for this site was sent"]
    assert trial.fetch(page, host="API.test")[1] == [True]
    for host in ("www.api.test", "b.test"):
        result, sent = trial.fetch(page, host=host)
        assert (sent, result["notes"]) == ([False], [])
    needs = ["no key was sent, as that needs https and the usual port"]
    for more in ({"scheme": "http"}, {"usual": False}):
        result, sent = trial.fetch(page, **more)
        assert (sent, result["notes"]) == ([False], needs)


def test_a_key_does_not_follow_to_another_host(trial):
    def moved(to):
        return answer(b"", "302 Found", Location=to)

    pages = {
        "/same": moved("/end"),
        "/away": moved("https://b.test:PORT/end"),
        "/back": moved("https://b.test:PORT/same"),
        "/there": moved("https://api.test:PORT/end"),
        "/end": answer(b"hello", Content_Type="text/plain"),
    }
    assert trial.fetch(dict(pages), "/same")[1] == [True, True]
    assert trial.fetch(dict(pages), "/away")[1] == [True, False]
    # A site cannot send the user's key along with an address that the user has not seen.
    result, sent = trial.fetch(dict(pages), "/there", host="b.test")
    assert sent == [False, False]
    assert result["notes"] == ["no key was sent, as another address led there"]
    round_trip = {**pages, "/same": moved("https://api.test:PORT/end")}
    assert trial.fetch(round_trip, "/back")[1] == [True, False, False]
    # Neither may the site put it into an address.
    for form in (KEY.replace('"', "%22"), "invented%2fkey%26%221234", "%69nvented/key%2526%221234"):
        to = moved(f"https://b.test:PORT/end?key={form}")
        error, sent = trial.fetch({**pages, "/leaks": to}, "/leaks")
        assert (error.detail, sent) == ("it has the key in it", [True])


def test_a_refusal_says_whether_the_key_was_sent(trial):
    pages = {"/": answer(KEY.encode(), "403 Forbidden")}
    error, _ = trial.fetch(pages)
    assert error.message.endswith("Others of the site may work. The key for this site was sent")
    assert KEY not in str(error.as_json())
    error, _ = trial.fetch(pages, usual=False)
    assert error.message.endswith("No key was sent, as that needs https and the usual port")


def test_a_refusal_says_whether_the_official_way_has_a_key(trial):
    hosts, way = ("api.test", "b.test"), "https://api.test/way/"
    trial.sites = (Entry(hosts, "Fetch the way", date(2027, 1, 1), way=way, needs_key=True),)
    keys = trial.keys

    def message(path="/", status="403 Forbidden", **more):
        error, _ = trial.fetch({path: answer(b"", status)}, path, **more)
        return error.message.partition("Do not try this address again. ")[2]

    sent = "The key for this site was sent"
    assert message() == f"{sent}. Fetch the way. The user's key for it is sent by itself"
    # Whoever is on the way already is not sent there again.
    assert message("/way/x", "401 No") == f"Others of the site may work. {sent}"
    trial.keys = Keys()
    assert message(host="b.test") == f"Fetch the way. {NO_KEY}"
    for status in ("401 No", "403 No"):
        # What needs a key is in no archive.
        assert message("/way/x", status) == f"Others of the site may work. {NO_KEY}"
    # Also as a note, where what is said about the key of the site itself stays last.
    page = {"/": answer(b"<p>x", Content_Type="text/html")}
    assert trial.fetch(page)[0]["notes"] == [f"Fetch the way. {NO_KEY}"]
    trial.keys = keys
    notes = ["Fetch the way. The user's key for it is sent by itself", sent.lower()]
    assert [note.lower() for note in trial.fetch(page)[0]["notes"]] == [n.lower() for n in notes]


def test_a_key_opens_a_closed_site(trial):
    trial.sites = (Entry(("api.test",), "It is closed", date(2027, 1, 1), closed=True),)
    result, sent = trial.fetch({"/": answer(b"hello", Content_Type="text/plain")})
    assert (result["text"], sent) == ("hello", [True])
    error, sent = trial.fetch({"/": answer(b"", "403 Forbidden")})
    assert error.message.endswith("Others of the site may work. The key for this site was sent")
    assert sent == [True]
    # Only if it would be sent.
    error, sent = trial.fetch({}, usual=False)
    assert error.message.endswith(" was not fetched. It is closed") and sent == []
    leads = {"/": answer(b"", "302 Found", Location="https://api.test:PORT/")}
    error, sent = trial.fetch(leads, host="b.test")
    assert error.message.endswith(" leads on to api.test, and that was not fetched. It is closed")
    assert sent == [False] and ARCHIVE not in error.message


def test_a_key_that_comes_back_is_removed(trial):
    shown = f'{KEY} INVENTED/key&"1234 invented%2Fkey%26%221234 invented\\/key&\\"1234'
    shown += r' \u0069nvented/key&"1234 end'
    html = shown.replace("&", "&amp;").replace('"', "&quot;")
    text = "x" * 2_100 + "\n" + shown + "\ninvented&#47;key&#x26;&quot;1234" + "y" * 9_000 + shown
    for kind, body in [
        ("text/plain", text.encode()),
        ("text/plain; charset=utf-16", text.encode("utf-16")),
        ("text/html", f"<p>{html}</p><a href='/{html}'>link</a><p>x".encode()),
    ]:
        for page in (answer(body, Content_Type=kind), unsized(gzip.compress(body), kind)):
            for more in (
                {},
                {"raw": True},
                {"find": ["end", "1234"]},
                {"find": ["x"], "raw": True},
            ):
                result, _ = trial.fetch({"/": page}, **more)
                found = str(result).lower()
                assert "invented" not in found and "1234 end" not in found, (kind, more)
                assert HIDDEN in str(result) or more
    page = {"/": answer(pdf(f"A long line with {KEY}".encode()))}
    for more in ({}, {"find": ["long"]}):
        assert "with " + HIDDEN in trial.fetch(page, **more)[0]["text"]


def test_a_file_that_is_kept_needs_no_key(trial):
    body = pdf(b"The first page of it", f"A long line with {KEY}".encode())

    async def run():
        async with Site({"/": answer(body)}, trial.tls) as site:
            trial.monkeypatch.setattr(module, "PORTS", (None, 443, site.port))
            tools = Tools(
                Fetcher(names(api_test="127.0.0.1"), here, trial.trusting, keys=trial.keys)
            )
            call = {"url": f"https://api.test:{site.port}/"}
            first = await tools.call("fetch_url", call)
            return first, await tools.call("fetch_url", call | {"first_page": 2}), site.requests

    first, second, requests = asyncio.run(run())
    assert first["notes"] == ["the key for this site was sent"]
    assert len(requests) == 1 and "key" not in str(second["notes"])
    assert "with " + HIDDEN in second["text"] and KEY not in str(second)


def test_a_key_that_is_split_is_removed(tmp_path):
    key = read_keys(write(tmp_path)).key_for("https://api.test/")
    text = f"a {KEY} b {KEY}{KEY} c"
    for size in range(1, len(text)):
        hide = Hider(key)
        parts = [hide(text[at : at + size], last=False) for at in range(0, len(text), size)]
        assert "".join(parts) + hide("") == f"a {HIDDEN} b {HIDDEN}{HIDDEN} c"


def test_a_name_and_a_password_are_known_unpacked(tmp_path):
    def keys(both):
        packed = base64.b64encode(both.encode()).decode()
        text = SITE.replace("Bearer", "Basic").replace(KEY, packed)
        return packed, Hider(read_keys(write(tmp_path, text)).key_for("https://api.test/"))

    packed, hide = keys("username:password-1")
    assert hide(f"{packed} username password-1 username:password-1") == (
        f"{HIDDEN} username {HIDDEN} {HIDDEN}"
    )
    # Some sites take the key as the name.
    _, hide = keys("invented-key:")
    assert hide("of invented-key") == "of " + HIDDEN
    assert "base64" in wrong(write(tmp_path, SITE.replace("Bearer", "Basic")))


def test_clients_learn_which_sites_have_a_key(trial):
    async def info(**more):
        return await Tools(Fetcher(**more), Searcher("http://127.0.0.1:1")).info()

    with_keys = asyncio.run(info(keys=trial.keys))
    tool = with_keys["tools"][1]
    assert tool["parameters"]["properties"]["url"]["description"].endswith("https: api.test")
    assert tool["uses"]["sends_to"] == "any site, with your key if it has one"
    # More than this, yoke does not take.
    assert len(tool["uses"]["sends_to"]) <= 40
    longest = len(INFO["tools"][1]["parameters"]["properties"]["url"]["description"]) + 150
    assert longest + module.MOST_NAMES <= 1000
    assert KEY not in str(with_keys)
    assert asyncio.run(info())["tools"] == INFO["tools"]
    assert "your key" not in str(INFO)


def test_a_key_is_not_in_what_programs_show(trial):
    key = trial.keys.key_for("https://api.test/")
    assert KEY in key.value
    for shown in (repr(key), str(key), repr(trial.keys), repr(Fetcher(keys=trial.keys))):
        assert KEY not in shown


def test_who_may_read_the_file(tmp_path, monkeypatch):
    for mode in (0o640, 0o604, 0o620, 0o644):
        assert wrong(write(tmp_path, mode=mode)) == "others can use FILE: chmod 600 it"
    path = write(tmp_path)
    assert read_keys(path).hosts == ["api.test"]
    monkeypatch.setattr(os, "getuid", lambda: 1)
    assert wrong(path) == "FILE is not a file of yours"
    monkeypatch.undo()
    missing = tmp_path / "missing"
    assert read_keys(missing).hosts == []
    assert wrong(missing, needed=True) == "FILE is not there"
    os.mkfifo(tmp_path / "pipe", 0o600)
    assert wrong(tmp_path / "pipe") == "FILE is not a file of yours"
    assert "cannot be read" in wrong(tmp_path)


@pytest.mark.parametrize(
    ("before", "after", "message"),
    [
        (f"'{KEY}'", f"'{KEY}", "FILE is not TOML"),
        (f"'{KEY}'", KEY, "FILE is not TOML in line 6"),
        ("[[sites]]", "", "must have only entries that begin with [[sites]]"),
        ("[[sites]]", "[sites]", "must have only entries that begin with [[sites]]"),
        ("[[sites]]", f"x = '{KEY}'\n[[sites]]", "must have only entries that begin"),
        ("prefix", f'"{KEY[:12]}"', "site 1: it must have host, header and key"),
        ("header", "head", "site 1: it must have host, header and key"),
        (f"'{KEY}'", "12345678", "site 1: each value must be text in quotes"),
        (f"'{KEY}'", "'short'", "site 1: key must have 8 to 4000 characters"),
        (f"'{KEY}'", r'"12345678\r\nX: y"', "site 1: key must have"),
        (f"'{KEY}'", "'12345678 9'", "site 1: key must have"),
        ("Bearer", "Bearer x", "site 1: prefix must be one word"),
        ("Bearer", r"Bearer\n", "site 1: prefix must be one word"),
        ("Authorization", r"X\r\nHost", "site 1: header must be"),
        ("Authorization", "X: y", "site 1: header must be"),
        ("Authorization", "Cookie", "site 1: header must be"),
        ("Authorization", "user-agent", "site 1: header must be"),
        ("Authorization", "Host", "site 1: header must be"),
        ("Authorization", "X-Forwarded-For", "site 1: header must be"),
        ("api.test", "API.test", "site 1: host must be only a name"),
        ("api.test", "https://api.test", "site 1: host must be only a name"),
        ("api.test", "api.test:443", "site 1: host must be only a name"),
        ("api.test", "*.api.test", "site 1: host must be only a name"),
        ("api.test", "api.test.", "site 1: host must be only a name"),
        ("api.test", "127.0.0.1", "site 1: host must be only a name"),
        ("api.test", "localhost", "site 1: host must be only a name"),
    ],
)
def test_mistakes_in_the_file_are_explained(tmp_path, before, after, message):
    assert before in SITE
    assert message in wrong(write(tmp_path, SITE.replace(before, after)))


def test_there_can_be_several_sites(tmp_path):
    other = SITE.replace("api.test", "b.test").replace('prefix = "Bearer"', "")
    keys = read_keys(write(tmp_path, SITE + other.replace("Authorization", "X-Api-Key")))
    assert keys.hosts == ["api.test", "b.test"]
    assert keys.key_for("https://b.test/x").value == KEY
    assert "site 2: this host is there twice" in wrong(write(tmp_path, SITE + SITE))
    many = "".join(SITE.replace("api", f"api{n}") for n in range(21))
    assert "can have at most 20 sites" in wrong(write(tmp_path, many))
    long = "".join(SITE.replace("api", f"{n}" + "a" * 60) for n in range(11))
    assert "more than 600 characters" in wrong(write(tmp_path, long))


def test_a_mistake_stops_the_start(tmp_path):
    folder = tmp_path / "config" / "web-tool-service"
    folder.mkdir(parents=True)
    write(folder, SITE, mode=0o644)
    environment = {
        **os.environ,
        "XDG_RUNTIME_DIR": str(tmp_path),
        "XDG_CONFIG_HOME": str(tmp_path / "config"),
    }

    def start(*options):
        command = [sys.executable, "-m", "web_tool_service", "--port", "0", *options]
        found = subprocess.run(command, env=environment, capture_output=True, text=True, timeout=10)
        assert KEY not in found.stderr and "Traceback" not in found.stderr
        return found.returncode, found.stderr

    path = folder / "keys.toml"
    assert start() == (1, f"cannot use the keys: others can use {path}: chmod 600 it\n")
    missing = str(tmp_path / "missing")
    assert start("--keys", missing) == (1, f"cannot use the keys: {missing} is not there\n")
    assert not (tmp_path / "tool-servers").exists()
