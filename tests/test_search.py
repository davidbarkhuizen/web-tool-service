import asyncio
import json
from urllib.parse import parse_qs

import pytest

from yoke_web_service.errors import ToolError
from yoke_web_service.search import Searcher


def result(number, **more):
    return {"title": f"T{number}", "url": f"https://{number}.example/", "content": "c"} | more


def engine(name, *categories, enabled=True):
    return {"name": name, "categories": ["general", *categories], "enabled": enabled}


def search(answer, query="a question", status=200, wait=0.0, seconds=5.0, engines=None):
    """What comes of a search, and what the stand-in for SearXNG got. `engines` are those that
    it says it has."""
    asked = []

    async def serve(reader, writer):
        head = (await reader.readuntil(b"\r\n\r\n")).decode()
        if head.startswith("GET /config "):
            body = json.dumps({"engines": engines}).encode() if engines else b"no"
            writer.write(b"HTTP/1.1 200 X\r\nContent-Length: %d\r\n\r\n" % len(body) + body)
            await writer.drain()
            return writer.close()
        length = int(head.lower().split("content-length: ")[1].split("\r\n")[0])
        asked.append((head.splitlines()[0], (await reader.readexactly(length)).decode()))
        await asyncio.sleep(wait)
        body = answer if isinstance(answer, bytes) else json.dumps(answer).encode()
        writer.write(b"HTTP/1.1 %d X\r\nContent-Length: %d\r\n\r\n" % (status, len(body)) + body)
        await writer.drain()
        writer.close()

    async def run():
        async with await asyncio.start_server(serve, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            searcher = Searcher(f"http://127.0.0.1:{port}", seconds)
            assert await searcher.problem() is None or not asked
            return await searcher.search(query)

    return asyncio.run(run()), asked


def fails(*arguments, **named):
    with pytest.raises(ToolError) as error:
        search(*arguments, **named)
    return error.value


def test_results_are_a_list():
    results = [
        result(1, title="One\n2. Two", content=" a\n b ", publishedDate="2026-01-02T00:00:00"),
        result(2, title="", content=None),
        {"title": "no address"},
    ]
    found, asked = search({"results": results, "unresponsive_engines": []}, " what\nis  it? ")
    assert found["text"] == (
        "1. One 2. Two\nhttps://1.example/\n(2026-01-02) a b\n\n2. (no title)\nhttps://2.example/"
    )
    assert len(found["notes"]) == 1
    # The search is not in the address.
    (line, body), *others = [one for one in asked if one[1]]
    assert line == "POST /search HTTP/1.1" and not others
    assert parse_qs(body) == {"q": ["what is it?"], "format": ["json"]}


def test_there_are_at_most_ten_and_they_are_short():
    results = [result(n, title="t" * 900, content="c" * 9000) for n in range(30)]
    text = search({"results": results})[0]["text"]
    assert "10. t" in text and "11. t" not in text
    assert len(text) < 10 * 800


def test_engines_that_failed_are_named():
    failed = [["duckduckgo", "CAPTCHA"], ["brave", "too many\nrequests"], ["odd"]]
    found, _ = search({"results": [result(1)], "unresponsive_engines": failed})
    expected = "these engines did not answer: duckduckgo (CAPTCHA), brave (too many requests)"
    assert found["notes"][1] == expected
    # Nothing found, and nobody answered, are not the same.
    error = fails({"results": [], "unresponsive_engines": failed})
    assert (error.status, error.code) == (502, "search_failed")
    assert error.detail == "duckduckgo (CAPTCHA), brave (too many requests)"
    assert search({"results": []})[0] == {"text": "Nothing was found.", "notes": []}


def test_nothing_found_is_not_the_same_as_nobody_answered():
    failed = [["duckduckgo", "CAPTCHA"], ["brave", "timeout"]]
    nothing = {"results": [], "unresponsive_engines": failed}
    both = [engine("duckduckgo", "web"), engine("brave")]
    # Those that do not search the web, or are off, say nothing about it.
    others = [
        engine("currency", "currency"),
        engine("words", "translate"),
        engine("off", enabled=False),
        {"name": "pictures", "categories": ["images"], "enabled": True},
    ]
    found, _ = search(nothing, engines=[*both, *others, engine("mwmbl"), engine("bing", "web")])
    assert found == {
        "text": "Nothing was found by mwmbl, bing. Other engines did not answer, so there may "
        "be something.",
        "notes": ["these engines did not answer: duckduckgo (CAPTCHA), brave (timeout)"],
    }
    error = fails(nothing, engines=[*both, *others])
    assert error.message == "no search engine answered. Whether there is something is not known"
    # An odd list of engines is no reason to claim either.
    for engines in (None, [1, {"name": 1}, {"name": "x", "categories": 1, "enabled": True}]):
        error = fails(nothing, engines=engines)
        assert error.code == "search_failed"
        assert error.message == (
            "nothing was found, but engines did not answer. Whether there is something is not known"
        )
        assert error.detail == "duckduckgo (CAPTCHA), brave (timeout)"


def test_searxng_that_does_not_work():
    for named, detail in [
        ({"answer": b"no", "status": 403}, "SearXNG does not give JSON. See the README"),
        ({"answer": b"", "status": 500}, "SearXNG answered with status 500"),
        ({"answer": b"<html>"}, "something else than SearXNG is at"),
        ({"answer": b"[]"}, "something else than SearXNG is at"),
        ({"answer": b"x" * 5_000_001}, "SearXNG sent too much"),
    ]:
        error = fails(**named)
        assert (error.status, error.code) == (424, "missing")
        assert error.detail.startswith(detail)
    assert fails({}, wait=5, seconds=0.2).code == "timeout"

    async def nobody():
        searcher = Searcher("http://127.0.0.1:1")
        with pytest.raises(ToolError) as error:
            await searcher.search("a")
        return error.value, await searcher.problem()

    error, problem = asyncio.run(nobody())
    assert (error.code, error.detail) == ("missing", "SearXNG does not run at http://127.0.0.1:1")
    assert problem == "searching does not work: SearXNG does not run at http://127.0.0.1:1"


def test_a_search_must_be_one():
    for query in ("", " \n", "x" * 401):
        assert fails({}, query=query).code == "invalid_request"


def test_searxng_is_on_this_machine():
    for address in [
        "http://example.com", "https://127.0.0.1:1", "http://127.0.0.1:1@example.com",
        "http://127.0.0.1:1/x", "127.0.0.1:1", "http://127.0.0.2:1",
    ]:  # fmt: skip
        with pytest.raises(ValueError):
            Searcher(address)
    Searcher("http://localhost:8888/")
