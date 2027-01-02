"""Known sites that refuse programs, and the official way to what they have.

The table is in known.py. `python -m web_tool_service.sites` tries whether the ways still work."""

import asyncio
import re
import sys
from collections.abc import Iterable
from urllib.parse import urlsplit

from .errors import ToolError
from .keys import Keys
from .known import SITES, Entry

KEY = "The user's key for it is sent by itself"
NO_KEY = (
    "It needs a key, and none is set: tell the user, "
    "who can add one as the README of web-tool-service says"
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


def advise(url: str, asked: str, keys: Keys, sites: Iterable[Entry]) -> tuple[str, str, bool]:
    """The advice for the address that answered, or else for the one that was asked, and what
    to say about a key for it. Each can be empty. Last, whether the advice is also for a page
    with enough text."""
    entry = entry_for(url, sites) or entry_for(asked, sites)
    # A closed site only gets here with the user's key.
    if entry is None or entry.closed:
        return "", "", False
    circle = bool(entry.way) and (_on_way(url, entry.way) or _on_way(asked, entry.way))
    about = ""
    if entry.needs_key and not keys.key_for(entry.way):
        about = NO_KEY
    elif entry.needs_key and not circle:
        about = KEY
    return "" if circle else entry.advice, about, entry.on_full_pages and not circle


async def check_all(fetcher, sites: Iterable[Entry] = SITES) -> int:
    """Prints what no longer fits, and how many do. 1 if one failed, otherwise 0."""
    # The fetcher has such a limit too, but there the time of a call begins before its turn.
    few = asyncio.Semaphore(4)

    async def one(entry: Entry) -> str:
        """What to print, or nothing if it fits."""
        address, pattern = entry.check
        async with few:
            try:
                text = (await fetcher.fetch(address)).body.decode("utf-8", "replace")
            except ToolError as error:
                text = error.message
        if re.search(pattern, text):
            return ""
        # By a stranger, and on its way to a terminal.
        return f"{entry.hosts[0]}, checked {entry.checked}, {address}: {ascii(text[:200])}"

    said = await asyncio.gather(*(one(entry) for entry in sites if entry.check))
    wrong = [line for line in said if line]
    for line in wrong:
        print(line)
    print(f"{len(said) - len(wrong)} of {len(said)} fit")
    return 1 if wrong else 0


if __name__ == "__main__":
    from .net import Fetcher  # It imports this file.

    # With an empty table, as a closed site would not be asked otherwise.
    sys.exit(asyncio.run(check_all(Fetcher(sites=()))))
