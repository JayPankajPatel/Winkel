"""Stage 2: signal-level driver graph.

Nodes are signals keyed by hierarchical path; a directed edge runs from a
driver to what it drives, so the graph reads in the direction signals actually
flow. ``graph.predecessors(sink)`` is the driver map, and successors are the
fanout -- one structure, so the two views cannot drift apart.

Every edge carries a ``kind`` tag:

``comb_assign``
    a continuous ``assign``
``comb_always``
    ``always_comb`` / ``always`` / ``always_latch``
``seq_always``
    ``always_ff``
``port_connection``
    crossing an instance boundary

Combinational-only filtering (Stage 3 and beyond) is then just dropping the
``seq_always`` edges.

Analysis walks the AST per instance rather than going through
``pyslang.analysis.AnalysisManager``. The manager analyses a module's
*canonical* body once, so for a module instantiated twice it reports results
only for the first instance -- every other instance's logic would silently go
missing, and any results reached via ``canonicalBody`` carry the first
instance's hierarchical paths. Walking each instance's own body keeps paths
instance-correct.
"""

from __future__ import annotations

import json

import networkx as nx
import pyslang

from sv_graph.hierarchy import enclosing_instance

__all__ = ["build_signal_graph", "to_json"]

# Only real signals are nodes; parameters, genvars, and localparams are
# constants, not connectivity.
_SIGNAL_KINDS = frozenset({"Variable", "Net"})
_VALUE_EXPRESSIONS = frozenset({"NamedValue", "HierarchicalValue"})

# always_latch is grouped with the combinational blocks: it is level-sensitive,
# so it does not break a timing path the way a flop does. Plain `always` is
# deliberately absent -- it is classified by its timing control instead, see
# `_procedure_tag`.
_PROCEDURE_TAGS = {
    "AlwaysFF": "seq_always",
    "AlwaysComb": "comb_always",
    "AlwaysLatch": "comb_always",
}

_EDGES = frozenset({"PosEdge", "NegEdge", "BothEdges"})

# Expression kinds whose *value* operand is still the thing being assigned,
# with any index or selector counting as a read instead.
_LVALUE_WRAPPERS = {
    "ElementSelect": "value",
    "RangeSelect": "value",
    "MemberAccess": "value",
}


def build_signal_graph(compilation: pyslang.ast.Compilation) -> nx.DiGraph:
    """Build the signal-level driver graph for an elaborated design.

    Args:
        compilation: An elaborated design, as returned by ``load_design``.

    Returns:
        A directed graph, edges pointing from driver to driven. Nodes carry
        ``name`` and ``instance``; edges carry ``kind``.
    """
    graph = nx.DiGraph()
    instances = _walk_instances(compilation)
    graph.graph["instance_paths"] = {i.hierarchicalPath for i in instances}

    for instance in instances:
        for member in _logic_members(instance.body):
            member_kind = member.kind.name
            if member_kind == "ContinuousAssign":
                _add_assignment(graph, member.assignment, "comb_assign")
            elif member_kind == "ProceduralBlock":
                tag = _procedure_tag(member)
                # `initial`/`final` blocks are testbench-time behaviour, not
                # steady-state connectivity, so they contribute no edges.
                if tag is not None:
                    _walk_statement(graph, member.body, tag, ())
        _add_port_connections(graph, instance)

    return graph


def _logic_members(scope) -> list:
    """Yield the assigns and procedural blocks in a scope, generates included.

    Members inside a ``generate`` block hang off a ``GenerateBlockSymbol``
    rather than the instance body, so iterating the body alone silently drops
    every bit of logic they contain. Nested instances are skipped -- they are
    visited in their own right, and descending into them here would attribute
    their logic to the parent.
    """
    members: list = []
    pending = [scope]
    while pending:
        for member in pending.pop():
            kind = member.kind.name
            if kind in ("ContinuousAssign", "ProceduralBlock"):
                members.append(member)
            elif kind.startswith("GenerateBlock"):
                pending.append(member)
    return members


