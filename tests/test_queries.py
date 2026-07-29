from pathlib import Path

import pytest

from sv_graph.load import load_design
from sv_graph.queries import (
    UnknownSignalError,
    annotate_path,
    driver_cone,
    drivers_of,
    path_between,
    reaches,
    root_drivers,
)
from sv_graph.signal_graph import build_signal_graph

FIXTURES = Path(__file__).parent / "fixtures"
FLOW = FIXTURES / "flow"


@pytest.fixture(scope="module")
def graph():
    return build_signal_graph(load_design(FLOW / "design.f", "flow_top"))


def test_drivers_of_returns_immediate_drivers_with_their_edge_kind(graph):
    assert drivers_of(graph, "flow_top.u_a.dout") == [
        ("flow_top.u_a.scaled", "seq_always")
    ]


def test_drivers_of_is_sorted_for_stable_display(graph):
    assert drivers_of(graph, "flow_top.u_a.alt") == [
        ("flow_top.u_a.din", "comb_always"),
        ("flow_top.u_a.scaled", "comb_always"),
        ("flow_top.u_a.sel", "comb_always"),
    ]


def test_driver_cone_is_transitive_and_crosses_module_boundaries(graph):
    cone = driver_cone(graph, "flow_top.snk")

    # snk <- u_b.dout <- u_b.scaled <- u_b.din <- mid_a <- u_a.dout <- ... <- src
    assert "flow_top.src" in cone
    assert "flow_top.u_a.scaled" in cone
    assert "flow_top.mid_a" in cone


def test_driver_cone_respects_max_depth(graph):
    assert driver_cone(graph, "flow_top.snk", max_depth=1) == ["flow_top.u_b.dout"]

    shallow = driver_cone(graph, "flow_top.snk", max_depth=2)
    assert shallow == ["flow_top.u_b.dout", "flow_top.u_b.scaled"]


def test_driver_cone_excludes_the_signal_unless_it_feeds_back(graph):
    assert "flow_top.snk" not in driver_cone(graph, "flow_top.snk")
    # `count <= count + 1` makes count its own driver.
    assert "flow_top.count" in driver_cone(graph, "flow_top.count")


def test_driver_cone_terminates_on_a_feedback_loop(graph):
    assert driver_cone(graph, "flow_top.count") == ["flow_top.count"]


def test_root_drivers_are_the_undriven_sources_of_the_cone(graph):
    assert "flow_top.src" in root_drivers(graph, "flow_top.snk")
    # Ports of the top are undriven from inside the design.
    assert "flow_top.u_a.scaled" not in root_drivers(graph, "flow_top.snk")


def test_a_signal_in_a_closed_feedback_loop_has_no_root_driver(graph):
    # Every signal in the cone is itself driven, so there is no root. This is
    # correct, not a lookup failure.
    assert root_drivers(graph, "flow_top.count") == []


def test_reaches_follows_signal_flow_direction(graph):
    assert reaches(graph, "flow_top.src", "flow_top.snk")
    assert not reaches(graph, "flow_top.snk", "flow_top.src")


def test_path_between_returns_the_signals_in_flow_order(graph):
    path = path_between(graph, "flow_top.src", "flow_top.u_a.dout")

    assert path[0] == "flow_top.src"
    assert path[-1] == "flow_top.u_a.dout"
    assert path == [
        "flow_top.src",
        "flow_top.u_a.din",
        "flow_top.u_a.scaled",
        "flow_top.u_a.dout",
    ]


def test_path_between_returns_none_when_no_path_exists(graph):
    assert path_between(graph, "flow_top.snk", "flow_top.src") is None


def test_annotate_path_pairs_each_signal_with_the_kind_of_its_next_hop(graph):
    path = path_between(graph, "flow_top.src", "flow_top.u_a.dout")

    assert annotate_path(graph, path) == [
        ("flow_top.src", "port_connection"),
        ("flow_top.u_a.din", "comb_assign"),
        ("flow_top.u_a.scaled", "seq_always"),
        ("flow_top.u_a.dout", None),
    ]


@pytest.mark.parametrize(
    "call",
    [
        lambda g: drivers_of(g, "flow_top.nope"),
        lambda g: driver_cone(g, "flow_top.nope"),
        lambda g: root_drivers(g, "flow_top.nope"),
        lambda g: reaches(g, "flow_top.nope", "flow_top.snk"),
        lambda g: reaches(g, "flow_top.src", "flow_top.nope"),
        lambda g: path_between(g, "flow_top.nope", "flow_top.snk"),
    ],
)
def test_an_unknown_signal_raises_a_named_error(graph, call):
    with pytest.raises(UnknownSignalError) as excinfo:
        call(graph)

    assert "flow_top.nope" in str(excinfo.value)
