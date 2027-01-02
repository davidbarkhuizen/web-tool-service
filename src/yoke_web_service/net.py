"""Fetches from the public internet, and from nowhere else.

The service stands inside the user's network. So names are looked up here, every address
is checked, and the connection goes to exactly the address that was checked."""

import asyncio
import ipaddress
import math
import re
import socket
import ssl
import zlib
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from enum import Enum
from typing import Protocol
from urllib.parse import urljoin, urlsplit

import httpcore

from .errors import ToolError
from .keys import Key, Keys
from .sites import SITES, Entry, advise, entry_for, is_at

CONNECT_SECONDS = 5
ALL_SECONDS = 30
MOST_BYTES = 5_000_000
MOST_PDF_BYTES = 50_000_000
# The most that is unpacked at once.
PIECE = 1 << 18
# While a page is searched as it arrives, nothing of it is kept, so it can be much larger.
MOST_SEARCHED = 500_000_000
SEARCH_SECONDS = 150
# How much of a page says what it is.
START = 8_192
GZIP = b"\x1f\x8b"
PACKED = ("application/gzip", "application/x-gzip", "application/octet-stream")
PDF = "application/pdf"
REDIRECTS = 5
# Between the starts of two calls for the same host, as some sites refuse several at once.
PAUSE = 1.0
# If a site has had too many requests and asks for no more than this, it is asked once more.
MOST_PATIENCE = 10

# Sites whose rules ask programs to say whom to write to. Only they get the user's address.
ASK_FOR_EMAIL = (
    "mediawiki.org",
    "wikibooks.org",
    "wikidata.org",
    "wikimedia.org",
    "wikinews.org",
    "wikipedia.org",
    "wikiquote.org",
    "wikisource.org",
    "wikiversity.org",
    "wikivoyage.org",
    "wiktionary.org",
    "sec.gov",
)
LONGEST_URL = 1_000

# How many addresses of a name are tried.
TRIES = 3

Address = ipaddress.IPv4Address | ipaddress.IPv6Address
Resolve = Callable[[str, int], Awaitable[list[str]]]

# IPv6 networks with an IPv4 address at the end, through which one could be reached.
_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_COMPATIBLE = ipaddress.ip_network("::/96")
_NEVER = [
    ipaddress.ip_network(net)
    for net in ("100.64.0.0/10", "192.0.0.0/24", "192.88.99.0/24", "fec0::/10", "64:ff9b:1::/48")
]


def is_public(address: Address) -> bool:
    if isinstance(address, ipaddress.IPv6Address):
        inner = address.ipv4_mapped or address.sixtofour
        if inner is None and address in _NAT64:
            inner = ipaddress.IPv4Address(int(address) & 0xFFFFFFFF)
        if inner is not None:
            return is_public(inner)
        # A name for a tunnel, with the addresses of both its ends.
        if address.teredo is not None or address in _COMPATIBLE:
            return False
    if any(address.version == net.version and address in net for net in _NEVER):
        return False
    return (
        address.is_global
        and not address.is_multicast
        and not address.is_reserved
        and not address.is_private
        and not address.is_loopback
        and not address.is_link_local
        and not address.is_unspecified
    )


async def look_up(host: str, port: int) -> list[str]:
    loop = asyncio.get_running_loop()
    found = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(str(entry[4][0]) for entry in found))


class _NotPublic(Exception):
    pass


class _NoSuchHost(Exception):
    pass


class _BrokenOff(Exception):
    pass


class _Later(Exception):
    def __init__(self, seconds: int):
        self.seconds = seconds


