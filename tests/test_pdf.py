import asyncio
import os
import shutil
import time

import pytest
from pdfs import WHITE, pdf, scan, stand_in

from web_tool_service import pdf as module
from web_tool_service.errors import ToolError
from web_tool_service.pdf import Reader
from web_tool_service.sandbox import Failed, Sandbox, TooMuch

LONG = b"A line that is long enough"
# It says how large the picture was that it got.
SIZES = "head -c 200 | head -2 | tail -1; cat > /dev/null"


def read(body, *arguments, more=(), tool="read_pdf", **named):
    reader = Reader(Sandbox(more))
    return asyncio.run(reader.read(tool, "a.pdf", body, *arguments, **named))


def fails(body, *arguments, **named):
    with pytest.raises(ToolError) as error:
        read(body, *arguments, **named)
    return error.value


def test_text_is_read_page_by_page():
    body = pdf(LONG + b"\nand more", LONG + b" too")
    text, notes = read(body)
    assert text.splitlines()[0] == "[page 1 of 2: text of the file]"
    assert "A line that is long enough\n" in text and "and more" in text
    assert "[page 2 of 2: text of the file]" in text and "enough too" in text
    assert notes == []
    text, notes = read(body, 2)
    assert text.startswith("[page 2 of 2") and "page 1" not in text and notes == []
    text, notes = read(body, 1, 1, tool="fetch_url")
    assert "page 2" not in text
    assert notes == []


def test_a_picture_is_read_by_ocr(tmp_path, monkeypatch):
    more = stand_in(tmp_path / "bin", monkeypatch, SIZES)
    text, notes = read(pdf(LONG, WHITE), more=more)
    pages = text.split("\n\n")
    assert pages[0].startswith("[page 1 of 2: text of the file]")
    head = "[page 2 of 2: read by OCR from a picture. Names and numbers may be wrong]"
    # 300 points for an inch.
    assert text.endswith(f"{head}\n2550 3300\n") and notes == []
    # If the text is nonsense.
    text, _ = read(pdf(LONG), ocr=True, more=more)
    assert text.count("read by OCR") == 1 and "A line" not in text


def test_ocr_of_many_pages_is_done_in_parts(tmp_path, monkeypatch):
    more = stand_in(tmp_path / "bin", monkeypatch, "cat > /dev/null; echo read")
    body = pdf(*[WHITE] * 6, LONG)
    text, notes = read(body, more=more)
    assert text.count("read by OCR") == 5 and "page 6" not in text
    assert notes == ["pages 1-5 of 7. Call read_pdf again with first_page 6 for more"]
    text, notes = read(body, 6, more=more)
    assert text.startswith("[page 6 of 7: read by OCR") and "[page 7 of 7: text" in text
    assert notes == []


def test_a_huge_page_gets_a_smaller_picture(tmp_path, monkeypatch):
    more = stand_in(tmp_path / "bin", monkeypatch, SIZES)
    text, _ = read(pdf(WHITE, size=(5000, 5000)), more=more)
    width, height = map(int, text.splitlines()[1].split())
    assert 30_000_000 < width * height <= module.PIXELS
    text, _ = read(pdf(WHITE, size=(14_000, 14_000)), more=more)
    assert "[page 1 of 1: a picture, or empty. It cannot be read: it is too large]" in text


def test_without_ocr_the_other_pages_are_read(monkeypatch):
    monkeypatch.setattr(module, "missing", lambda *names: [n for n in names if n == "tesseract"])
    text, notes = read(pdf(LONG, WHITE))
    assert "A line that is long enough" in text
    assert "[page 2 of 2: a picture, or empty. It cannot be read: OCR is not installed]" in text
    assert Reader.problems() == ["scanned PDF files cannot be read: tesseract-ocr is not installed"]


@pytest.mark.parametrize(
    "script, why",
    [
        ("cat > /dev/null; echo 'Failed loading language xyz' >&2; exit 1", "the language eng"),
        ("exit 1", "a program failed"),
        ("sleep 60", "it takes too long"),
        ("yes", "it is too large"),
    ],
)
def test_ocr_that_fails_is_no_end(tmp_path, monkeypatch, script, why):
    monkeypatch.setattr(module, "OCR_SECONDS", 1)
    monkeypatch.setattr(module, "MOST_CHARACTERS", 100_000)
    more = stand_in(tmp_path / "bin", monkeypatch, script)
    text, _ = read(pdf(LONG, WHITE), more=more)
    assert "A line that is long enough" in text and f"It cannot be read: {why}" in text


