"""Keys for single sites, which the user has in a file that nobody else can read.

A key is in no message, note or log, and not in `repr`. Errors about the file say where a
mistake is, and never what stands there, as that could be the key."""

import base64
import binascii
import os
import re
import stat
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass, field
from html.entities import html5
from pathlib import Path
from urllib.parse import urlsplit

MOST_FILE = 100_000
MOST_SITES = 20
# In characters. The names of all sites have to fit into the description of the tool.
MOST_NAMES = 600
# A shorter one could not be removed from a text without damage to other words.
LEAST_KEY, MOST_KEY = 8, 4_000
# The usual one of https, which an address need not name.
PORTS = (None, 443)

HIDDEN = "[key removed]"

FIELDS = {"host", "header", "prefix", "key"}
# These say what the request is, where it goes or who asks, and are not for keys.
NOT_FOR_KEYS = re.compile(
    r"(host|user-agent|accept|accept-.*|connection|keep-alive|content-.*|transfer-encoding|te"
    r"|trailer|upgrade|expect|cookie2?|referer|origin|range|if-.*|forwarded|x-forwarded-.*|via"
    r"|proxy-.*|sec-.*)",
    re.IGNORECASE,
)


class BadKeys(Exception):
    """A mistake in the file. The text can be shown."""


@dataclass(frozen=True)
class Key:
    host: str
    header: str
    value: str = field(repr=False)
    # What of it must not be shown, and how long that can be in a text.
    secrets: re.Pattern = field(repr=False)
    longest: int = field(repr=False)

    def is_in(self, text: str) -> bool:
        return bool(self.secrets.search(text))


class Keys:
    def __init__(self, keys: Iterable[Key] = ()):
        self._keys = {key.host: key for key in keys}

    @property
    def hosts(self) -> list[str]:
        return sorted(self._keys)

    def has(self, url: str) -> bool:
        """Whether there is one for this host, also if it cannot be sent."""
        return (urlsplit(url).hostname or "") in self._keys

    def key_for(self, url: str) -> Key | None:
        """Only for exactly this host, at the usual port of https."""
        parts = urlsplit(url)
        if parts.scheme.lower() != "https" or parts.port not in PORTS:
            return None
        return self._keys.get(parts.hostname or "")


class Hider:
    """Removes a key from a text, as a site can repeat what it was sent. The text can arrive in
    parts, also if the key is split between two."""

    def __init__(self, key: Key | None):
        self._key = key
        self._rest = ""

    def __call__(self, text: str, last: bool = True) -> str:
        if not self._key:
            return text
        text = self._key.secrets.sub(HIDDEN, self._rest + text)
        end = len(text) if last else max(0, len(text) - self._key.longest + 1)
        self._rest = text[end:]
        return text[:end]


def default_path() -> Path:
    folder = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(folder) / "web-tool-service" / "keys.toml"


def read_keys(path: Path, needed: bool = False) -> Keys:
    """The keys in a file. It may only be missing if it is not `needed`."""
    text = _read(path, needed)
    if text is None:
        return Keys()
    try:
        content = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, RecursionError) as error:
        # Only the place, as the rest can quote the line.
        line = re.search(r"\(at line ([0-9]+)", str(error))
        where = f" in line {line[1]}" if line else ""
        raise BadKeys(f"{path} is not TOML{where}") from None
    sites = content.get("sites")
    if set(content) - {"sites"} or not isinstance(sites, list):
        raise BadKeys(f"{path} must have only entries that begin with [[sites]]")
    if len(sites) > MOST_SITES:
        raise BadKeys(f"{path} can have at most {MOST_SITES} sites")
    keys: dict[str, Key] = {}
    for number, site in enumerate(sites, 1):
        try:
            key = _site(site)
            if key.host in keys:
                raise BadKeys("this host is there twice")
        except BadKeys as wrong:
            raise BadKeys(f"{path}, site {number}: {wrong}") from None
        keys[key.host] = key
    if sum(len(host) + 2 for host in keys) > MOST_NAMES:
        raise BadKeys(f"{path}: the hosts have more than {MOST_NAMES} characters together")
    return Keys(keys.values())