class _Checked(httpcore.AsyncNetworkBackend):
    """Connects only to public addresses. httpcore asks it for every connection."""

    def __init__(self, resolve: Resolve, allow: Callable[[Address], bool]):
        self._resolve = resolve
        self._allow = allow
        self._inner = httpcore.AnyIOBackend()

    async def connect_tcp(
        self, host, port, timeout=None, local_address=None, socket_options=None
    ) -> httpcore.AsyncNetworkStream:
        try:
            # An address in brackets has them removed already.
            found = await self._resolve(host, port)
            addresses = [ipaddress.ip_address(text.split("%")[0]) for text in found]
        except (OSError, UnicodeError, ValueError):
            raise _NoSuchHost from None
        if not addresses:
            raise _NoSuchHost
        # One that is not public spoils all: the name may be made to find it.
        for address in addresses:
            if not self._allow(address):
                raise _NotPublic(f"{host} is {address}")
        for number, address in enumerate(addresses[:TRIES], 1):
            try:
                return await self._inner.connect_tcp(str(address), port, timeout=timeout)
            except (httpcore.ConnectError, httpcore.ConnectTimeout):
                if number == min(len(addresses), TRIES):
                    raise
        raise AssertionError

    async def connect_unix_socket(self, path, timeout=None, socket_options=None):
        raise _NotPublic("a socket")

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)


class End(Enum):
    """Why no more of a page was read."""

    WHOLE = "there was no more"
    OPEN = "the connection ended, and the site did not say whether that was all"
    CUT = "it is larger than may be read"
    BROKEN = "it broke off on its way"
    LATE = "the time was over"
    ENOUGH = "the search needs no more"


class Search(Protocol):
    """Gets a page as it arrives, if it wants that."""

    def takes(self, start: bytes, content_type: str, charset: str | None) -> bool: ...

    def feed(self, piece: bytes) -> None: ...

    @property
    def enough(self) -> bool: ...


@dataclass
class Page:
    url: str
    content_type: str
    charset: str | None
    # None if a search got it.
    body: bytes | None
    # How many bytes were read, after unpacking, and why no more.
    read: int
    end: End
    # The bytes of all of it, if the site says so, and whether that is packed by gzip.
    size: int | None = None
    packed: bool = False
    # Whether a key was sent, or why not, if there is one for the site.
    about_key: str | None = None
    # Whether the site lets it be used for another call.
    keep: bool = True
    # Where else to look, if it has little text, or also if it has enough.
    advice: str = ""
    on_full_pages: bool = False

    def part(self, why: str = "") -> str:
        """How much of it was read."""
        packed = ""
        of = f" of {in_words(self.size)}" if self.size else ""
        if of and self.packed:
            of, packed = "", f". Packed, all of it has {in_words(self.size)}"
        return f"{in_words(self.read)}{of}{why}{packed}"


def in_words(size: int) -> str:
    """Rounded up, so that more than a limit never looks like the limit."""
    if size < 100_000:
        return f"{math.ceil(size / 1_000)} kB"
    return f"{math.ceil(size / 100_000) / 10}".removesuffix(".0") + " MB"


def check_url(url: str) -> str:
    """The address as it is requested, without what follows #."""
    wrong = ToolError(
        422, "bad_url", "url must be a whole address, such as https://example.com/page"
    )
    if len(url) > LONGEST_URL:
        raise ToolError(422, "bad_url", f"url can have at most {LONGEST_URL} characters")
    # What is requested must be what the user saw. So nothing is repaired.
    if not re.fullmatch(r"https?://[!-~]+", url, re.IGNORECASE) or "\\" in url:
        raise wrong
    url = url.partition("#")[0]
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        raise wrong from None
    if "@" in parts.netloc:
        raise ToolError(422, "bad_url", "url must not have a user name or password")
    named = host and re.fullmatch(r"[a-z0-9_]([a-z0-9._-]*[a-z0-9_.])?", host)
    numbered = host and parts.netloc.startswith("[") and re.fullmatch(r"[0-9a-f:.]+", host)
    if not (named or numbered) or port == 0:
        raise wrong
    return url


