"""The rules that every tool server has, against the service as it is started."""

import http.client
import json
import os
import signal
import subprocess
import sys
import time
from urllib.parse import urlsplit

import pytest


class Running:
    def __init__(self, runtime):
        self.folder = runtime / "tool-servers"
        self.file = self.folder / "web-tool-service.json"
        self.process = subprocess.Popen(
            [sys.executable, "-m", "web_tool_service", "--port", "0"],
            env={**os.environ, "XDG_RUNTIME_DIR": str(runtime)},
            stderr=subprocess.PIPE,
            text=True,
        )
        for _ in range(200):
            if self.file.exists():
                break
            time.sleep(0.05)
        self.known = json.loads(self.file.read_text())
        self.port = urlsplit(self.known["address"]).port

    def ask(self, method, path, body=None, raw=None, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"Authorization": f"Bearer {self.known['secret']}"} | headers
        headers = {name: value for name, value in headers.items() if value is not None}
        data = raw if raw is not None else body and json.dumps(body)
        connection.request(method, path, data, headers)
        answer = connection.getresponse()
        return answer.status, json.loads(answer.read())

    def call(self, arguments, tool="fetch_url"):
        return self.ask("POST", f"/v1/tools/{tool}", {"arguments": arguments})

    def end(self):
        self.process.send_signal(signal.SIGTERM)
        return self.process.communicate(timeout=10)[1]


@pytest.fixture(scope="module")
def running(tmp_path_factory):
    server = Running(tmp_path_factory.mktemp("runtime"))
    yield server
    if server.process.poll() is None:
        server.end()


def test_clients_find_the_service(running):
    assert running.known["interface"] == 1
    assert running.known["name"] == "web-tool-service"
    assert len(bytes.fromhex(running.known["secret"])) == 32
    assert running.file.stat().st_mode & 0o777 == 0o600
    assert running.folder.stat().st_mode & 0o777 == 0o700
    assert [path.name for path in running.folder.iterdir()] == [running.file.name]


def test_it_listens_only_on_this_machine(running):
    lines = [line.split() for line in open("/proc/net/tcp").readlines()[1:]]
    port = f"{running.port:04X}"
    found = [line[1] for line in lines if line[1].endswith(":" + port) and line[3] == "0A"]
    assert found == ["0100007F:" + port]


@pytest.mark.parametrize("path", ["/v1/info", "/v1/tools/fetch_url", "/nothing"])
def test_who_may_use_it(running, path):
    for headers, status, code in [
        ({"Authorization": None}, 401, "unauthorized"),
        ({"Authorization": "Bearer x"}, 401, "unauthorized"),
        ({"Authorization": running.known["secret"]}, 401, "unauthorized"),
        ({"Origin": "https://example.com"}, 403, "forbidden_origin"),
        ({"Origin": "null", "Authorization": None}, 403, "forbidden_origin"),
        ({"Host": f"evil.test:{running.port}"}, 403, "forbidden_origin"),
        ({"Host": "127.0.0.1"}, 403, "forbidden_origin"),
    ]:
        found = running.ask("GET", path, **headers)
        assert (found[0], found[1]["error"]["code"]) == (status, code), headers
    assert running.ask("GET", "/v1/info", Host=f"localhost:{running.port}")[0] == 200


def test_it_says_what_it_has(running):
    status, info = running.ask("GET", "/v1/info")
    assert status == 200 and info["interface"] == 1
    boxes = {box["name"] for box in info["boxes"]}
    assert all(len(box["purpose"]) <= 200 for box in info["boxes"])
    for tool in info["tools"]:
        assert tool["box"] in boxes and len(tool["name"]) <= 40
        assert len(tool["description"]) <= 1000 and tool["description"].isprintable()
        assert 0 < tool["seconds"] <= 600
        assert tool["uses"]["returns"] in ("stranger", "public", "private")
        assert not ("files" in tool["uses"] and "sends_to" in tool["uses"])
        properties = tool["parameters"]["properties"]
        assert "first_character" not in properties
        assert all(p["description"] and p["type"] for p in properties.values())
        assert set(tool["parameters"]["required"]) <= set(properties)


def test_wrong_requests_are_explained(running):
    path = "/v1/tools/fetch_url"
    for found, status, code in [
        (running.call({}), 400, "invalid_request"),
        (running.call({"url": 1}), 400, "invalid_request"),
        (running.call({"url": "https://a.test/", "x": 1}), 400, "invalid_request"),
        (running.call([]), 400, "invalid_request"),
        (running.ask("POST", path, raw=b"{no"), 400, "invalid_request"),
        (running.ask("POST", path, raw=b"[" * 100_000), 400, "invalid_request"),
        (running.ask("POST", path, {"arguments": {}, "more": 1}), 400, "invalid_request"),
        (
            running.ask("POST", path, {"arguments": {}, "email": "a@b\r\nX: y"}),
            400,
            "invalid_request",
        ),
        (running.ask("POST", path, {"arguments": {}, "email": "a@b.c)"}), 400, "invalid_request"),
        (running.ask("POST", path, {"arguments": {}, "email": 1}), 400, "invalid_request"),
        (running.ask("POST", path, raw=b"x" * 1_000_001), 413, "too_large"),
        (running.call({}, "nothing"), 404, "no_such_tool"),
        (running.ask("GET", "/nothing"), 404, "not_found"),
        (running.ask("GET", path), 405, "wrong_method"),
        (running.call({"url": "ftp://x/"}), 422, "bad_url"),
        (running.call({"url": f"{running.known['address']}/v1/info"}), 422, "not_public"),
    ]:
        assert (found[0], found[1]["error"]["code"]) == (status, code)
        assert found[1]["error"]["message"]


def test_the_end_leaves_nothing(tmp_path):
    server = Running(tmp_path)
    server.call({"url": "http://127.0.0.1/hidden-words"})
    server.call({}, "strange-words")
    for path, code in [
        ("hidden-folder/hidden-file.pdf", "bad_pdf"),
        ("hidden-folder/hidden-file\ud800", "bad_pdf"),
        ("hidden-folder/", "invalid_request"),
    ]:
        answer = server.call({"path": {"path": path, "base64": "aGk="}}, "read_pdf")[1]
        assert answer["error"]["code"] == code
        assert "hidden-folder" not in answer["error"]["message"]
    log = server.end()
    assert "fetch_url: not_public" in log and "read_pdf: bad_pdf" in log
    # Neither addresses, paths nor names by a stranger, nor the secret.
    hidden = ("hidden-words", "strange-words", "hidden-folder", "hidden-file")
    for word in (*hidden, server.known["secret"]):
        assert word not in log
    assert list(server.folder.iterdir()) == []


def test_a_second_one_does_not_replace_the_first(running):
    second = subprocess.run(
        [sys.executable, "-m", "web_tool_service", "--port", str(running.port)],
        env={**os.environ, "XDG_RUNTIME_DIR": str(running.folder.parent)},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert second.returncode == 1 and "cannot use port" in second.stderr
    assert json.loads(running.file.read_text()) == running.known


def test_a_folder_that_others_can_use_is_refused(tmp_path):
    (tmp_path / "tool-servers").mkdir()
    (tmp_path / "tool-servers").chmod(0o777)
    found = subprocess.run(
        [sys.executable, "-m", "web_tool_service", "--port", "0"],
        env={**os.environ, "XDG_RUNTIME_DIR": str(tmp_path)},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert found.returncode == 1 and "others can use" in found.stderr
