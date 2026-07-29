import json
from pathlib import Path

import pytest

from sv_graph.load import load_design
from sv_graph.module_graph import build_module_graph, to_dot, to_json

FIXTURES = Path(__file__).parent / "fixtures"
SIMPLE = FIXTURES / "simple"
HIER = FIXTURES / "hier"


@pytest.fixture(scope="module")
def hier_graph():
    return build_module_graph(load_design(HIER / "design.f", "hier_top"))


@pytest.fixture(scope="module")
def simple_graph():
    return build_module_graph(load_design(SIMPLE / "design.f", "chip_top"))


def signals(graph, a, b):
    return graph.edges[a, b]["signals"]


def test_nodes_are_every_instance_keyed_by_hierarchical_path(hier_graph):
    assert set(hier_graph.nodes) == {
        "hier_top",
        "hier_top.u_mid",
        "hier_top.u_mid.u_leaf_a",
        "hier_top.u_mid.u_leaf_b",
        "hier_top.u_mid_b",
        "hier_top.u_mid_b.u_leaf_a",
        "hier_top.u_mid_b.u_leaf_b",
        "hier_top.g_lane.u_gen_leaf",
        "hier_top.g_arr[0].u_arr",
        "hier_top.g_arr[1].u_arr",
    }


def test_nodes_carry_their_module_definition_name(hier_graph):
    assert hier_graph.nodes["hier_top.u_mid"]["definition"] == "mid"
    assert hier_graph.nodes["hier_top.g_arr[0].u_arr"]["definition"] == "leaf"


def test_nodes_carry_a_parent_pointer_for_hierarchical_navigation(hier_graph):
    assert hier_graph.nodes["hier_top"]["parent"] is None
    assert hier_graph.nodes["hier_top.u_mid"]["parent"] == "hier_top"
    assert hier_graph.nodes["hier_top.u_mid.u_leaf_a"]["parent"] == "hier_top.u_mid"


def test_generate_block_segments_are_skipped_when_resolving_the_parent(hier_graph):
    # `g_arr[0]` is a path segment but not an instance, so the parent of the
    # array element is the top, not the generate block.
    assert hier_graph.nodes["hier_top.g_arr[0].u_arr"]["parent"] == "hier_top"
    assert hier_graph.nodes["hier_top.g_lane.u_gen_leaf"]["parent"] == "hier_top"


def test_a_name_prefix_is_not_mistaken_for_a_parent(hier_graph):
    # "hier_top.u_mid" is a string prefix of "hier_top.u_mid_b" but is not its
    # parent.
    assert hier_graph.nodes["hier_top.u_mid_b"]["parent"] == "hier_top"


def test_siblings_sharing_a_net_are_linked_with_the_signal_names(simple_graph):
    assert signals(simple_graph, "chip_top.u_alu", "chip_top.u_regfile") == [
        "alu_result"
    ]


def test_instances_with_no_shared_net_are_still_nodes(simple_graph):
    # chip_top itself is instantiated by nothing, so it has no port connections.
    assert "chip_top" in simple_graph.nodes
    assert simple_graph.degree["chip_top"] == 0


def test_same_net_name_in_different_scopes_is_not_merged(hier_graph):
    # `bus` exists in both hier_top and mid. u_leaf_a lives inside mid and must
    # not be linked to the generate-block instance that shares the *outer* bus.
    assert signals(hier_graph, "hier_top.u_mid.u_leaf_a", "hier_top.u_mid.u_leaf_b") == [
        "bus",
        "clk",
    ]
    assert not hier_graph.has_edge(
        "hier_top.u_mid.u_leaf_a", "hier_top.g_lane.u_gen_leaf"
    )


def test_two_instances_of_one_module_do_not_share_their_internal_nets(hier_graph):
    # u_mid and u_mid_b are both `mid`, each with its own `bus`. Linking their
    # children would fabricate a connection across instance boundaries.
    assert not hier_graph.has_edge(
        "hier_top.u_mid.u_leaf_a", "hier_top.u_mid_b.u_leaf_b"
    )
    assert not hier_graph.has_edge(
        "hier_top.u_mid.u_leaf_b", "hier_top.u_mid_b.u_leaf_a"
    )
    # Their own internal nets still link each instance's children normally.
    assert "bus" in signals(
        hier_graph, "hier_top.u_mid_b.u_leaf_a", "hier_top.u_mid_b.u_leaf_b"
    )


def test_generate_block_instance_is_linked_to_its_module_level_sibling(hier_graph):
    assert signals(hier_graph, "hier_top.u_mid", "hier_top.g_lane.u_gen_leaf") == [
        "bus",
        "clk",
    ]


def test_instance_array_elements_are_separate_nodes_and_linked(hier_graph):
    assert signals(
        hier_graph, "hier_top.g_arr[0].u_arr", "hier_top.g_arr[1].u_arr"
    ) == ["arr_out", "bus", "clk"]


def test_unconnected_ports_are_skipped(hier_graph):
    # Every leaf leaves `spare` unconnected; it must not appear as a shared net.
    for _, _, data in hier_graph.edges(data=True):
        assert "spare" not in data["signals"]


def test_parameters_referenced_by_two_instances_are_not_shared_nets(hier_graph):
    # Both array elements connect `.din(bus + SEL)`, so they share a reference
    # to the parameter SEL. Sharing a constant is not connectivity.
    for _, _, data in hier_graph.edges(data=True):
        assert "SEL" not in data["signals"]
        assert "i" not in data["signals"]  # the array's genvar


def test_to_dot_quotes_node_identifiers(hier_graph):
    dot = to_dot(hier_graph)

    assert dot.startswith("graph ")
    assert '"hier_top.g_arr[0].u_arr"' in dot
    assert '"hier_top.u_mid.u_leaf_a" -- "hier_top.u_mid.u_leaf_b"' in dot


def test_to_json_round_trips_nodes_and_edge_signals(simple_graph):
    payload = json.loads(to_json(simple_graph))

    definitions = {n["id"]: n["definition"] for n in payload["nodes"]}
    assert definitions["chip_top.u_alu"] == "alu"

    edges = {
        frozenset((e["source"], e["target"])): e["signals"] for e in payload["edges"]
    }
    assert edges[frozenset(("chip_top.u_alu", "chip_top.u_regfile"))] == ["alu_result"]
