from pathlib import Path

from sv_graph.cli import main

FIXTURES = Path(__file__).parent / "fixtures"
SIMPLE = FIXTURES / "simple"


def test_reports_the_elaborated_top_on_success(capsys):
    exit_code = main(["--filelist", str(SIMPLE / "design.f"), "--top", "chip_top"])

    assert exit_code == 0
    assert "chip_top" in capsys.readouterr().out


def test_reports_load_failure_on_stderr_without_a_traceback(capsys):
    exit_code = main(["--filelist", str(SIMPLE / "design.f"), "--top", "chip_topp"])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "chip_topp" in captured.err
    assert "Traceback" not in captured.err
