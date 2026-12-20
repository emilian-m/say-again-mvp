"""Deadlines and cancellable child processes; cancellation reaps the process group."""

import asyncio
import math
import os
import signal
import time
from contextvars import ContextVar

deadline: ContextVar[float | None] = ContextVar("deadline", default=None)


def seconds(name: str, default: float) -> float:
    value = float(os.environ.get(name, default))
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be a finite positive number")
    return value


def remaining(default: float = 60) -> float:
    end = deadline.get()
    return max(0.001, min(default, end - time.monotonic())) if end else default


async def reap(process: asyncio.subprocess.Process):
    if process.returncode is None:
        try:
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
        except ProcessLookupError:
            pass
    await asyncio.wait_for(process.wait(), 5)


async def command(args: list[str], data: bytes = b"", timeout: float = 30) -> bytes:
    process = await asyncio.create_subprocess_exec(
        *args,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        start_new_session=os.name == "posix",
    )
    try:
        out, err = await asyncio.wait_for(process.communicate(data), remaining(timeout))
        if process.returncode:
            raise RuntimeError(f"{args[0]} failed: {err.decode(errors='replace')[-2000:]}")
        return out
    finally:
        await reap(process)
