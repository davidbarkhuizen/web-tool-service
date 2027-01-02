"""Known sites that refuse programs, and the official way to what they have.

A new site is one new entry in SITES. Read its terms first: no advice leads to a way that may
not be used by a model. `python -m web_tool_service.sites` tries whether the ways still work."""

import asyncio
import re
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlsplit

from .errors import ToolError
from .keys import Keys


@dataclass(frozen=True)
class Entry:
    # With all their subdomains.
    hosts: tuple[str, ...]
    # For the model, word for word. At most 250 characters, without a full stop at the end.
    advice: str
    # When somebody last saw that it is true.
    checked: date
    # How the addresses of the official way begin, if it is on one of the hosts or needs a key.
    way: str | None = None
    needs_key: bool = False
    # Nothing is sent to a closed site, unless the user has a key for it.
    closed: bool = False
    # An address, and a pattern for what it answers, or for the message if it refuses.
    check: tuple[str, str] | None = None


KEY = "The user's key for it is sent by itself"
NO_KEY = (
    "It needs a key, and none is set: tell the user, "
    "who can add one as the README of web-tool-service says"
)

_PAPERS = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=DOI:"
_PAPERS_END = "&format=json&resultType=core"

SITES: tuple[Entry, ...] = (
    Entry(
        hosts=("crates.io",),
        advice="For a Rust crate, fetch https://crates.io/api/v1/crates/<name>",
        checked=date(2027, 1, 2),
        way="https://crates.io/api/",
        check=("https://crates.io/api/v1/crates/ureq", '"ureq"'),
    ),
    Entry(
        hosts=("npmjs.com",),
        advice="For an npm package, fetch https://registry.npmjs.org/<name>/latest",
        checked=date(2027, 1, 2),
        check=("https://registry.npmjs.org/express/latest", '"express"'),
    ),
    Entry(
        hosts=("pypi.org",),
        advice="For a Python package, fetch https://pypi.org/pypi/<name>/json",
        checked=date(2027, 1, 2),
        way="https://pypi.org/pypi/",
        check=("https://pypi.org/pypi/requests/json", '"requests"'),
    ),
    Entry(
        hosts=("bmj.com", "science.org", "jamanetwork.com"),
        advice="For a journal article with a DOI, its summary and links to free copies are at "
        f"{_PAPERS}<doi>{_PAPERS_END}",
        checked=date(2027, 1, 2),
        check=(f"{_PAPERS}10.1136/bmj.n71{_PAPERS_END}", "PRISMA"),
    ),
    Entry(
        hosts=("semanticscholar.org",),
        advice="To look for scientific papers, fetch "
        "https://api.openalex.org/works?search=<words>&per-page=5",
        checked=date(2027, 1, 2),
        check=("https://api.openalex.org/works?search=PRISMA&per-page=5", '"results"'),
    ),
    Entry(
        hosts=("courtlistener.com", "casemine.com", "leagle.com", "dockets.justia.com"),
        advice="For decisions of US courts, fetch "
        "https://www.courtlistener.com/api/rest/v4/search/?q=<words>&type=o",
        checked=date(2027, 1, 2),
        way="https://www.courtlistener.com/api/",
        needs_key=True,
        # Without a key, that is the right answer.
        check=(
            "https://www.courtlistener.com/api/rest/v4/search/?q=copyright&type=o",
            "status 401",
        ),
    ),
    Entry(
        hosts=("search.sunbiz.org",),
        advice="No address of this register has worked for programs so far. "
        "Ask the user to look it up in a browser",
        checked=date(2027, 1, 2),
    ),
    Entry(
        hosts=("duckduckgo.com",),
        advice="To search the web, use search_web",
        checked=date(2027, 1, 2),
    ),
    Entry(
        hosts=("reddit.com", "redd.it"),
        advice="Reddit allows no programs, and has no interface that this service can use. "
        "Nothing was sent to Reddit, and its other addresses will not work either. "
        "Look for another source, or ask the user to read it in a browser",
        checked=date(2027, 1, 2),
        closed=True,
        check=("https://www.reddit.com/robots.txt", r"(?m)^Disallow: /\s*$"),
    ),
)


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").rstrip(".")


def is_at(url: str, hosts: Iterable[str]) -> bool:
    """Whether it is at one of these hosts, or at a subdomain of one."""
    host = _host(url)
    return any(host == one or host.endswith("." + one) for one in hosts)


def entry_for(url: str, sites: Iterable[Entry]) -> Entry | None:
    return next((entry for entry in sites if is_at(url, entry.hosts)), None)


def _on_way(url: str, way: str) -> bool:
    """Scheme and port do not count."""
    return _host(url) == _host(way) and urlsplit(url).path.startswith(urlsplit(way).path)


def advise(url: str, asked: str, keys: Keys, sites: Iterable[Entry]) -> tuple[str, str]:
    """The advice for the address that answered, or else for the one that was asked, and what
    to say about a key for it. Each can be empty."""
    entry = entry_for(url, sites) or entry_for(asked, sites)
    # A closed site only gets here with the user's key.
    if entry is None or entry.closed:
        return "", ""
    circle = entry.way and (_on_way(url, entry.way) or _on_way(asked, entry.way))
    about = ""
    if entry.needs_key and not keys.key_for(entry.way):
        about = NO_KEY
    elif entry.needs_key and not circle:
        about = KEY
    return "" if circle else entry.advice, about


async def check_all(fetcher, sites: Iterable[Entry] = SITES) -> int:
    """Prints a line for each check. 1 if one failed, otherwise 0."""
    failed = 0
    for entry in sites:
        if not entry.check:
            continue
        address, pattern = entry.check
        try:
            text = (await fetcher.fetch(address)).body.decode("utf-8", "replace")
        except ToolError as error:
            text = error.message
        said = "ok"
        if not re.search(pattern, text):
            # By a stranger, and on its way to a terminal.
            failed, said = 1, ascii(text[:200])
        print(f"{entry.hosts[0]}, checked {entry.checked}: {said}")
    return failed


if __name__ == "__main__":
    from .net import Fetcher  # It imports this file.

    # With an empty table, as a closed site would not be asked otherwise.
    sys.exit(asyncio.run(check_all(Fetcher(sites=()))))
