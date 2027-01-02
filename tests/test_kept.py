import asyncio

import pytest
from pdfs import pdf
from test_net import Site, answer, here, names

from yoke_web_service import pdf as pdf_module
from yoke_web_service.errors import ToolError
from yoke_web_service.kept import Kept, note
from yoke_web_service.net import End, Fetcher, Page
from yoke_web_service.pdf import Reader
from yoke_web_service.tools import Tools

FIRST, SECOND = b"The first page of this file", b"The second page of this file"
FILE = answer(pdf(FIRST, SECOND), Content_Type="application/pdf")
CHANGED = answer(pdf(FIRST, b"What is new on this page"), Content_Type="application/pdf")
NOTE = note(0)


def page(size=1) -> Page:
    return Page("", "application/pdf", None, b"x" * size, size, End.WHOLE)


def run(work, answers, kept=None, reader=None):
    """`work` gets the site, a function that calls the tool for a path, and what is kept."""

    async def inside():
        store = Kept() if kept is None else kept
        async with Site(answers) as site:
            fetcher = Fetcher(names(a_test="127.0.0.1", b_test="127.0.0.1"), here)
            tools = Tools(fetcher, reader=reader, kept=store)

            async def fetch(path="/", email=None, host="a.test", **arguments):
                url = f"http://{host}:{site.port}{path}"
                return await tools.call("fetch_url", {"url": url, **arguments}, email)

            return await work(site, fetch, store)

    return asyncio.run(inside())


def test_reading_on_does_not_fetch_again():
    async def work(site, fetch, _):
        first = await fetch("/#part")
        second = await fetch("/", first_page=2)
        assert first["notes"] == []
        assert "The second page" in second["text"] and "The first page" not in second["text"]
        assert second["notes"] == [NOTE]
        assert second["source"] == first["source"]
        found = await fetch("/", first_page=2, find=["second"], raw=True)
        assert found["text"].startswith('"second": 1 place')
        assert found["notes"][-1] == NOTE
        assert len(site.requests) == 1

    run(work, {"/": FILE})


@pytest.mark.parametrize("arguments", [{}, {"find": ["page"]}])
def test_a_kept_file_also_says_how_to_read_on(monkeypatch, arguments):
    monkeypatch.setattr(pdf_module, "MOST_CHARACTERS", 100)

    async def work(site, fetch, _):
        for first_page in (1, 2):
            result = await fetch(first_page=first_page, **arguments)
            again = f"Call fetch_url again with first_page {first_page + 1} for more"
            assert result["more"] == again
        assert result["notes"][-1] == NOTE and len(site.requests) == 1
        assert "more" not in await fetch(first_page=3, **arguments)

    run(work, {"/": answer(pdf(FIRST, SECOND, FIRST), Content_Type="application/pdf")})


def test_the_first_page_is_always_fetched():
    async def work(site, fetch, _):
        await fetch()
        site.answers["/"] = CHANGED
        # As it was, until somebody begins anew.
        assert "The second page" in (await fetch(first_page=2))["text"]
        assert (await fetch(first_page=1))["notes"] == []
        assert "What is new" in (await fetch(first_page=2))["text"]
        await fetch()
        assert len(site.requests) == 3

    run(work, {"/": FILE})


def test_a_file_that_is_not_kept_is_fetched():
    async def work(site, fetch, _):
        assert (await fetch(first_page=2))["notes"] == []
        assert (await fetch(first_page=2))["notes"] == [NOTE]
        assert len(site.requests) == 1

    run(work, {"/": FILE})


def test_files_are_forgotten_without_another_call():
    async def work(site, fetch, kept):
        await fetch()
        assert len(kept) == 1
        await asyncio.sleep(0.5)
        assert len(kept) == 0
        assert (await fetch(first_page=2))["notes"] == []
        assert len(site.requests) == 2

    run(work, {"/": FILE}, Kept(seconds=0.3))


def test_use_begins_the_time_anew():
    async def inside():
        kept = Kept(seconds=0.5)
        kept.put(("a", None), page())
        for _ in range(4):
            await asyncio.sleep(0.2)
            assert kept.get(("a", None))
        await asyncio.sleep(0.8)
        assert len(kept) == 0

    asyncio.run(inside())


