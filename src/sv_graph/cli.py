"""Command-line entry point.

Stage 0 only loads and validates the design; later stages hang their output
options (``--out``, DOT export, queries) off the same argument parser.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from sv_graph.load import DesignLoadError, load_design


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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