# Only a hint. The archive is another stranger, so the client decides whether it gets the address.
ARCHIVE = (
    "An old copy of a public page may be in the Wayback Machine: fetch "
    "https://web.archive.org/web/2/ with the whole address behind it"
)


def asks_for_email(url: str) -> bool:
    """Not without encryption, as others could read it on the way."""
    return is_at(url, ASK_FOR_EMAIL) and urlsplit(url).scheme.lower() == "https"


@dataclass
class _Call:
    # The address that the client gave.
    asked: str
    email: str | None
    search: Search | None
    limit: asyncio.Timeout
    # For the address that the client gave, until it leads to another host.
    key: Key | None
    # Whether a site may still be asked once more.
    patient: bool = True


class Fetcher:
    """What it is made with is only changed by tests. There is no setting for it."""

    def __init__(
        self,
        resolve: Resolve = look_up,
        allow: Callable[[Address], bool] = is_public,
        ssl_context: ssl.SSLContext | None = None,
        seconds: float = ALL_SECONDS,
        search_seconds: float = SEARCH_SECONDS,
        keys: Keys | None = None,
        sites: tuple[Entry, ...] = SITES,
    ):
        self._resolve = resolve
        self._allow = allow
        self._ssl = ssl_context or ssl.create_default_context()
        self._seconds = seconds
        self._search_seconds = search_seconds
        self.keys = keys or Keys()
        self._sites = sites
        self._few = asyncio.Semaphore(4)
        # When the next call for a host may start.
        self._next: dict[str, float] = {}

    async def fetch(self, url: str, email: str | None = None, search: Search | None = None) -> Page:
        url = check_url(url)
        key = self.keys.key_for(url)
        self._stop_if_closed(url, url, key)
        # Not in the time for the page.
        await self._turn(urlsplit(url).hostname or "")
        try:
            async with asyncio.timeout(self._seconds) as limit, self._few:
                return await self._follow(url, _Call(url, email, search, limit, key))
        except TimeoutError:
            raise ToolError(
                504, "timeout", self._with_advice("no answer in time", url, url)
            ) from None

    def _with_advice(self, message: str, url: str, asked: str) -> str:
        advice, about_way, _ = advise(url, asked, self.keys, self._sites)
        return ". ".join(filter(None, (message, advice, about_way)))

    def _stop_if_closed(self, url: str, asked: str, key: Key | None) -> None:
        """Before anything is sent or looked up. With a key that will be sent, the user has an
        agreement with the site."""
        entry = entry_for(url, self._sites)
        if entry is None or not entry.closed or (key and key is self.keys.key_for(url)):
            return
        message = _leading(url, asked, "and that")
        raise ToolError(502, "site_failed", f"{message} was not fetched. {entry.advice}")

    async def _turn(self, host: str) -> None:
        now = asyncio.get_running_loop().time()
        self._next = {host: at for host, at in self._next.items() if at > now}
        start = self._next.get(host, now)
        self._next[host] = start + PAUSE
        await asyncio.sleep(start - now)

    async def _follow(self, url: str, call: _Call) -> Page:
        leads_on = "the page leads on to an address that is not followed"
        for _ in range(REDIRECTS + 1):
            host = urlsplit(url).hostname or ""
            try:
                page, to = await self._patiently(url, call)
            except _NotPublic as error:
                message = "this address cannot be fetched"
                raise ToolError(422, "not_public", message, str(error)) from None
            except _NoSuchHost:
                detail = "no such host"
                raise ToolError(502, "site_failed", f"{host} cannot be reached", detail) from None
            except (httpcore.ConnectTimeout, httpcore.ReadTimeout, httpcore.WriteTimeout):
                message = self._with_advice(f"no answer from {host} in time", url, call.asked)
                raise ToolError(504, "timeout", message) from None
            except (httpcore.NetworkError, httpcore.ProtocolError, OSError) as error:
                certificate = isinstance(error.__context__, ssl.SSLCertVerificationError)
                certificate = certificate or "CERTIFICATE_VERIFY" in str(error)
                detail = "its certificate is not valid" if certificate else "no connection"
                message = self._with_advice(f"{host} cannot be reached", url, call.asked)
                raise ToolError(502, "site_failed", message, detail) from None
            except zlib.error:
                raise ToolError(502, "site_failed", f"{host} sent a damaged page") from None
            if page is not None:
                return page
            try:
                following = check_url(urljoin(url, to))
            except (ToolError, ValueError):
                raise ToolError(502, "site_failed", leads_on, "a wrong address") from None
            if call.key and call.key.is_in(following):
                raise ToolError(502, "site_failed", leads_on, "it has the key in it")
            if urlsplit(url).scheme == "https" and urlsplit(following).scheme != "https":
                raise ToolError(502, "site_failed", leads_on, "from https to http")
            url = following
            self._stop_if_closed(url, call.asked, call.key)
        raise ToolError(502, "site_failed", leads_on, "too many redirects")

    async def _patiently(self, url: str, call: _Call) -> tuple[Page | None, str]:
        try:
            return await self._get(url, call)
        except _Later as later:
            call.patient = False
            call.limit.reschedule(call.limit.when() + later.seconds)
            await asyncio.sleep(later.seconds)
        return await self._get(url, call)

    async def _get(self, url: str, call: _Call) -> tuple[Page | None, str]:
        """A page, or where it leads."""
        parts = urlsplit(url)
        default = {"http": 80, "https": 443}[parts.scheme]
        host = parts.netloc.lower().removesuffix(f":{default}")
        asks = asks_for_email(url)
        headers = {
            "Host": host,
            "User-Agent": "yoke-web-service" + (f" ({call.email})" if asks and call.email else ""),
            "Accept": "text/html,application/xhtml+xml,text/plain,application/json,*/*;q=0.5",
            "Accept-Encoding": "gzip",
            "Connection": "close",
        }
        # Once an address led to another host, the user has not seen where it goes. So the key
        # is not sent any more, even if it leads back.
        if call.key is not self.keys.key_for(url):
            call.key = None
        if call.key:
            headers[call.key.header] = call.key.value
        limit = {"connect": CONNECT_SECONDS, "read": self._seconds, "write": CONNECT_SECONDS}
        # A pool for each request, so that nothing is left over from another one. It takes
        # no proxy from the environment.
        async with (
            httpcore.AsyncConnectionPool(
                ssl_context=self._ssl, network_backend=_Checked(self._resolve, self._allow)
            ) as pool,
            pool.stream("GET", url, headers=headers, extensions={"timeout": limit}) as answer,
        ):
            found = {
                name.decode("latin-1").lower(): value.decode("latin-1")
                for name, value in reversed(answer.headers)
            }
            if answer.status in (301, 302, 303, 307, 308) and "location" in found:
                return None, found["location"]
            if answer.status == 429 and call.patient:
                wait = _wait(found.get("retry-after", ""), datetime.now(UTC))
                if wait is not None and wait <= MOST_PATIENCE:
                    raise _Later(max(wait, 1))
            if answer.status != 200:
                advice = about_way = ""
                if answer.status in (202, 203, 401, 403, 429):
                    advice, about_way, _ = advise(url, call.asked, self.keys, self._sites)
                retry_after = found.get("retry-after", "")
                message = _refusal(url, call.asked, answer.status, retry_after, not advice)
                about_key = self._about_key(url, call)
                if about_key and answer.status in (401, 403):
                    message += f". {about_key.capitalize()}"
                # What needs a key is in no archive, and its address is nobody else's business.
                keys = about_key or about_way or self.keys.has(call.asked)
                hint = not (keys or advice or _archived(call.asked))
                if answer.status in (403, 404, 410) and hint:
                    message += f". {ARCHIVE}"
                for more in filter(None, (advice, about_way)):
                    message += f". {more}"
                detail = None
                if asks and not call.email:
                    detail = "it asks programs for an email address, and none is set"
                raise ToolError(502, "site_failed", message, detail)
            encoding = found.get("content-encoding", "identity").strip().lower()
            if encoding not in ("identity", "gzip", "x-gzip", ""):
                raise ToolError(502, "site_failed", f"{parts.hostname} sent a page in an odd form")
            kind, _, rest = found.get("content-type", "").partition(";")
            kind = kind.strip().lower()
            charset = re.search(r"charset\s*=\s*[\"']?([\w.:-]+)", rest, re.IGNORECASE)
            charset = charset and charset[1]
            packed = "gzip" in encoding
            length = found.get("content-length", "")
            # In parts, the page ends where they do, whatever its length is said to be.
            sized = re.fullmatch(r"[0-9]{1,15}", length) and "transfer-encoding" not in found
            stream = answer.aiter_stream()
            if packed:
                stream = _unpacked(stream)
            start, stream = await _peek(stream)
            if start.startswith(GZIP):
                # A file that is packed itself. What is in it says what it is.
                packed, kind = True, "" if kind in PACKED else kind
                start, stream = await _peek(_unpacked(stream))
            search = call.search
            if search and not is_pdf(kind, start) and search.takes(start, kind, charset):
                body = None
                read, end = await self._pour(stream, search, call.limit)
            else:
                body, end = await _read(stream, kind)
                read = len(body)
            if end is End.WHOLE and not (packed or length or "transfer-encoding" in found):
                end = End.OPEN
        size = int(length) if sized else None
        about_key = self._about_key(url, call)
        keep = not _no_store(answer.headers)
        advice, about_way, full = advise(url, call.asked, self.keys, self._sites)
        advice = ". ".join(filter(None, (advice, about_way)))
        page = Page(
            url, kind, charset, body, read, end, size, packed, about_key, keep, advice, full
        )
        return page, ""

    def _about_key(self, url: str, call: _Call) -> str | None:
        if call.key:
            return "the key for this site was sent"
        if not self.keys.has(url):
            return None
        if url == call.asked:
            return "no key was sent, as that needs https and the usual port"
        return "no key was sent, as another address led there"

    async def _pour(self, stream, search: Search, limit: asyncio.Timeout) -> tuple[int, End]:
        """Gives a page to a search as it arrives. What was searched counts, however it ends."""
        now = asyncio.get_running_loop().time
        until = now() + self._search_seconds
        # The last piece may still be searched then.
        limit.reschedule(until + 10)
        read = 0
        try:
            while now() < until:
                async with asyncio.timeout_at(until):
                    piece = await anext(stream, None)
                if piece is None:
                    return read, End.WHOLE
                room = MOST_SEARCHED - read
                read += len(piece[:room])
                # In a thread, so that other calls go on.
                await asyncio.to_thread(search.feed, piece[:room])
                if search.enough:
                    return read, End.ENOUGH
                if len(piece) > room:
                    return read, End.CUT
        except TimeoutError:
            return read, End.LATE
        except (_BrokenOff, zlib.error, OSError):
            return read, End.BROKEN
        except (httpcore.TimeoutException, httpcore.NetworkError, httpcore.ProtocolError):
            return read, End.BROKEN
        return read, End.LATE


