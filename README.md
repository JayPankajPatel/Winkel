# sv-graph

Signal and module connectivity graphs for SystemVerilog designs, built on
[pyslang](https://github.com/MikePopoloski/slang).

## Status

Stages 0 and 1 are implemented: filelist + top module ingestion producing an
elaborated `pyslang` `Compilation`, and a module-level connectivity graph
exported as JSON or Graphviz DOT.

Not yet built: signal-level driver graph (Stage 2), path queries (Stage 3),
GUI (Stage 4).

## Usage

```bash
uv run sv-graph --filelist tests/fixtures/simple/design.f --top chip_top \
    --out graph.json --dot graph.dot
```

`--out` writes the module graph as JSON; `--dot` writes Graphviz DOT
(`dot -Tsvg graph.dot -o graph.svg`). Both are optional.

The filelist is a standard `.f` file. Because parsing is delegated to slang's
own command-file handling, the usual conventions all work:

```
// comments, with `#` also accepted
+incdir+include
+define+ENABLE_MONITOR

rtl/alu.sv
rtl/chip_top.sv
```

Source paths are resolved **relative to the filelist's directory**, not the
current working directory. Nested `-f` includes work and resolve the same way.

Each source file is its own compilation unit, which is slang's default. A bare
`` `define `` in one file is therefore *not* visible to the next — if your
filelist uses the "defines.sv listed first" idiom, add `--single-unit` to it.

Warning configuration is slang's: `-W...`, `-Wno-...`, and `-Werror` in the
filelist are honored, and a `-Werror`-promoted warning fails the load.

The top module is never auto-detected — pass `--top` explicitly. A filelist
usually contains several plausible tops (testbenches, alternate configs), and
guessing is a common source of silent wrong-graph bugs. If the name isn't a
valid top-level module, `sv-graph` fails with the list of modules it did find.
A `--top` inside the filelist *adds* a top rather than replacing the one you
passed, so that combination is rejected too — take `--top` out of the filelist.

## Library API

```python
from sv_graph.load import load_design

compilation = load_design("design.f", "chip_top")
top = compilation.getRoot().topInstances[0]
```

```python
from sv_graph.module_graph import build_module_graph, to_dot, to_json

graph = build_module_graph(compilation)   # a networkx.Graph
```

`load_design` raises `FilelistError`, `TopModuleError`, or `ElaborationError`
(all subclasses of `DesignLoadError`). Elaboration errors are fatal by design:
building a graph from a half-elaborated design is exactly the failure mode this
tool exists to avoid.

## Module graph semantics (Stage 1)

Nodes are instances keyed by hierarchical path (`hier_top.g_arr[0].u_arr`),
carrying a `definition` attribute and a `parent` pointer (`None` for the top).
The whole hierarchy is included, generate blocks and instance arrays alike.

Containment lives in `parent`, not in edges, so an edge keeps exactly one
meaning. `parent` names the nearest enclosing *instance* — generate-block and
array segments are path components but not instances, so
`hier_top.g_arr[0].u_arr`'s parent is `hier_top`. The pointers form a single
tree, which is what the Stage 4 navigation view needs.

An edge means "these two instances connect to the same net", with the edge's
`signals` attribute naming those nets. The graph is **undirected** — direction
and driver kinds belong to Stage 2.

Instances are grouped by net *symbol identity*, not by lexical scope. Two
consequences:

- A net named `bus` in one module is never merged with a `bus` in another.
- An instance inside a generate block links to a module-level instance it
  shares a net with. That is slightly broader than "sibling instances", but
  those are real connections.

Parameters and genvars referenced in a port expression (`.din(bus + SEL)`) are
not connectivity and are excluded. Unconnected ports are skipped.

**Known characteristics**, both measured on Chipyard's RocketConfig `ChipTop`
(1356 instances, 2716 edges, ~1.5 s):

- Shared nets produce *pairwise* edges, which sounds like it should give a
  clock hairball. It does not: because nets are keyed per scope, `clock`
  participates in 1134 edges across 1356 instances rather than the ~900k a
  single global clock net would imply. No fanout filtering is needed so far.
- About 47% of nodes have no edges. That is expected under a shared-net model
  on a deep Chisel hierarchy — an instance that is the only child of its
  parent has no sibling to share a net with. Those nodes are still reachable
  through `parent`.

## Pointing this at a real design

Chipyard's generated output needs a small wrapper filelist:

```
--timescale 1ns/1ps
-f <build>/chipyard.harness.TestHarness.RocketConfig.top.f
<build>/gen-collateral/chipyard.harness.TestHarness.RocketConfig.top.mems.v
```

`--timescale` supplies a default for the many modules Chisel emits without one
(slang treats a partially-timescaled design as an error, and that diagnostic
has no `-W` name, so it cannot be suppressed). The `.mems.v` file holds the
SRAM blackboxes that `.top.f` omits. Then:

```bash
uv run sv-graph --filelist chiptop.f --top ChipTop --out chiptop.json
```

## Development

```bash
uv sync
uv run pytest
```
