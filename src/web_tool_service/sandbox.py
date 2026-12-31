"""Runs programs on what strangers have made. They get no network and none of the user's files."""

import asyncio
import contextlib
import os
import shutil

from .errors import ToolError

MEMORY = 1 << 30


class Failed(Exception):
    """The program did not like what it got. The text is what it says."""


class TooMuch(Exception):
    """It wrote more than it may."""


def missing(*programs: str) -> list[str]:
    return [program for program in programs if not shutil.which(program)]


def _system() -> list[str]:
    """The parts of the system that programs need, all read-only."""
    parts = ["--ro-bind", "/usr", "/usr"]
    for name in ("bin", "lib", "lib64"):
        path = f"/{name}"
        if os.path.islink(path):
            parts += ["--symlink", os.readlink(path), path]
        else:
            parts += ["--ro-bind-try", path, path]
    return parts + ["--ro-bind-try", "/etc/fonts", "/etc/fonts"]


class Sandbox:
    """`more` are other arguments for Bubblewrap. Only the tests have some."""

    def __init__(self, more: tuple[str, ...] = ()):
        self._more = more

    async def run(self, *command: str, given: bytes, most: int, seconds: float) -> bytes:
        """What a program writes, which gets `given` as its input."""
        if missing("bwrap", "prlimit"):
            raise self._none("Bubblewrap (bwrap) is not installed")
        whole = [
            "prlimit", f"--as={MEMORY}", "--core=0", f"--cpu={int(seconds) + 5}",
            "bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
            "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "LANG", "C.UTF-8",
            "--setenv", "OMP_THREAD_LIMIT", "2",
            *_system(), "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--chdir", "/tmp",
            *self._more, "--", *command,
        ]  # fmt: skip
        pipe = asyncio.subprocess.PIPE
        process = await asyncio.create_subprocess_exec(
            *whole, stdin=pipe, stdout=pipe, stderr=pipe, start_new_session=True
        )
        work = [
            asyncio.ensure_future(_give(process.stdin, given)),
            asyncio.ensure_future(_take(process.stdout, most)),
            asyncio.ensure_future(_take(process.stderr, 10_000, cut=True)),
        ]
        try:
            async with asyncio.timeout(seconds):
                _, out, errors = await asyncio.gather(*work)
                status = await process.wait()
        finally:
            for part in work:
                part.cancel()
            await asyncio.gather(*work, return_exceptions=True)
            # Also if nobody waits any more. All that it started ends with it.
            if process.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    process.kill()
                # Its end is only noticed once nothing is left in the pipes.
                await asyncio.gather(_empty(process.stdout), _empty(process.stderr))
                await process.wait()
        if status != 0:
            words = errors.decode(errors="replace")
            if words.startswith("bwrap: "):
                raise self._none(words.splitlines()[0][:200])
            raise Failed(words)
        return out

    def _none(self, detail: str) -> ToolError:
        message = "files cannot be read now, as there is no sandbox. Go on without them"
        return ToolError(503, "no_sandbox", message, detail)


async def _give(stream: asyncio.StreamWriter, given: bytes) -> None:
    # A program may stop reading early.
    with contextlib.suppress(BrokenPipeError, ConnectionResetError):
        stream.write(given)
        await stream.drain()
    with contextlib.suppress(BrokenPipeError, ConnectionResetError):
        stream.close()
        await stream.wait_closed()


async def _take(stream: asyncio.StreamReader, most: int, cut: bool = False) -> bytes:
    taken = bytearray()
    while piece := await stream.read(1 << 16):
        if len(taken) + len(piece) <= most:
            taken += piece
        elif not cut:
            raise TooMuch
    return bytes(taken)


async def _empty(stream: asyncio.StreamReader) -> None:
    while await stream.read(1 << 16):
        pass
