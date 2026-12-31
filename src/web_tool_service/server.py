"""The interface over HTTP, and who may use it."""

import asyncio
import hmac
import json
import logging
import re
import time

from starlette.applications import Starlette
from starlette.requests import ClientDisconnect, Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from .errors import ToolError
from .pdf import MOST_BYTES
from .tools import Tools, takes_files

MOST_REQUEST = 1_000_000
# In base64, 3 bytes become 4.
MOST_FILE_REQUEST = MOST_BYTES // 3 * 4 + MOST_REQUEST

EMAIL = r"(?=.{3,254}$)[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+"

log = logging.getLogger("web_tool_service")


class Access:
    """Goes before everything else, so that a stranger learns nothing, not even which paths
    there are."""

    def __init__(self, app, secret: str, port: int):
        self._app = app
        self._secret = f"Bearer {secret}".encode()
        self._hosts = {f"127.0.0.1:{port}".encode(), f"localhost:{port}".encode()}

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self._app(scope, receive, send)
        if scope["type"] != "http":
            return None
        headers = scope["headers"]
        given = {name: [v for n, v in headers if n == name] for name, _ in headers}
        hosts = given.get(b"host", [])
        secrets = given.get(b"authorization", [])
        error = None
        # Web pages, also with a name that was made to lead here.
        if b"origin" in given or len(hosts) != 1 or hosts[0].lower() not in self._hosts:
            error = ToolError(403, "forbidden_origin", "this server is not for web pages")
        elif len(secrets) != 1 or not hmac.compare_digest(secrets[0], self._secret):
            error = ToolError(401, "unauthorized", "the secret is missing or wrong")
        if error:
            return await _answer(error)(scope, receive, send)
        return await self._app(scope, receive, send)


def _answer(error: ToolError) -> JSONResponse:
    return JSONResponse(error.as_json(), error.status)


async def _body(request: Request, most: int) -> dict:
    body = bytearray()
    async for piece in request.stream():
        body += piece
        if len(body) > most:
            raise ToolError(413, "too_large", f"a request can have {most} bytes")
    try:
        value = json.loads(body)
    except (ValueError, RecursionError):
        value = None
    if not isinstance(value, dict) or not {"arguments"} <= set(value) <= {"arguments", "email"}:
        message = "the body must be a JSON object with arguments, and perhaps email"
        raise ToolError(400, "invalid_request", message)
    email = value.get("email")
    # It becomes part of a header.
    if email is not None and not (isinstance(email, str) and re.fullmatch(EMAIL, email)):
        raise ToolError(400, "invalid_request", "email must be an address for mail")
    return value


async def _unless_gone(request: Request, work):
    """Stops the work if the client does not wait for it any more."""

    async def gone():
        while (await request.receive())["type"] != "http.disconnect":
            pass

    tasks = [asyncio.ensure_future(work), asyncio.ensure_future(gone())]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        if not tasks[0].done():
            raise ClientDisconnect
        return tasks[0].result()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def make_app(secret: str, port: int, tools: Tools) -> Access:
    async def info(request: Request) -> JSONResponse:
        return JSONResponse(await tools.info())

    async def call(request: Request) -> JSONResponse:
        name = request.path_params["tool"]
        begin = time.monotonic()
        try:
            body = await _body(request, MOST_FILE_REQUEST if takes_files(name) else MOST_REQUEST)
            result = await _unless_gone(
                request, tools.call(name, body["arguments"], body.get("email"))
            )
            answer, code = JSONResponse(result), "ok"
        except ToolError as error:
            answer, code = _answer(error), error.code
        except ClientDisconnect:
            answer, code = JSONResponse(None, 499), "stopped"
        except Exception as error:
            # What it says can have an address or a page in it, so only its place is logged.
            place = error.__traceback__
            while place and place.tb_next:
                place = place.tb_next
            where = f"{place.tb_frame.f_code.co_filename}:{place.tb_lineno}" if place else "?"
            log.error("%s at %s", type(error).__name__, where)
            answer, code = _answer(ToolError(500, "internal", "the tool failed")), "internal"
        # Only names that are known: another could be anything.
        shown = name if code != "no_such_tool" else "?"
        log.info("%s: %s, %.1f s", shown, code, time.monotonic() - begin)
        return answer

    async def nothing(request: Request, _) -> JSONResponse:
        return _answer(ToolError(404, "not_found", "there is nothing here"))

    async def wrong_method(request: Request, _) -> JSONResponse:
        return _answer(ToolError(405, "wrong_method", "not with this method"))

    routes = [
        Route("/v1/info", info, methods=["GET"]),
        Route("/v1/tools/{tool}", call, methods=["POST"]),
    ]
    app = Starlette(routes=routes, exception_handlers={404: nothing, 405: wrong_method})
    app.router.redirect_slashes = False
    return Access(app, secret, port)