def _procedure_tag(block) -> str | None:
    """Classify a procedural block, or None if it contributes no edges.

    A plain ``always`` cannot be judged by its keyword: it is sequential when
    its event control is edge-triggered (``always @(posedge clk)``) and
    combinational when it is not (``always @(*)``). This matters more than it
    looks -- Chisel/firtool emits every register as a plain ``always @(posedge
    clock)`` and never uses ``always_ff``, so keyword-based tagging labels an
    entire generated SoC combinational.
    """
    kind = block.procedureKind.name
    if kind in _PROCEDURE_TAGS:
        return _PROCEDURE_TAGS[kind]
    if kind != "Always":
        # initial/final and friends are start-up behaviour, not connectivity.
        return None
    return "seq_always" if _is_edge_triggered(block.body) else "comb_always"


def _is_edge_triggered(statement) -> bool:
    if statement is None or statement.kind.name != "Timed":
        return False

    timing = statement.timing
    events = timing.events if timing.kind.name == "EventList" else [timing]
    return any(
        getattr(event, "edge", None) is not None and event.edge.name in _EDGES
        for event in events
    )


def _walk_instances(compilation: pyslang.ast.Compilation) -> list:
    instances: list = []

    def collect(node) -> None:
        kind = getattr(node, "kind", None)
        if kind is not None and kind.name == "Instance":
            instances.append(node)

    for top in compilation.getRoot().topInstances:
        top.visit(collect)
    return instances


def _walk_statement(graph: nx.DiGraph, statement, tag: str, conditions: tuple) -> None:
    """Walk a procedural statement, tracking the conditions guarding it.

    Conditions are carried down so that ``if (sel) y = a;`` records that ``sel``
    drives ``y``: a signal that decides *whether* an assignment happens is as
    much a driver as one on the right-hand side.

    Each assignment is handled individually rather than crossing a block's
    whole read set with its whole driver set -- that shortcut would turn
    ``a <= x; b <= y;`` into four edges, inventing ``x -> b`` and ``y -> a``.
    """
    if statement is None:
        return

    kind = statement.kind.name

    if kind == "Timed":
        # `.timing` holds the clock/sensitivity list, which is control, not
        # data flow, so only the guarded statement is walked.
        _walk_statement(graph, statement.stmt, tag, conditions)
    elif kind == "Block":
        _walk_statement(graph, statement.body, tag, conditions)
    elif kind == "List":
        for child in statement.list:
            _walk_statement(graph, child, tag, conditions)
    elif kind == "Conditional":
        guarded = conditions + tuple(
            symbol
            for condition in statement.conditions
            for symbol in _read_symbols(condition.expr)
        )
        _walk_statement(graph, statement.ifTrue, tag, guarded)
        _walk_statement(graph, statement.ifFalse, tag, guarded)
    elif kind == "Case":
        guarded = conditions + tuple(_read_symbols(statement.expr))
        for item in statement.items:
            guarded_item = guarded + tuple(
                symbol
                for expression in item.expressions
                for symbol in _read_symbols(expression)
            )
            _walk_statement(graph, item.stmt, tag, guarded_item)
        _walk_statement(graph, statement.defaultCase, tag, guarded)
    elif kind == "ExpressionStatement":
        expression = statement.expr
        if expression.kind.name == "Assignment":
            _add_assignment(graph, expression, tag, conditions)
    else:
        # Loops and any construct not special-cased above: recurse into nested
        # assignments so their edges are still found. Conditions from the
        # construct itself are not tracked, so this can under-report a
        # dependency, but it never invents one.
        for child in _nested_assignments(statement):
            _add_assignment(graph, child, tag, conditions)


def _nested_assignments(statement) -> list:
    found: list = []

    def collect(node) -> None:
        kind = getattr(node, "kind", None)
        if kind is not None and kind.name == "Assignment":
            found.append(node)

    statement.visit(collect)
    return found


def _add_assignment(
    graph: nx.DiGraph, assignment, tag: str, conditions: tuple = ()
) -> None:
    targets, index_reads = _split_lvalue(assignment.left)
    sources = set(_read_symbols(assignment.right)) | set(index_reads) | set(conditions)

    for target in targets:
        _add_node(graph, target)
        for source in sources:
            _add_node(graph, source)
            graph.add_edge(_path(source), _path(target), kind=tag)