def _leading(url: str, asked: str, link: str) -> str:
    """The address that was asked, and where it led to, if that is another one."""
    message = _short(asked, 150)
    if url != asked:
        # Only the host, as the rest of that address is by a stranger.
        message += f" leads on to {_short(urlsplit(url).hostname or '', 50)}, {link}"
    return message


def _refusal(url: str, asked: str, status: int, retry_after: str, others: bool) -> str:
    """`others` is whether to say that other addresses may work."""
    message = _leading(url, asked, "which")
    message += f" answered with status {status}"
    wait = wait_in_words(retry_after, datetime.now(UTC))
    if status in (401, 403):
        message += ", so it refuses this. Do not try this address again"
        if others:
            message += ". Others of the site may work"
    elif status == 429:
        again = f"Try again in {wait}" if wait else "It does not say when to try again"
        message += f": too many requests. {again}. Fetch other things first, and then this alone"
    elif status == 503 and wait:
        message += f". Try again in {wait}"
    elif status == 404 and _archived(asked):
        message += ", so the archive probably has no copy of this address"
    return message


def _archived(url: str) -> bool:
    return is_at(url, ["archive.org"])


def _short(text: str, most: int) -> str:
    return text if len(text) <= most else text[:most] + "…"


def _wait(retry_after: str, now: datetime) -> int | None:
    """In seconds. The header has those, or a date."""
    if re.fullmatch(r"[0-9]{1,8}", retry_after):
        return int(retry_after)
    try:
        date = parsedate_to_datetime(retry_after)
    except (ValueError, OverflowError):
        return None
    # Without a time zone, it is UTC.
    date = date if date.tzinfo else date.replace(tzinfo=UTC)
    return math.ceil((date - now).total_seconds())


