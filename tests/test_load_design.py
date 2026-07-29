from pathlib import Path

import pytest

from sv_graph.load import (
    DesignLoadError,
    ElaborationError,
    FilelistError,
    TopModuleError,
    load_design,
)

FIXTURES = Path(__file__).parent / "fixtures"
SIMPLE = FIXTURES / "simple"
BROKEN = FIXTURES / "broken"
WARNED = FIXTURES / "warned"
UNITS = FIXTURES / "units"


def top_instance_names(compilation):
    return [inst.name for inst in compilation.getRoot().topInstances]


def child_instance_names(compilation):
    top = compilation.getRoot().topInstances[0]
    return [m.name for m in top.body if m.kind.name == "Instance"]


def test_loads_design_and_pins_requested_top():
    compilation = load_design(SIMPLE / "design.f", "chip_top")

    assert top_instance_names(compilation) == ["chip_top"]


def test_resolves_source_paths_relative_to_the_filelist_directory(tmp_path, monkeypatch):
    # CWD is somewhere unrelated; the filelist's own directory is what counts.
    monkeypatch.chdir(tmp_path)

    compilation = load_design(SIMPLE / "design.f", "chip_top")

    assert top_instance_names(compilation) == ["chip_top"]


def test_applies_incdir_from_filelist_so_includes_resolve():
    # `DATA_W` comes from include/defs.svh, reachable only via +incdir+.
    compilation = load_design(SIMPLE / "design.f", "chip_top")
    top = compilation.getRoot().topInstances[0]

    result = top.body.find("result")
    assert result.type.bitWidth == 8


def test_applies_defines_from_filelist():
    with_define = load_design(SIMPLE / "design.f", "chip_top")
    without_define = load_design(SIMPLE / "no_monitor.f", "chip_top")

    assert "u_monitor" in child_instance_names(with_define)
    assert "u_monitor" not in child_instance_names(without_define)


def test_unknown_top_raises_with_candidate_list():
    with pytest.raises(TopModuleError) as excinfo:
        load_design(SIMPLE / "design.f", "chip_topp")

    message = str(excinfo.value)
    assert "chip_topp" in message
    assert "chip_top" in message
    assert "alu" in message


def test_filelist_pinning_its_own_top_is_reported_as_a_conflict():
    # with_top.f adds `--top alu`, so slang elaborates alu alongside chip_top.
    # Silently continuing would hand later stages a root with a second,
    # unrequested top hanging off it.
    with pytest.raises(TopModuleError) as excinfo:
        load_design(SIMPLE / "with_top.f", "chip_top")

    message = str(excinfo.value)
    assert "alu" in message
    # The requested top *is* valid here; the message must not claim otherwise.
    assert "not a valid top-level module" not in message


def test_missing_filelist_raises_filelist_error(tmp_path):
    with pytest.raises(FilelistError):
        load_design(tmp_path / "nope.f", "chip_top")


def test_missing_source_file_raises_filelist_error():
    with pytest.raises(FilelistError):
        load_design(SIMPLE / "missing_file.f", "chip_top")


def test_elaboration_errors_are_raised_not_silently_ignored():
    with pytest.raises(ElaborationError) as excinfo:
        load_design(BROKEN / "design.f", "bad_top")

    assert "undeclared_sig" in str(excinfo.value)


def test_warnings_do_not_prevent_loading():
    # warned/design.f turns on -Wwidth-trunc, and the source truncates a width.
    compilation = load_design(WARNED / "design.f", "warn_top")

    assert top_instance_names(compilation) == ["warn_top"]


def test_filelist_werror_promotes_a_warning_to_a_load_failure():
    # Identical source; only the filelist's -Werror differs. Proves the error
    # gate reads slang's own severity mapping rather than a private default.
    with pytest.raises(ElaborationError) as excinfo:
        load_design(WARNED / "werror.f", "warn_top")

    assert "width" in str(excinfo.value)


def test_nested_filelist_include_is_followed():
    compilation = load_design(SIMPLE / "nested.f", "chip_top")

    assert "u_monitor" in child_instance_names(compilation)


def test_each_source_is_its_own_compilation_unit_by_default():
    # rtl/defines.sv sets UNIT_W with a bare `define; rtl/unit_top.sv uses it.
    # Matching slang's default, that does NOT carry across files -- the
    # "defines.sv listed first" filelist idiom needs --single-unit.
    with pytest.raises(ElaborationError) as excinfo:
        load_design(UNITS / "design.f", "unit_top")

    assert "UNIT_W" in str(excinfo.value)


def test_single_unit_in_the_filelist_lets_bare_defines_carry_across_files():
    compilation = load_design(UNITS / "single_unit.f", "unit_top")
    top = compilation.getRoot().topInstances[0]

    assert top.body.find("o").type.bitWidth == 5


def test_error_types_share_a_common_base():
    for error in (FilelistError, TopModuleError, ElaborationError):
        assert issubclass(error, DesignLoadError)