def _split_lvalue(expression) -> tuple[list, list]:
    """Split an assignment target into the signals written and the ones read.

    In ``mem[addr] <= data``, ``mem`` is written but ``addr`` is only read to
    pick the element. Treating everything on the left as a sink would make
    ``addr`` look driven by ``data``.
    """
    targets: list = []
    reads: list = []

    def descend(node) -> None:
        kind = node.kind.name
        if kind in _VALUE_EXPRESSIONS:
            if node.symbol.kind.name in _SIGNAL_KINDS:
                targets.append(node.symbol)
        elif kind in _LVALUE_WRAPPERS:
            value = getattr(node, _LVALUE_WRAPPERS[kind])
            descend(value)
            # Everything else in the selector is an index: a read.
            for child_name in ("selector", "left", "right"):
                child = getattr(node, child_name, None)
                if child is not None and child is not value:
                    reads.extend(_read_symbols(child))
        elif kind == "Concatenation":
            # `{hi, lo} = x` assigns every element.
            for operand in node.operands:
                descend(operand)
        elif kind == "Assignment":
            descend(node.left)
        else:
            # Anything else on the left is not a form we can attribute
            # precisely; count its symbols as reads rather than guess a sink.
            reads.extend(_read_symbols(node))

    descend(expression)
    return targets, reads


def _read_symbols(expression) -> list:
    """Return every signal symbol read by an expression."""
    symbols: list = []

    if expression is None:
        return symbols

    def collect(node) -> None:
        kind = getattr(node, "kind", None)
        if kind is None or kind.name not in _VALUE_EXPRESSIONS:
            return
        if node.symbol.kind.name in _SIGNAL_KINDS:
            symbols.append(node.symbol)

    expression.visit(collect)
    return symbols


def _add_port_connections(graph: nx.DiGraph, instance) -> None:
    """Add the edges crossing this instance's boundary.

    Direction follows the port: an input carries the outer nets inward, an
    output carries the inner port signal outward. ``inout`` is recorded in both
    directions, since either side may drive.
    """
    for connection in instance.portConnections:
        expression = connection.expression
        if expression is None:
            continue

        port = connection.port
        inner = getattr(port, "internalSymbol", None) or port
        if inner.kind.name not in _SIGNAL_KINDS:
            continue

        direction = getattr(port, "direction", None)
        direction_name = direction.name if direction is not None else "In"

        if direction_name == "Out":
            # The outer side of an output is an lvalue, so an index there is a
            # read rather than a driven signal.
            outer, _ = _split_lvalue(expression)
        else:
            outer = _read_symbols(expression)

        _add_node(graph, inner)
        for symbol in outer:
            _add_node(graph, symbol)
            if direction_name == "Out":
                graph.add_edge(_path(inner), _path(symbol), kind="port_connection")
            elif direction_name == "InOut":
                graph.add_edge(_path(symbol), _path(inner), kind="port_connection")
                graph.add_edge(_path(inner), _path(symbol), kind="port_connection")
            else:
                graph.add_edge(_path(symbol), _path(inner), kind="port_connection")


def _path(symbol) -> str:
    return symbol.hierarchicalPath


def _add_node(graph: nx.DiGraph, symbol) -> None:
    path = _path(symbol)
    if path in graph:
        return
    # Not simply everything before the last dot: a signal declared inside a
    # generate block is owned by the instance containing that block, since a
    # generate scope is not an instance and nothing can navigate to it.
    instance = enclosing_instance(path, graph.graph["instance_paths"])
    graph.add_node(path, name=symbol.name, instance=instance or "")


def to_json(graph: nx.DiGraph) -> str:
    """Serialize the driver graph, so queries and GUI can load it standalone."""
    payload = {
        "nodes": [{"id": node, **data} for node, data in graph.nodes(data=True)],
        "edges": [
            {"source": source, "target": target, **data}
            for source, target, data in graph.edges(data=True)
        ],
    }
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"
