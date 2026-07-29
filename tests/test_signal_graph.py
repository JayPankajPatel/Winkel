import json
from pathlib import Path

import pytest

from sv_graph.load import load_design
from sv_graph.signal_graph import build_signal_graph, to_json

FIXTURES = Path(__file__).parent / "fixtures"
FLOW = FIXTURES / "flow"


@pytest.fixture(scope="module")
def graph():
    return build_signal_graph(load_design(FLOW / "design.f", "flow_top"))


def kind(graph, source, sink):
    return graph.edges[source, sink]["kind"]


def test_continuous_assign_edge_is_tagged_comb_assign(graph):
    assert kind(graph, "flow_top.u_a.din", "flow_top.u_a.scaled") == "comb_assign"


def test_always_comb_edge_is_tagged_comb_always(graph):
    assert kind(graph, "flow_top.u_a.scaled", "flow_top.u_a.alt") == "comb_always"


def test_always_ff_edge_is_tagged_seq_always(graph):
    assert kind(graph, "flow_top.u_a.scaled", "flow_top.u_a.dout") == "seq_always"


def test_branch_condition_reaches_the_assigned_signal(graph):
    # `alt` is assigned inside `if (sel)`, so sel influences it even though it
    # never appears on a right-hand side.
    assert kind(graph, "flow_top.u_a.sel", "flow_top.u_a.alt") == "comb_always"


def test_input_port_connection_flows_from_outer_net_to_inner_port(graph):
    assert kind(graph, "flow_top.src", "flow_top.u_a.din") == "port_connection"


def test_output_port_connection_flows_from_inner_port_to_outer_net(graph):
    assert kind(graph, "flow_top.u_a.dout", "flow_top.mid_a") == "port_connection"


def test_signal_flow_crosses_module_boundaries_end_to_end(graph):
    import networkx as nx

    # src -> u_a.din -> u_a.scaled -> u_a.dout -> mid_a -> u_b.din -> ... -> snk
    assert nx.has_path(graph, "flow_top.src", "flow_top.snk")


def test_independent_assignments_in_one_block_are_not_cross_connected(graph):
    assert graph.has_edge("flow_top.r", "flow_top.p")
    assert graph.has_edge("flow_top.s", "flow_top.q")
    assert not graph.has_edge("flow_top.r", "flow_top.q")
    assert not graph.has_edge("flow_top.s", "flow_top.p")


def test_an_index_on_the_left_hand_side_is_a_read_not_a_sink(graph):
    # `mem[addr] <= src` writes mem and reads addr.
    assert graph.has_edge("flow_top.src", "flow_top.mem")
    assert graph.has_edge("flow_top.addr", "flow_top.mem")
    assert not graph.has_edge("flow_top.src", "flow_top.addr")


def test_both_instances_of_a_duplicated_module_get_their_own_edges(graph):
    # slang shares one analyzed body between instances; the graph must not.
    assert graph.has_edge("flow_top.u_a.din", "flow_top.u_a.scaled")
    assert graph.has_edge("flow_top.u_b.din", "flow_top.u_b.scaled")


def test_clock_is_not_a_data_source_for_the_registers_it_clocks(graph):
    assert not graph.has_edge("flow_top.u_a.clk", "flow_top.u_a.dout")


def test_unconnected_output_port_produces_no_edge(graph):
    assert graph.out_degree("flow_top.u_b.alt") == 0


def test_nodes_record_the_instance_they_belong_to(graph):
    assert graph.nodes["flow_top.u_a.scaled"]["instance"] == "flow_top.u_a"
    assert graph.nodes["flow_top.src"]["instance"] == "flow_top"
    assert graph.nodes["flow_top.u_a.scaled"]["name"] == "scaled"


def test_predecessors_give_the_driver_map(graph):
    assert set(graph.predecessors("flow_top.u_a.alt")) == {
        "flow_top.u_a.sel",
        "flow_top.u_a.scaled",
        "flow_top.u_a.din",
    }


def test_to_json_round_trips_edges_with_their_kind(graph):
    payload = json.loads(to_json(graph))

    edges = {(e["source"], e["target"]): e["kind"] for e in payload["edges"]}
    assert edges[("flow_top.u_a.scaled", "flow_top.u_a.dout")] == "seq_always"
    assert {n["id"] for n in payload["nodes"]} >= {"flow_top.src", "flow_top.snk"}


def test_plain_always_with_a_clock_edge_is_tagged_sequential(graph):
    # Chisel emits `always @(posedge clk)`, never `always_ff`. Classifying by
    # keyword would label every register in such a design combinational.
    assert kind(graph, "flow_top.u_legacy.din", "flow_top.u_legacy.q") == "seq_always"


def test_plain_always_without_a_clock_edge_is_tagged_combinational(graph):
    assert kind(graph, "flow_top.u_legacy.din", "flow_top.u_legacy.c") == "comb_always"


def test_logic_inside_a_generate_block_is_not_missed(graph):
    # These members hang off a GenerateBlockSymbol, not the instance body.
    assert kind(graph, "flow_top.u_gen.din", "flow_top.u_gen.g_blk.inner") == (
        "seq_always"
    )
    assert kind(graph, "flow_top.u_gen.g_blk.inner", "flow_top.u_gen.dout") == (
        "comb_assign"
    )


def test_a_generate_block_signal_is_owned_by_the_enclosing_instance(graph):
    # `g_blk` is a scope but not an instance, so it cannot own a signal -- the
    # GUI joins signals to instances by this attribute and would orphan it.
    assert graph.nodes["flow_top.u_gen.g_blk.inner"]["instance"] == "flow_top.u_gen"
