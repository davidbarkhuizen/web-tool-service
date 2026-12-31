import asyncio
import ipaddress
import json

import httpcore
import pytest
from test_net import Site, answer, here, names

from web_tool_service.net import Fetcher
from web_tool_service.server import make_app
from web_tool_service.tools import Tools


def test_a_page_is_fetched_and_read():
    async def run():
        page = answer(b"<title>T</title><p>Hello", Content_Type="text/html; charset=utf-8")
        async with Site({"/": page}) as site:
            tools = Tools(Fetcher(names(a_test="127.0.0.1"), here))
            url = f"http://a.test:{site.port}/"
            return url, await tools.call("fetch_url", {"url": url + "#x"})

    url, result = asyncio.run(run())
    assert result == {"text": "Title: T\n\nHello\n", "source": url, "notes": []}


@pytest.mark.parametrize("leaves", [True, False])
def test_the_work_stops_if_nobody_waits(leaves):
    async def run():
        stopped = asyncio.Event()

        class Slow(Tools):
            async def call(self, name, arguments, email):
                try:
                    await asyncio.sleep(0.2)
                    return {"text": "done"}
                except asyncio.CancelledError:
                    stopped.set()
                    raise

        body = json.dumps({"arguments": {}}).encode()
        messages = [{"type": "http.request", "body": body, "more_body": False}]

        async def receive():
            if messages:
                return messages.pop()
            await asyncio.sleep(0.05 if leaves else 60)
            return {"type": "http.disconnect"}

        sent = []

        async def send(message):
            sent.append(message)

        scope = {
            "type": "http", "method": "POST", "path": "/v1/tools/x", "raw_path": b"/v1/tools/x",
            "query_string": b"", "root_path": "", "scheme": "http", "http_version": "1.1",
            "headers": [(b"host", b"localhost:1"), (b"authorization", b"Bearer s")],
        }  # fmt: skip
        await make_app("s", 1, Slow())(scope, receive, send)
        return stopped.is_set(), sent[0]["status"]

    assert asyncio.run(run()) == ((True, 499) if leaves else (False, 200))


def test_the_checks_are_used_by_the_library():
    # If httpcore ever connected in another way, the check would be passed by.
    async def run():
        asked = []

        def allow(address):
            asked.append(address)
            return False

        fetcher = Fetcher(allow=allow)
        with pytest.raises(Exception, match="not_public"):
            await fetcher.fetch("http://127.0.0.1:9/")
        return asked

    assert asyncio.run(run()) == [ipaddress.ip_address("127.0.0.1")]
    assert httpcore.AsyncNetworkBackend.connect_tcp
