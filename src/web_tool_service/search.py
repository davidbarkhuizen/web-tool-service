"""Searches by SearXNG, a program of its own on the same machine, which asks public engines."""

import json
from urllib.parse import urlencode, urlsplit

import httpcore

from .errors import ToolError

ADDRESS = "http://127.0.0.1:8888"

RESULTS = 10
MOST_QUERY = 400
MOST_BYTES = 5_000_000
SECONDS = 25
CONFIG_SECONDS = 3

# In characters.
TITLE, SUMMARY = 200, 500

DID_NOT = "these engines did not answer: "


def check_address(address: str) -> str:
    """Searches must not go to a stranger by a slip in a setting."""
    parts = urlsplit(address)
    near = parts.hostname in ("127.0.0.1", "localhost")
    if parts.scheme != "http" or not near or parts.path.strip("/") or parts.query or "@" in address:
        raise ValueError(f"must be on this machine, such as {ADDRESS}")
    return address.rstrip("/")


def _line(text: object, most: int) -> str:
    """In one line, so that a result cannot look like two."""
    text = " ".join(text.split()) if isinstance(text, str) else ""
    return text if len(text) <= most else text[:most].rstrip() + " …"


class Searcher:
    def __init__(self, address: str = ADDRESS, seconds: float = SECONDS):
        self._address = check_address(address)
        self._seconds = seconds

    def _missing(self, detail: str) -> ToolError:
        return ToolError(424, "missing", "searching does not work now. Go on without it", detail)

    async def problem(self) -> str | None:
        """Why searches would fail, if that is known already."""
        parts = urlsplit(self._address)
        try:
            backend = httpcore.AnyIOBackend()
            stream = await backend.connect_tcp(parts.hostname, parts.port or 80, timeout=1)
            await stream.aclose()
        except (httpcore.ConnectError, httpcore.ConnectTimeout):
            return f"searching does not work: SearXNG does not run at {self._address}"
        return None

    async def search(self, query: str) -> dict:
        query = " ".join(query.split())
        if not query:
            raise ToolError(400, "invalid_request", "query is missing")
        if len(query) > MOST_QUERY:
            message = f"query can have at most {MOST_QUERY} characters"
            raise ToolError(400, "invalid_request", message)
        found = await self._ask(query)
        silent = [
            (engine[0], f"{_line(engine[0], 40)} ({_line(engine[1], 60)})")
            for engine in found.get("unresponsive_engines") or []
            if isinstance(engine, list) and len(engine) > 1
        ]
        failed = ", ".join(shown for _, shown in silent)
        results = [r for r in found.get("results") or [] if isinstance(r, dict) and r.get("url")]
        if failed and not results:
            return await self._nothing([name for name, _ in silent], failed)
        entries = []
        for number, result in enumerate(results[:RESULTS], 1):
            lines = [f"{number}. {_line(result.get('title'), TITLE) or '(no title)'}"]
            lines.append(_line(result["url"], 1_000))
            summary = _line(result.get("content"), SUMMARY)
            date = _line(result.get("publishedDate"), 10).removesuffix(" …")
            lines += [f"({date}) {summary}" if date else summary] if summary or date else []
            entries.append("\n".join(lines))
        notes = ["these are summaries by search engines. Fetch a page to check what it says"]
        if failed:
            notes.append(_line(DID_NOT + failed, 250))
        if not entries:
            return {"text": "Nothing was found.", "notes": []}
        return {"text": "\n\n".join(entries), "notes": notes}

    async def _nothing(self, silent: list, failed: str) -> dict:
        """An empty list of results says "nothing was found" only for engines that answered."""
        engines = await self._engines()
        answered = [name for name in engines if name not in silent]
        if answered:
            names = _line(", ".join(answered), 250)
            rest = "Other engines did not answer, so there may be something."
            text = f"Nothing was found by {names}. {rest}"
            return {"text": text, "notes": [_line(DID_NOT + failed, 250)]}
        begin = "no search engine answered"
        if not engines:
            begin = "nothing was found, but engines did not answer"
        message = f"{begin}. Whether there is something is not known"
        raise ToolError(502, "search_failed", message, _line(failed, 250))

    async def _engines(self) -> list[str]:
        """Those that are asked for each search. An answer does not say which ones they were."""
        try:
            engines = (await self._request("GET", "/config", CONFIG_SECONDS)).get("engines")
        except ToolError:
            return []
        # Others are asked only if the words fit, such as those for currencies.
        return [
            engine["name"]
            for engine in (engines if isinstance(engines, list) else [])
            if isinstance(engine, dict)
            and isinstance(engine.get("name"), str)
            and engine.get("enabled") is True
            and isinstance(engine.get("categories"), list)
            and "general" in engine["categories"]
            and all(category in ("general", "web") for category in engine["categories"])
        ]

    async def _ask(self, query: str) -> dict:
        # Not in the address, which a log could have.
        body = urlencode({"q": query, "format": "json"}).encode()
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        }
        return await self._request("POST", "/search", self._seconds, headers, body)

    async def _request(
        self, method: str, path: str, seconds: float, headers=None, body=None
    ) -> dict:
        limit = dict.fromkeys(("connect", "read", "write", "pool"), seconds)
        try:
            async with httpcore.AsyncConnectionPool() as pool:
                url = self._address + path
                answer = pool.stream(
                    method, url, headers=headers, content=body, extensions={"timeout": limit}
                )
                async with answer as answer:
                    if answer.status == 403:
                        raise self._missing("SearXNG does not give JSON. See the README")
                    if answer.status != 200:
                        raise self._missing(f"SearXNG answered with status {answer.status}")
                    text = bytearray()
                    async for piece in answer.aiter_stream():
                        text += piece
                        if len(text) > MOST_BYTES:
                            raise self._missing("SearXNG sent too much")
        except (httpcore.TimeoutException, TimeoutError):
            raise ToolError(504, "timeout", "no answer in time") from None
        except (httpcore.NetworkError, httpcore.ProtocolError):
            detail = f"SearXNG does not run at {self._address}"
            raise self._missing(detail) from None
        try:
            found = json.loads(text)
        except (ValueError, RecursionError):
            found = None
        if not isinstance(found, dict):
            raise self._missing(f"something else than SearXNG is at {self._address}")
        return found
