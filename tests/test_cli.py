import json
from pathlib import Path

from sv_graph.cli import main

FIXTURES = Path(__file__).parent / "fixtures"
SIMPLE = FIXTURES / "simple"


def test_reports_the_elaborated_top_on_success(capsys):
    exit_code = main(["--filelist", str(SIMPLE / "design.f"), "--top", "chip_top"])

    assert exit_code == 0
    assert "chip_top" in capsys.readouterr().out


def test_writes_the_module_graph_as_json(tmp_path, capsys):
    out = tmp_path / "graph.json"

    exit_code = main(
        ["--filelist", str(SIMPLE / "design.f"), "--top", "chip_top", "--out", str(out)]
    )
    capsys.readouterr()

    assert exit_code == 0
    payload = json.loads(out.read_text())
    assert {n["id"] for n in payload["nodes"]} == {
        "chip_top",
        "chip_top.u_alu",
        "chip_top.u_regfile",
        "chip_top.u_monitor",
    }


def test_writes_the_module_graph_as_dot(tmp_path, capsys):
    out = tmp_path / "graph.dot"

    exit_code = main(
        ["--filelist", str(SIMPLE / "design.f"), "--top", "chip_top", "--dot", str(out)]
    )
    capsys.readouterr()

    assert exit_code == 0
    assert '"chip_top.u_alu" -- "chip_top.u_regfile"' in out.read_text()


def test_writes_the_signal_graph_as_json(tmp_path, capsys):
    out = tmp_path / "signals.json"

    exit_code = main(
        [
            "--filelist",
            str(SIMPLE / "design.f"),
            "--top",
            "chip_top",
            "--signals",
            str(out),
        ]
    )
    capsys.readouterr()

    assert exit_code == 0
    payload = json.loads(out.read_text())
    edges = {(e["source"], e["target"]): e["kind"] for e in payload["edges"]}
    assert edges[("chip_top.u_regfile.din", "chip_top.u_regfile.dout")] == "seq_always"


def test_reports_load_failure_on_stderr_without_a_traceback(capsys):
    exit_code = main(["--filelist", str(SIMPLE / "design.f"), "--top", "chip_topp"])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "chip_topp" in captured.err
    assert "Traceback" not in captured.err
