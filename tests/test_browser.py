from pathlib import Path

import pytest

from sv_graph.browser import DesignBrowser
from sv_graph.queries import UnknownSignalError

FIXTURES = Path(__file__).parent / "fixtures"
FLOW = FIXTURES / "flow"
HIER = FIXTURES / "hier"


@pytest.fixture(scope="module")
def browser():
    return DesignBrowser.from_design(FLOW / "design.f", "flow_top")


@pytest.fixture(scope="module")
def hier_browser():
    return DesignBrowser.from_design(HIER / "design.f", "hier_top")


def test_root_is_the_single_top_instance(browser):
    assert browser.root() == "flow_top"


def test_children_of_lists_child_instances_sorted(browser):
    assert browser.children_of("flow_top") == [
        "flow_top.u_a",
        "flow_top.u_b",
        "flow_top.u_gen",
        "flow_top.u_legacy",
    ]


def test_children_of_a_leaf_instance_is_empty(browser):
    assert browser.children_of("flow_top.u_a") == []


def test_children_skip_generate_scopes(hier_browser):
    # g_arr[0] is a path segment, not a navigable instance.
    assert "hier_top.g_arr[0].u_arr" in hier_browser.children_of("hier_top")


def test_signals_of_lists_only_that_instances_signals(browser):
    signals = browser.signals_of("flow_top.u_a")

    assert "flow_top.u_a.scaled" in signals
    assert "flow_top.src" not in signals
    assert signals == sorted(signals)


def test_signals_of_includes_signals_declared_in_generate_blocks(browser):
    assert "flow_top.u_gen.g_blk.inner" in browser.signals_of("flow_top.u_gen")


def test_every_signal_is_owned_by_some_navigable_instance(browser):
    owned = {s for path in browser.all_instances() for s in browser.signals_of(path)}

    assert owned == set(browser.signal_graph.nodes)


def test_driver_rows_give_one_hop_back_with_kinds(browser):
    assert browser.driver_rows("flow_top.u_a.dout") == [
        ("flow_top.u_a.scaled", "seq_always")
    ]


def test_path_rows_annotate_each_hop(browser):
    rows = browser.path_rows("flow_top.src", "flow_top.u_a.dout")

    assert rows[0] == ("flow_top.src", "port_connection")
    assert rows[-1] == ("flow_top.u_a.dout", None)


def test_path_rows_is_none_when_unreachable(browser):
    assert browser.path_rows("flow_top.snk", "flow_top.src") is None


def test_summary_reports_cone_scale_without_dumping_it(browser):
    summary = browser.summary("flow_top.snk")

    assert summary["drivers"] == 1
    assert summary["cone"] > 1
    assert summary["roots"] >= 1


def test_summary_of_a_feedback_signal_reports_no_roots(browser):
    assert browser.summary("flow_top.count")["roots"] == 0


def test_unknown_signal_still_raises(browser):
    with pytest.raises(UnknownSignalError):
        browser.driver_rows("flow_top.nope")


def test_unknown_instance_raises_a_named_error(browser):
    with pytest.raises(KeyError) as excinfo:
        browser.children_of("flow_top.nope")

    assert "flow_top.nope" in str(excinfo.value)
