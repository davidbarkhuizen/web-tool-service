import asyncio
import re
from datetime import date
from types import SimpleNamespace

import pytest

from web_tool_service.errors import ToolError
from web_tool_service.net import check_url
from web_tool_service.sites import SITES, Entry, check_all, entry_for, is_at


@pytest.mark.parametrize("entry", SITES, ids=lambda entry: entry.hosts[0])
def test_each_entry_is_in_order(entry):
    assert entry.hosts and isinstance(entry.checked, date)
    assert 0 < len(entry.advice) <= 250
    assert entry.advice.isascii() and entry.advice.isprintable()
    assert not entry.advice.endswith(".")
    assert entry.way or not entry.needs_key
    for address in filter(None, (entry.way, entry.check and entry.check[0])):
        assert check_url(address) == address and address.startswith("https://")
    if entry.check:
        # Errors repeat the address, so it must not fit by itself.
        address, pattern = entry.check
        assert not re.search(pattern, address)
    # What the model fills in has no spaces. Nothing else in an address may have one either.
    for address in re.findall(r"https://(?:<[^>]*>|[^\s<])+", entry.advice):
        check_url(re.sub(r"<[^>]*>", "x", address))
    # No host is in two entries, and one below the host of another entry stands before it.
    for host in entry.hosts:
        assert entry_for(f"https://{host}/", SITES) is entry


def test_which_addresses_belong_to_a_site():
    for url in (
        "https://bmj.com/",
        "https://www.bmj.com/content/1",
        "HTTPS://WWW.BMJ.COM/",
        "https://bmj.com./",
        "http://bmj.com:8080/",
    ):
        assert is_at(url, ["example.com", "bmj.com"]), url
    for url in (
        "https://bmj.com.example/",
        "https://notbmj.com/",
        "https://com/",
        "https://192.0.2.1/bmj.com",
        "https://[2001:db8::1]/",
        "https://example.com/?bmj.com",
    ):
        assert not is_at(url, ["bmj.com"]), url


@pytest.mark.parametrize(
    "url",
    [
        # Its terms are not read yet.
        "https://stackoverflow.com/",
        "https://serverfault.com/",
        "https://stackexchange.com/",
        # The host is another one.
        "https://r.jina.ai/https://www.reddit.com/",
    ],
)
def test_what_has_no_entry(url):
    assert entry_for(url, SITES) is None


def test_old_copies_of_a_closed_site_are_not_closed():
    assert not entry_for("https://web.archive.org/web/2/https://www.reddit.com/", SITES).closed


def test_the_first_entry_that_fits_counts():
    below, above = (Entry((host,), "advice", date(2027, 1, 1)) for host in ("a.b.test", "b.test"))
    sites = (below, above)
    assert entry_for("https://www.a.b.test/", sites) is below
    assert entry_for("https://b.test/", sites) is above
    assert entry_for("https://c.b.test/", sites) is above


def entry(host, *check):
    return Entry((host,), "advice", date(2027, 1, 1), check=check or None)


def test_the_command_says_what_no_longer_fits(capsys):
    class Answers:
        async def fetch(self, url):
            if url == "refuses":
                raise ToolError(502, "site_failed", "it answered with status 401")
            # The first one ends last.
            await asyncio.sleep(0.05 if url == "slow" else 0)
            return SimpleNamespace(body=b"a word" if url == "fits" else b"\x1b[31m\xff")

    good = (entry("a.test", "fits", "word"), entry("b.test", "refuses", "status 401"))
    bad = (entry("c.test", "slow", "word"), entry("d.test", "other", "word"))
    assert asyncio.run(check_all(Answers(), (*good, entry("e.test")))) == 0
    assert capsys.readouterr().out.splitlines() == ["2 of 2 fit"]
    assert asyncio.run(check_all(Answers(), (*bad, *good))) == 1
    assert capsys.readouterr().out.splitlines() == [
        "c.test, checked 2027-01-01, slow: '\\x1b[31m\\ufffd'",
        "d.test, checked 2027-01-01, other: '\\x1b[31m\\ufffd'",
        "2 of 4 fit",
    ]


def test_the_command_makes_few_calls_at_once():
    class Counts:
        now = most = 0

        async def fetch(self, url):
            self.now += 1
            self.most = max(self.most, self.now)
            await asyncio.sleep(0.001)
            self.now -= 1
            return SimpleNamespace(body=b"a word")

    counts = Counts()
    asyncio.run(check_all(counts, [entry("a.test", "fits", "word")] * 10))
    assert counts.most == 4
