"""Stage 1: module-level connectivity graph.

Nodes are instances, keyed by hierarchical path. Two instances are linked when
they connect to the same net, and the edge records which nets those are. This
is the architecture view -- signal direction and driver kinds are Stage 2's
job, so the graph here is undirected.

Instances are grouped by *net symbol identity* rather than by lexical scope,
which is what keeps `bus` in one module distinct from `bus` in another. It also
means an instance inside a generate block links to a module-level instance it
shares a net with; those are real connections, so they are kept.
"""

from __future__ import annotations

import json
from collections import defaultdict
from itertools import combinations

import networkx as nx
import pyslang

__all__ = ["build_module_graph", "to_dot", "to_json"]

# Symbol kinds that count as a net for connectivity purposes. Port connection
# expressions also reference parameters and genvars (via index expressions like
# `.dout(arr_out[i])`), which are not connectivity.
_NET_KINDS = frozenset({"Variable", "Net"})
_VALUE_EXPRESSIONS = frozenset({"NamedValue", "HierarchicalValue"})


def build_module_graph(compilation: pyslang.ast.Compilation) -> nx.Graph:
    """Build the instance connectivity graph for an elaborated design.

    Args:
        compilation: An elaborated design, as returned by ``load_design``.

    Returns:
        An undirected graph whose nodes are hierarchical instance paths with a
        ``definition`` attribute, and whose edges carry a ``signals`` attribute
        listing the shared net names, sorted.
    """
    graph = nx.Graph()
    instances_by_net: dict[str, list[tuple[str, str]]] = defaultdict(list)

    instances = _walk_instances(compilation)
    paths = {instance.hierarchicalPath for instance in instances}

    for instance in instances:
        path = instance.hierarchicalPath
        # Added up front: an instance sharing no nets is still part of the
        # design and must not vanish from the graph. On a deep hierarchy plenty
        # of instances have no sibling to share a net with, which is why the
        # `parent` attribute rather than edges carries containment.
        graph.add_node(
            path,
            definition=instance.definition.name,
            parent=_parent_of(path, paths),
        )

        for net_path, net_name in _connected_nets(instance):
            instances_by_net[net_path].append((path, net_name))

    shared_signals: dict[tuple[str, str], set[str]] = defaultdict(set)
    for connections in instances_by_net.values():
        # A net touching one instance connects it to nothing; a net touching N
        # instances links all N pairwise, as the module-level view specifies.
        for (path_a, name), (path_b, _) in combinations(connections, 2):
            if path_a != path_b:
                shared_signals[tuple(sorted((path_a, path_b)))].add(name)

    for (path_a, path_b), names in shared_signals.items():
        graph.add_edge(path_a, path_b, signals=sorted(names))

    return graph


def _parent_of(path: str, paths: set[str]) -> str | None:
    """Return the enclosing instance's path, or None for a top.

    The nearest enclosing *instance* is not simply everything before the last
    dot: generate blocks and instance arrays contribute path segments without
    being instances themselves (``hier_top.g_arr[0].u_arr`` sits directly under
    ``hier_top``). Dropping trailing segments until one names a known instance
    skips those, and -- unlike a string-prefix search -- never mistakes
    ``hier_top.u_mid`` for the parent of ``hier_top.u_mid_b``.
    """
    while "." in path:
        path = path.rsplit(".", 1)[0]
        if path in paths:
            return path
    return None


def _walk_instances(compilation: pyslang.ast.Compilation):
    """Yield every instance in the design, top included.

    ``visit`` descends through instance bodies, generate blocks, and instance
    arrays alike, so a single pass reaches the whole hierarchy and each
    instance arrives with a distinct hierarchical path.
    """
    instances: list[pyslang.ast.InstanceSymbol] = []

    def collect(node) -> None:
        kind = getattr(node, "kind", None)
        if kind is not None and kind.name == "Instance":
            instances.append(node)

    for top in compilation.getRoot().topInstances:
        top.visit(collect)
    return instances


def _connected_nets(instance) -> list[tuple[str, str]]:
    """Return ``(net_path, net_name)`` for every net this instance connects to."""
    nets: list[tuple[str, str]] = []

    def collect(node) -> None:
        kind = getattr(node, "kind", None)
        if kind is None or kind.name not in _VALUE_EXPRESSIONS:
            return
        symbol = node.symbol
        if symbol.kind.name in _NET_KINDS:
            nets.append((symbol.hierarchicalPath, symbol.name))

    for connection in instance.portConnections:
        expression = connection.expression
        # None for an unconnected port (`.spare()`) and for interface ports,
        # which are carried on `ifaceConn` instead.
        if expression is None:
            continue
        expression.visit(collect)

    return nets


def to_dot(graph: nx.Graph) -> str:
    """Render the graph as Graphviz DOT.

    Identifiers are always quoted: hierarchical paths contain dots (a port
    separator in DOT) and generate-block paths contain brackets, so neither is
    a valid bare identifier.
    """
    lines = ["graph module_connectivity {", "    node [shape=box];"]
    for node, data in graph.nodes(data=True):
        lines.append(
            f"    {_quote(node)} [label={_quote(f'{node} ({data['definition']})')}];"
        )
    for node_a, node_b, data in graph.edges(data=True):
        label = ", ".join(data["signals"])
        lines.append(f"    {_quote(node_a)} -- {_quote(node_b)} [label={_quote(label)}];")
    lines.append("}")
    return "\n".join(lines) + "\n"


def to_json(graph: nx.Graph) -> str:
    """Serialize the graph so the GUI and analysis stay decoupled.

    Node and edge attributes are flattened alongside ``id``/``source``/
    ``target`` rather than nested, which keeps the format easy to read. The
    cost is that an attribute named ``source`` or ``target`` would clobber an
    endpoint -- so don't add one.
    """
    payload = {
        "nodes": [{"id": node, **data} for node, data in graph.nodes(data=True)],
        "edges": [
            {"source": node_a, "target": node_b, **data}
            for node_a, node_b, data in graph.edges(data=True)
        ],
    }
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def _quote(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'