def test_what_was_not_used_for_longest_goes_first():
    async def inside():
        kept = Kept(most=100)
        for name in "abc":
            kept.put((name, None), page(30))
        kept.get(("a", None))
        kept.put(("d", None), page(50))
        assert [bool(kept.get((name, None))) for name in "abcd"] == [True, False, False, True]
        # In place of the older one, and not beside it.
        kept.put(("d", None), page(70))
        assert len(kept) == 2

    asyncio.run(inside())


@pytest.mark.parametrize(
    "header", ["Cache-Control: No-Store", "Cache-Control: private\r\ncache-control: x, no-store"]
)
def test_what_a_site_does_not_want_kept_is_not(header):
    strict = FILE.replace(b"\r\n\r\n", b"\r\n" + header.encode() + b"\r\n\r\n", 1)

    async def work(site, fetch, kept):
        await fetch()
        site.answers["/"] = strict
        await fetch()
        assert len(kept) == 0
        assert (await fetch(first_page=2))["notes"] == []
        assert len(site.requests) == 3

    run(work, {"/": FILE})


def test_other_values_do_not_matter():
    async def work(site, fetch, kept):
        await fetch()
        assert len(kept) == 1

    other = answer(pdf(FIRST, SECOND), Cache_Control="private, no-cache, max-age=0")
    run(work, {"/": other})


@pytest.mark.parametrize("arguments", [{}, {"find": ["word"]}])
def test_a_page_takes_the_place_of_a_file_and_a_failure_does_not(arguments):
    async def work(site, fetch, kept):
        await fetch()
        site.answers["/"] = answer(status="500 Oh")
        with pytest.raises(ToolError):
            await fetch(**arguments)
        assert (await fetch(first_page=2))["notes"] == [NOTE]
        site.answers["/"] = answer(b"a word", Content_Type="text/plain")
        await fetch(**arguments)
        assert len(kept) == 0

    run(work, {"/": FILE})


def test_what_cannot_be_read_is_not_kept():
    async def work(site, fetch, kept):
        for path in ("/damaged", "/short"):
            with pytest.raises(ToolError):
                await fetch(path, first_page=9)
        assert len(kept) == 0

    run(work, {"/damaged": answer(b"%PDF-1.4 nothing"), "/short": FILE})


def test_each_email_address_has_files_of_its_own():
    async def work(site, fetch, _):
        for email in ("a@example.com", None, "b@example.com"):
            assert (await fetch(email=email, first_page=2))["notes"] == []
        assert (await fetch(email="a@example.com", first_page=2))["notes"] == [NOTE]
        assert len(site.requests) == 3

    run(work, {"/": FILE})


def test_a_redirect_says_nothing_about_where_it_leads():
    async def work(site, fetch, _):
        site.answers["/old"] = answer(status="302 Found", Location=f"http://b.test:{site.port}/")
        await fetch("/old")
        second = await fetch("/old", first_page=2)
        assert second["source"] == f"http://b.test:{site.port}/"
        assert second["notes"] == [NOTE]
        # Asked for itself, it is another address.
        assert (await fetch("/", host="b.test", first_page=2))["notes"] == []
        assert len(site.requests) == 3

    run(work, {"/": FILE})


def test_a_call_that_is_stopped_keeps_nothing():
    class Slow(Reader):
        """Waits before it reads, until the test lets it go on."""

        def __init__(self):
            super().__init__()
            self.begun, self.go_on = asyncio.Semaphore(0), asyncio.Event()

        async def pages(self, *arguments):
            self.begun.release()
            await self.go_on.wait()
            return await super().pages(*arguments)

    reader = Slow()

    async def work(site, fetch, kept):
        stopped, other = [asyncio.ensure_future(fetch()) for _ in range(2)]
        for _ in range(2):
            await reader.begun.acquire()
        stopped.cancel()
        with pytest.raises(asyncio.CancelledError):
            await stopped
        assert len(kept) == 0
        reader.go_on.set()
        assert "The first page" in (await other)["text"]
        assert len(kept) == 1 and len(site.requests) == 2

    run(work, {"/": FILE}, reader=reader)


def test_the_age_is_said():
    ago = {0: "less than a minute", 59.9: "less than a minute", 60: "1 minute", 179: "2 minutes"}
    for seconds, words in ago.items():
        assert note(seconds).startswith(f"from the file as it was fetched {words} ago. Call ")