def wait_in_words(retry_after: str, now: datetime) -> str | None:
    """What is longer than a year is no help."""
    seconds = _wait(retry_after, now)
    if seconds is None:
        return None
    for size, name in ((86_400, "days"), (3_600, "hours"), (60, "minutes")):
        # So that none of them is ever 1.
        if seconds > size * 1.5:
            return f"{math.ceil(seconds / size)} {name}" if seconds <= 366 * 86_400 else None
    return f"{seconds} seconds" if seconds > 5 else "a few seconds"


def _no_store(headers) -> bool:
    """The header can be there more than once, each time with several values."""
    values = [value for name, value in headers if name.lower() == b"cache-control"]
    return b"no-store" in [one.strip().lower() for one in b",".join(values).split(b",")]


def is_pdf(kind: str, body: bytes | bytearray) -> bool:
    """Some sites call a PDF something else."""
    return kind == PDF or body.startswith(b"%PDF-")


async def _peek(stream) -> tuple[bytes, AsyncIterator[bytes]]:
    """How a page starts, and all of it."""
    start = bytearray()
    broken = False
    try:
        async for piece in stream:
            start += piece
            if len(start) >= START:
                break
    except _BrokenOff:
        broken = True

    async def whole():
        yield bytes(start)
        if broken:
            raise _BrokenOff
        async for piece in stream:
            yield piece

    return bytes(start), whole()


