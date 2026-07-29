"""Command-line entry point.

Stage 0 only loads and validates the design; later stages hang their output
options (``--out``, DOT export, queries) off the same argument parser.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from sv_graph.load import DesignLoadError, load_design
from sv_graph.module_graph import build_module_graph, to_dot, to_json
from sv_graph.signal_graph import build_signal_graph
from sv_graph.signal_graph import to_json as signals_to_json


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sv-graph",
        description="Build a signal/module graph from a SystemVerilog design.",
    )
    parser.add_argument(
        "--filelist",
        required=True,
        help="Path to a .f-style filelist listing the design sources.",
    )
    parser.add_argument(
        "--top",
        required=True,
        help="Name of the top module. Not auto-detected.",
    )
    parser.add_argument(
        "--out",
        help="Write the module connectivity graph to this path as JSON.",
    )
    parser.add_argument(
        "--dot",
        help="Write the module connectivity graph to this path as Graphviz DOT.",
    )
    parser.add_argument(
        "--signals",
        help="Write the signal-level driver graph to this path as JSON.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        compilation = load_design(args.filelist, args.top)
    except DesignLoadError as error:
        print(f"sv-graph: {error}", file=sys.stderr)
        return 1

    top = compilation.getRoot().topInstances[0]
    print(f"Elaborated top module: {top.name}")

    graph = build_module_graph(compilation)
    print(f"Module graph: {graph.number_of_nodes()} instances, "
          f"{graph.number_of_edges()} connections")

    if args.out:
        Path(args.out).write_text(to_json(graph))
        print(f"Wrote JSON graph to {args.out}")
    if args.dot:
        Path(args.dot).write_text(to_dot(graph))
        print(f"Wrote DOT graph to {args.dot}")

    if args.signals:
        signals = build_signal_graph(compilation)
        print(f"Signal graph: {signals.number_of_nodes()} signals, "
              f"{signals.number_of_edges()} driver edges")
        Path(args.signals).write_text(signals_to_json(signals))
        print(f"Wrote signal graph to {args.signals}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
