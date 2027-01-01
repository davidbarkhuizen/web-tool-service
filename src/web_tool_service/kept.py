"""The PDF files from the web that were read last, so that a client can read on in one."""

import asyncio
import time
from dataclasses import dataclass

from .net import Page

SECONDS = 600
MOST_BYTES = 100_000_000

# The address that was asked for, and the email address that came with the call.
Name = tuple[str, str | None]


@dataclass
class _File:
    page: Page
    fetched: float
    end: asyncio.TimerHandle


class Kept:
    """Only in memory. A file is forgotten if nobody has read on in it for a while."""

    def __init__(self, seconds: float = SECONDS, most: int = MOST_BYTES):
        self._seconds = seconds
        self._most = most
        # The one that was not used for the longest time is the first.
        self._files: dict[Name, _File] = {}

    def __len__(self) -> int:
        return len(self._files)

    def get(self, name: Name) -> tuple[Page, float] | None:
        """A file, and how many seconds ago it was fetched. Its time begins anew."""
        file = self.drop(name)
        if file is None:
            return None
        self._add(name, file.page, file.fetched)
        return file.page, time.monotonic() - file.fetched

    def put(self, name: Name, page: Page) -> None:
        self.drop(name)
        self._add(name, page, time.monotonic())
        while sum(len(file.page.body) for file in self._files.values()) > self._most:
            self.drop(next(iter(self._files)))

    def drop(self, name: Name) -> _File | None:
        file = self._files.pop(name, None)
        if file:
            file.end.cancel()
        return file

    def _add(self, name: Name, page: Page, fetched: float) -> None:
        # Not only at the next call, as there may be none.
        end = asyncio.get_running_loop().call_later(self._seconds, self.drop, name)
        self._files[name] = _File(page, fetched, end)


def note(seconds: float) -> str:
    minutes = int(seconds // 60)
    ago = f"{minutes} minute" + "s" * (minutes != 1) if minutes else "less than a minute"
    return (
        f"from the file as it was fetched {ago} ago. "
        "Call fetch_url without first_page to fetch it anew"
    )