async def _read(stream, kind: str) -> tuple[bytes, End]:
    """The body up to its limit."""
    body = bytearray()
    try:
        async for piece in stream:
            body += piece
            most = MOST_PDF_BYTES if is_pdf(kind, body) else MOST_BYTES
            if len(body) > most:
                return bytes(body[:most]), End.CUT
    except _BrokenOff:
        return bytes(body), End.BROKEN
    return bytes(body), End.WHOLE


async def _unpacked(stream) -> AsyncIterator[bytes]:
    """What was packed by gzip, in pieces of limited size, however small it was packed."""
    unpack = None
    begun = False
    async for piece in stream:
        while piece:
            if unpack is None:
                # Several files in one count as one. Something else behind them does not count.
                if begun and not piece.startswith(b"\x1f"):
                    return
                unpack, begun = zlib.decompressobj(16 + zlib.MAX_WBITS), True
            out = unpack.decompress(piece, PIECE)
            while out:
                yield out
                # What did not fit is still in there, even if all of the piece was taken.
                out = unpack.decompress(unpack.unconsumed_tail, PIECE)
            piece = unpack.unconsumed_tail
            if unpack.eof:
                piece, unpack = unpack.unused_data, None
    # Without this, half a page would look like a whole one.
    if unpack is not None:
        raise _BrokenOff