def _read(path: Path, needed: bool) -> str | None:
    try:
        # What is checked must be what is read. A pipe must not stop the start.
        with open(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC), "rb") as file:
            found = os.fstat(file.fileno())
            if not stat.S_ISREG(found.st_mode) or found.st_uid != os.getuid():
                raise BadKeys(f"{path} is not a file of yours")
            if found.st_mode & 0o077:
                raise BadKeys(f"others can use {path}: chmod 600 it")
            content = file.read(MOST_FILE + 1)
    except FileNotFoundError:
        if needed:
            raise BadKeys(f"{path} is not there") from None
        return None
    except OSError as error:
        raise BadKeys(f"{path} cannot be read: {error.strerror}") from None
    if len(content) > MOST_FILE:
        raise BadKeys(f"{path} is too large")
    try:
        return content.decode()
    except UnicodeDecodeError:
        raise BadKeys(f"{path} is not UTF-8") from None


def _site(site: object) -> Key:
    if not isinstance(site, dict) or not all(isinstance(value, str) for value in site.values()):
        raise BadKeys("each value must be text in quotes")
    if not {"host", "header", "key"} <= set(site) <= FIELDS:
        raise BadKeys("it must have host, header and key, may have prefix, and nothing else")
    host, header, key, prefix = site["host"], site["header"], site["key"], site.get("prefix")
    label = r"[a-z0-9_]([a-z0-9_-]*[a-z0-9_])?"
    if len(host) > 253 or not re.fullmatch(rf"({label}\.)+[a-z]({label})?", host):
        raise BadKeys("host must be only a name in small letters, such as api.example.com")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", header) or NOT_FOR_KEYS.fullmatch(header):
        raise BadKeys("header must be the name of a header for keys, such as Authorization")
    if prefix is not None and not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", prefix):
        raise BadKeys("prefix must be one word, such as Bearer")
    # Nothing that could end the header and begin another one.
    if not re.fullmatch(r"[!-~]+", key) or not LEAST_KEY <= len(key) <= MOST_KEY:
        raise BadKeys(
            f"key must have {LEAST_KEY} to {MOST_KEY} characters, without spaces and accents"
        )
    secrets = {key}
    if prefix and prefix.lower() == "basic":
        secrets |= _basic(key)
    longest = max(map(len, secrets)) * _LONGEST
    value = f"{prefix} {key}" if prefix else key
    return Key(host, header, value, _pattern(secrets), longest)


def _basic(key: str) -> set[str]:
    """A name and a password, which are only packed in this case."""
    try:
        both = base64.b64decode(key, validate=True).decode("ascii")
    except (binascii.Error, ValueError):
        raise BadKeys("with the prefix Basic, key must be name:password in base64") from None
    name, _, password = both.partition(":")
    # Some sites take the key as the name. Otherwise the name is no secret, and can be a word.
    secret = password if len(password) >= LEAST_KEY else name
    return {part for part in (both, secret) if len(part) >= LEAST_KEY}


def _pattern(secrets: set[str]) -> re.Pattern:
    """Finds them also as they can stand in an address, HTML or JSON."""
    # The longest first, as one can be a part of another.
    ordered = sorted(secrets, key=lambda secret: (-len(secret), secret))
    starts = "".join(re.escape(secret[0]) for secret in ordered)
    # A look at the first character is quick, and leaves out most places.
    any_of = "|".join("".join(map(_character, secret)) for secret in ordered)
    return re.compile(rf"(?=[{starts}%&\\])(?:{any_of})", re.IGNORECASE)


def _character(character: str) -> str:
    code = ord(character)
    forms = [
        re.escape(character),
        f"%(?:25)?{code:02x}",
        f"&#0?{code};",
        f"&#x0?{code:x};",
        rf"\\u00{code:02x}",
        *(f"&{name}" for name, meant in html5.items() if meant == character and name[-1] == ";"),
    ]
    return rf"\\?(?:{'|'.join(forms)})"


# Of one character, in the longest of these forms.
_LONGEST = 1 + max(len(name) + 1 for name, meant in html5.items() if meant.isascii())
