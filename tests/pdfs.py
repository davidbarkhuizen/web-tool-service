"""PDF files made for the tests, and a stand-in for Tesseract."""

import subprocess
import zlib


def pdf(*pages: bytes | tuple[int, int, bytes], size=(612, 792), more=b"") -> bytes:
    """Each page is text, or a picture in grey: width, height and pixels."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b""]
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    kids = []
    box = b"/MediaBox [0 0 %d %d]" % size
    for page in pages:
        number = len(objects) + 1
        kids.append(b"%d 0 R" % number)
        if isinstance(page, bytes):
            lines = b" T* ".join(b"(%s) Tj" % line for line in page.split(b"\n"))
            drawing = b"BT /F 24 Tf 28 TL 72 700 Td " + lines + b" ET"
            resources, extra = b"/Font << /F 3 0 R >>", []
        else:
            width, height, pixels = page
            drawing = b"q %d 0 0 %d 0 0 cm /I Do Q" % size
            resources = b"/XObject << /I %d 0 R >>" % (number + 2)
            packed = zlib.compress(pixels)
            head = b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /BitsPerComponent 8 "
            head = head % (width, height) + b"/ColorSpace /DeviceGray /Filter /FlateDecode "
            extra = [head + b"/Length %d >> stream\n%s\nendstream" % (len(packed), packed)]
        objects.append(
            b"<< /Type /Page /Parent 2 0 R %s /Contents %d 0 R /Resources << %s >> >>"
            % (box, number + 1, resources)
        )
        objects.append(b"<< /Length %d >> stream\n%s\nendstream" % (len(drawing), drawing))
        objects += extra
    objects[1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(kids), len(kids))
    body, places = b"%PDF-1.4\n", []
    for number, content in enumerate(objects, 1):
        places.append(len(body))
        body += b"%d 0 obj %s endobj\n" % (number, content)
    table = b"".join(b"%010d 00000 n \n" % place for place in places)
    start = len(body)
    count = len(objects) + 1
    body += b"xref\n0 %d\n0000000000 65535 f \n%s" % (count, table)
    return body + b"trailer << /Size %d /Root 1 0 R %s >>\nstartxref\n%d\n%%%%EOF" % (
        count, more, start,
    )  # fmt: skip


WHITE = (10, 10, b"\xff" * 100)


def scan(text: bytes) -> tuple[int, int, bytes]:
    """A picture of a page with this text."""
    command = ["pdftoppm", "-r", "150", "-gray", "-"]
    picture = subprocess.run(command, input=pdf(text), capture_output=True, check=True).stdout
    _, size, _, pixels = picture.split(b"\n", 3)
    width, height = map(int, size.split())
    return width, height, pixels


def stand_in(folder, monkeypatch, script: str, name="tesseract") -> tuple[str, ...]:
    """Arguments for the sandbox, in which a program is this script."""
    folder.mkdir(exist_ok=True)
    program = folder / name
    program.write_text(f"#!/bin/sh\n{script}\n")
    program.chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}:/usr/bin:/bin")
    return ("--ro-bind", str(folder), "/stand", "--setenv", "PATH", "/stand:/usr/bin:/bin")