def test_what_is_no_good_pdf():
    good = pdf(LONG)
    for body, message in [
        (b"hello", "a.pdf is not a PDF"),
        (b"%PDF-1.4\nnothing", "a.pdf is damaged"),
        (pdf(), "a.pdf is damaged"),
    ]:
        error = fails(body)
        assert (error.code, error.message) == ("bad_pdf", message)
    assert fails(good, 2).message == "a.pdf has only 1 page"
    assert fails(pdf(LONG, LONG), 9).message == "a.pdf has only 2 pages"


@pytest.mark.skipif(not shutil.which("gs"), reason="needs Ghostscript")
def test_a_password(tmp_path):
    (tmp_path / "a.pdf").write_bytes(pdf(LONG))
    options = ["-sOwnerPassword=x", "-sUserPassword=y", "-dEncryptionR=3", "-dKeyLength=128"]
    command = ["gs", "-q", "-dBATCH", "-dNOPAUSE", "-sDEVICE=pdfwrite", *options]
    os.spawnvp(os.P_WAIT, "gs", [*command, f"-sOutputFile={tmp_path}/b.pdf", f"{tmp_path}/a.pdf"])
    error = fails((tmp_path / "b.pdf").read_bytes())
    assert (error.code, error.message) == ("bad_pdf", "a.pdf needs a password")


def test_too_much_text_comes_in_parts(monkeypatch):
    monkeypatch.setattr(module, "MOST_CHARACTERS", 200)
    text, notes = read(pdf(*[LONG * 2] * 20))
    assert text.startswith("[page 1 of 20") and len(text) <= 200
    done = text.count("[page ")
    again = f"Call read_pdf again with first_page {done + 1} for more"
    assert notes == [f"pages 1-{done} of 20. {again}"]
    _, notes = read(pdf(b"\n".join([LONG] * 20)))
    assert notes == ["page 1 was cut off after 200 characters"]


@pytest.mark.skipif(not shutil.which("tesseract"), reason="needs Tesseract")
def test_a_real_scan():
    text, _ = read(pdf(scan(b"Invoice number 4711\nfrom December")))
    assert "Invoice number 4711" in text and "from December" in text


# ---- the sandbox ----


def run(*command, given=b"", most=100_000, seconds=5.0, more=()):
    sandbox = Sandbox(more)
    return asyncio.run(sandbox.run(*command, given=given, most=most, seconds=seconds))


def test_a_program_sees_nothing_of_the_user(tmp_path):
    assert run("cat", given=b"\0text") == b"\0text"
    home = os.path.expanduser("~")
    for path in (home, "/home", "/etc/passwd", str(tmp_path), "/run", "/var"):
        with pytest.raises(Failed):
            run("ls", path)
    assert set(run("sh", "-c", "env").decode().split()) >= {"LANG=C.UTF-8"}
    assert b"HOME" not in run("sh", "-c", "env")
    # Not even this machine can be reached.
    assert run("sh", "-c", "cat /proc/net/dev").count(b"\n") == 3
    with pytest.raises(Failed):
        run("touch", "/usr/x")
    # It sees no other programs.
    assert int(run("sh", "-c", "ls -d /proc/[0-9]* | wc -l")) <= 5


def test_a_program_has_limits():
    begin = time.monotonic()
    with pytest.raises(TimeoutError):
        run("sleep", "60", seconds=0.3)
    with pytest.raises(TooMuch):
        run("yes")
    with pytest.raises(Failed):
        run("python3", "-c", "x = bytearray(2 << 30)")
    assert time.monotonic() - begin < 5
    # A program that does not read all of a large file.
    assert run("true", given=b"x" * 5_000_000) == b""


def test_nothing_goes_on_if_nobody_waits():
    async def stopped():
        work = asyncio.ensure_future(Sandbox().run("sleep", "4711", given=b"", most=10, seconds=60))
        await asyncio.sleep(0.3)
        work.cancel()
        await asyncio.gather(work, return_exceptions=True)
        await asyncio.sleep(0.2)

    asyncio.run(stopped())
    lines = []
    for process in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{process}/cmdline", "rb") as file:
                lines.append(file.read())
        except OSError:
            continue
    assert not any(b"sleep\x004711" in line for line in lines)


def test_without_a_sandbox_nothing_is_read(monkeypatch, tmp_path):
    broken = stand_in(tmp_path / "bin", monkeypatch, "echo 'bwrap: no' >&2; exit 1", "bwrap")
    error = fails(pdf(LONG), more=broken)
    assert (error.status, error.code, error.detail) == (503, "no_sandbox", "bwrap: no")
    monkeypatch.setattr("web_tool_service.sandbox.missing", lambda *names: ["bwrap"])
    assert fails(pdf(LONG)).code == "no_sandbox"
