"""Stage 4 support: a Qt-free view model over the two graphs.

Everything the GUI needs to answer a click lives here as plain data, so the
widget layer stays a thin translation of selections into calls and results into
rows -- and so the interesting behaviour stays testable without a display.

Both graphs are built once at construction. Nothing here re-elaborates the
design in response to a query.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import networkx as nx

from sv_graph.load import load_design
from sv_graph.module_graph import build_module_graph
from sv_graph.queries import (
    annotate_path,
    driver_cone,
    drivers_of,
    path_between,
    root_drivers,
)
from sv_graph.signal_graph import build_signal_graph

__all__ = ["DesignBrowser"]


class UnknownInstanceError(KeyError):
    """A queried instance is not in the module graph."""

    def __init__(self, instance: str) -> None:
        super().__init__(instance)
        self.instance = instance

    def __str__(self) -> str:
        return f"no instance named {self.instance!r} in the design"


class DesignBrowser:
    """Navigation and query surface for one elaborated design."""

    def __init__(self, module_graph: nx.Graph, signal_graph: nx.DiGraph) -> None:
        self.module_graph = module_graph
        self.signal_graph = signal_graph

        self._children: dict[str, list[str]] = defaultdict(list)
        for path, data in module_graph.nodes(data=True):
            if data["parent"] is not None:
                self._children[data["parent"]].append(path)

        self._signals: dict[str, list[str]] = defaultdict(list)
        for path, data in signal_graph.nodes(data=True):
            self._signals[data["instance"]].append(path)

    @classmethod
    def from_design(cls, filelist: str | Path, top: str) -> DesignBrowser:
        """Elaborate a design and build both graphs. The slow path, run once."""
        compilation = load_design(filelist, top)
        return cls(build_module_graph(compilation), build_signal_graph(compilation))

    def root(self) -> str:
        """Return the top instance -- the root of the navigation tree."""
        return next(
            path
            for path, data in self.module_graph.nodes(data=True)
            if data["parent"] is None
        )

    def all_instances(self) -> list[str]:
        return sorted(self.module_graph.nodes)

    def children_of(self, instance: str) -> list[str]:
        """Return the instances directly inside ``instance``, sorted."""
        self._require_instance(instance)
        return sorted(self._children[instance])

    def signals_of(self, instance: str) -> list[str]:
        """Return the signals belonging to ``instance``, sorted.

        Signals declared inside a generate block are attributed to the
        enclosing instance, since a generate scope is not something the tree
        can navigate to -- otherwise they would be unreachable in the GUI.
        """
        self._require_instance(instance)
        return sorted(self._signals[instance])

    def driver_rows(self, signal: str) -> list[tuple[str, str]]:
        """Return ``(driver, kind)`` one hop back from ``signal``.

        One hop, not the whole cone: on a real design a cone runs to thousands
        of signals, which is not a panel. Expanding a row calls this again, so
        the user walks the full driver path a level at a time.
        """
        return drivers_of(self.signal_graph, signal)

    def path_rows(self, source: str, sink: str) -> list[tuple[str, str | None]] | None:
        """Return the annotated path from ``source`` to ``sink``, or None."""
        path = path_between(self.signal_graph, source, sink)
        return None if path is None else annotate_path(self.signal_graph, path)

    def summary(self, signal: str) -> dict[str, int]:
        """Return cone scale for a header line, without listing the cone.

        ``roots`` is 0 for a signal whose cone is a closed feedback loop; that
        is the real answer, not a lookup failure.
        """
        return {
            "drivers": len(drivers_of(self.signal_graph, signal)),
            "cone": len(driver_cone(self.signal_graph, signal)),
            "roots": len(root_drivers(self.signal_graph, signal)),
        }

    def _require_instance(self, instance: str) -> None:
        if instance not in self.module_graph:
            raise UnknownInstanceError(instance)
