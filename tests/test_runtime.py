import asyncio
import os
import sys
import pytest
from sayagain.runtime import command, seconds


def test_process_timeout_reaps_child(tmp_path):
    pid = tmp_path / "pid"
    code = (
        "import os,time,pathlib;pathlib.Path("
        + repr(str(pid))
        + ").write_text(str(os.getpid()));time.sleep(30)"
    )
    with pytest.raises(TimeoutError):
        asyncio.run(command([sys.executable, "-c", code], timeout=0.3))
    assert pid.is_file()
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid.read_text()), 0)


@pytest.mark.parametrize("value", ["nan", "inf", "0", "-1"])
def test_invalid_deadline_rejected(monkeypatch, value):
    monkeypatch.setenv("TEST_TIMEOUT", value)
    with pytest.raises(ValueError):
        seconds("TEST_TIMEOUT", 1)
