"""Stage 3: path queries over the signal graph.

Pure functions on a ``networkx.DiGraph`` from :mod:`sv_graph.signal_graph`, with
no GUI dependency, so they can be tested and iterated on directly.

Every function takes the graph as an argument, which is also the seam for
combinational-only analysis: pass a filtered view rather than the full graph.

    comb = graph.edge_subgraph(
        [(u, v) for u, v, d in graph.edges(data=True) if d["kind"] != "seq_always"]
    )
    driver_cone(comb, signal)

Results are sorted lists so display order is stable and tests are
deterministic.
"""

from __future__ import annotations

from collections import deque

import networkx as nx

__all__ = [
    "UnknownSignalError",
    "annotate_path",
    "driver_cone",
    "drivers_of",
    "path_between",
    "reaches",
    "root_drivers",
]


class UnknownSignalError(KeyError):
    """A queried signal is not in the graph.

    Hierarchical paths are long and easy to mistype, and "no such signal" is a
    different question from "no path", so the two never share an answer.
    """

    def __init__(self, signal: str) -> None:
        super().__init__(signal)
        self.signal = signal

    def __str__(self) -> str:
        return f"no signal named {self.signal!r} in the graph"


def _require(graph: nx.DiGraph, signal: str) -> None:
    if signal not in graph:
        raise UnknownSignalError(signal)


def drivers_of(graph: nx.DiGraph, signal: str) -> list[tuple[str, str]]:
    """Return ``(driver, kind)`` for everything driving ``signal`` directly."""
    _require(graph, signal)
    return sorted(
        (driver, graph.edges[driver, signal]["kind"])
        for driver in graph.predecessors(signal)
    )


def driver_cone(
    graph: nx.DiGraph, signal: str, max_depth: int | None = None
) -> list[str]:
    """Return every signal that drives ``signal``, directly or transitively.

    Args:
        graph: The signal graph.
        signal: The signal to trace back from.
        max_depth: Stop after this many hops. ``None`` walks the whole cone,
            which on real designs can be thousands of signals deep in the
            hundreds -- bound it when driving a display.

    Returns:
        The cone, sorted. ``signal`` itself appears only when it genuinely
        feeds back into itself, as a register like ``count <= count + 1`` does.

    This is a breadth-first walk with a visited set rather than the recursive
    one the shape of the problem suggests: real designs are full of feedback
    loops through registers, and recursion would not terminate on them.
    """
    _require(graph, signal)

    seen: set[str] = set()
    queue: deque[tuple[str, int]] = deque([(signal, 0)])
    while queue:
        node, depth = queue.popleft()
        if max_depth is not None and depth >= max_depth:
            continue
        for driver in graph.predecessors(node):
            if driver not in seen:
                seen.add(driver)
                queue.append((driver, depth + 1))
    return sorted(seen)


def root_drivers(graph: nx.DiGraph, signal: str) -> list[str]:
    """Return the undriven signals at the far end of ``signal``'s driver cone.

    These are the design's own sources for that signal -- top-level inputs,
    constants, undriven nets.

    A signal whose cone is a closed feedback loop has *no* root driver, and an
    empty list is the correct answer rather than a lookup failure: every signal
    in such a cone is itself driven by another.
    """
    return sorted(
        node for node in driver_cone(graph, signal) if graph.in_degree(node) == 0
    )


def reaches(graph: nx.DiGraph, source: str, sink: str) -> bool:
    """Return whether a signal can flow from ``source`` to ``sink``."""
    _require(graph, source)
    _require(graph, sink)
    return nx.has_path(graph, source, sink)


def path_between(graph: nx.DiGraph, source: str, sink: str) -> list[str] | None:
    """Return one path of signals from ``source`` to ``sink``, or None.

    The shortest path is used, which is a single representative -- fan-in and
    fan-out mean there are usually many. ``networkx.all_simple_paths`` would
    enumerate them, but on a real design that is exponential, so it is left to
    the caller to reach for deliberately.
    """
    _require(graph, source)
    _require(graph, sink)
    try:
        return nx.shortest_path(graph, source, sink)
    except nx.NetworkXNoPath:
        return None


def annotate_path(
    graph: nx.DiGraph, path: list[str]
) -> list[tuple[str, str | None]]:
    """Pair each signal on a path with the kind of the hop leaving it.

    The last signal has no outgoing hop, so its kind is ``None``.
    """
    return [
        (signal, graph.edges[signal, path[index + 1]]["kind"])
        if index + 1 < len(path)
        else (signal, None)
        for index, signal in enumerate(path)
    ]
