"""The top-level ``dlns`` command dispatches to each step's own main()."""

import subprocess
import sys

import pytest

from dlns import cli


def test_no_step_prints_usage_and_fails(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main([]) == 2
    assert "usage: dlns <step>" in capsys.readouterr().out


def test_help_lists_every_step(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["--help"]) == 0
    out = capsys.readouterr().out
    assert all(step in out for step in cli.STEPS)


def test_unknown_step(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["deploy"]) == 2
    assert "unknown step 'deploy'" in capsys.readouterr().err


@pytest.mark.parametrize("step", list(cli.STEPS))
def test_each_step_has_a_main(step: str) -> None:
    """Every step's --help runs through the dispatcher (argparse exits 0)."""
    with pytest.raises(SystemExit) as exited:
        cli.main([step, "--help"])
    assert exited.value.code == 0


def test_offline_steps_do_not_load_the_http_client() -> None:
    code = (
        "import sys; from dlns import cli\n"
        "for step in ('build', 'export'):\n"
        "    try: cli.main([step, '--help'])\n"
        "    except SystemExit: pass\n"
        "sys.exit('httpx' in sys.modules)"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0
