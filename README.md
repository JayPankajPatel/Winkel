# sv-graph

Signal and module connectivity graphs for SystemVerilog designs, built on
[pyslang](https://github.com/MikePopoloski/slang).

## Status

Stages 0–4 are implemented: filelist + top module ingestion producing an
elaborated `pyslang` `Compilation`, a module-level connectivity graph, a
signal-level driver graph with tagged edges, a query layer over it, and a Qt
GUI for browsing both. Graphs export as JSON (the module graph also as
Graphviz DOT).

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

## Signal graph semantics (Stage 2)

`--signals out.json` writes a `networkx.DiGraph` of signals, keyed by
hierarchical path, with edges pointing **from driver to driven**.
`graph.predecessors(sink)` is the driver map and successors are the fanout —
one structure, so the two views can't drift apart.

Every edge carries a `kind`: `comb_assign`, `comb_always`, `seq_always`, or
`port_connection`. Combinational-only analysis is then just dropping the
`seq_always` edges.

What the extraction is careful about:

- **Assignments are handled one at a time.** Crossing a block's whole read set
  with its whole driver set would turn `a <= x; b <= y;` into four edges,
  inventing `x → b` and `y → a`.
- **Branch conditions are drivers.** In `if (sel) y = a;`, `sel` drives `y` —
  a signal that decides *whether* an assignment happens matters as much as one
  on the right-hand side.
- **An index on the left is a read.** `mem[addr] <= data` writes `mem` and
  reads `addr`; `addr` is not a sink.
- **`always` is classified by its timing control, not its keyword** — see
  below.
- **Logic inside `generate` blocks is included.** Those members hang off a
  generate scope rather than the instance body, so a body-only walk silently
  drops all of it. Generated RTL (Chisel) uses no generate blocks, so this gap
  is invisible on such designs and total on hand-written ones.
- **Clocks are not data sources.** The event control of a sequential block is
  skipped, so `clk` does not appear as a driver of the registers it clocks.
  Note the asymmetry: an asynchronous `rst_n` read inside the block *is* a
  driver, because it genuinely is one.

Analysis walks each instance's own AST rather than using
`pyslang.analysis.AnalysisManager`. The manager analyses a module's *canonical*
body once, so for a module instantiated twice it returns `None` for every
instance after the first, and results reached via `canonicalBody` carry the
first instance's hierarchical paths.

## Path queries (Stage 3)

Pure functions over the signal graph, no GUI dependency:

```python
from sv_graph.queries import (
    drivers_of, driver_cone, root_drivers, reaches, path_between, annotate_path,
)

drivers_of(graph, sig)              # [(driver, kind), ...] one hop back
driver_cone(graph, sig)             # everything that drives sig, transitively
driver_cone(graph, sig, max_depth=2)
root_drivers(graph, sig)            # the undriven sources of that cone
reaches(graph, src, snk)            # bool
path_between(graph, src, snk)       # [signal, ...] or None
annotate_path(graph, path)          # [(signal, kind_of_next_hop), ...]
```

An unknown signal raises `UnknownSignalError` — "no such signal" and "no path"
are different questions, so `path_between` returns `None` only for the latter.

Combinational-only analysis needs no separate API; pass a filtered view:

```python
comb = graph.edge_subgraph(
    [(u, v) for u, v, d in graph.edges(data=True) if d["kind"] != "seq_always"]
)
driver_cone(comb, sig)
```

**Feedback loops are normal** and shape two behaviours worth knowing.
`driver_cone` includes the signal itself when it genuinely feeds back
(`count <= count + 1`), and a signal whose cone is a closed loop has *no* root
driver — an empty `root_drivers` result is the correct answer, not a failure.
The cone walk is breadth-first with a visited set for exactly this reason; the
recursive version the problem shape suggests does not terminate on real RTL.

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
uv run sv-graph --filelist chiptop.f --top ChipTop \
    --out chiptop.json --signals chipsignals.json
```

That yields 1356 instances and 31944 signals / 46243 driver edges in about
5.5 s.

**`always_ff` is not what generated RTL uses.** Chisel/firtool emits every
register as a plain `always @(posedge clock)` — RocketConfig contains 860
`always @` blocks and zero `always_ff`. Tagging by keyword labelled every
register in the SoC combinational; classifying by the block's event control
instead moves 19138 edges to `seq_always`. The check worth repeating on any
new design: after dropping `seq_always` edges the graph should be acyclic,
since the only cycles in a synchronous design run through registers.

Queries stay fast at that size: the driver cone of the Rocket icache's
`io_resp_bits_data` is 6643 signals with 1345 root drivers, computed in ~4 ms.
Restricted to combinational edges the same cone is 16 signals — everything else
sits behind a register.

## Navigating a design (Stage 4)

`DesignBrowser` (`sv_graph/browser.py`) joins the two graphs into what a UI
needs, with no Qt dependency — it is fully usable, and tested, on its own:

```python
from sv_graph.browser import DesignBrowser

b = DesignBrowser.from_design("design.f", "chip_top")
b.children_of(b.root())     # instance tree
b.signals_of(instance)      # signals owned by an instance
b.driver_rows(signal)       # one hop back, with edge kinds
b.path_rows(source, sink)   # annotated path, or None
b.summary(signal)           # {"drivers": n, "cone": n, "roots": n}
```

`driver_rows` is deliberately one hop: a real cone runs to thousands of
signals, so a UI walks it a level at a time rather than rendering it.

### GUI

`sv_graph/gui.py` is a `PySide6` `QMainWindow` built on `DesignBrowser`.
PySide6 is an optional extra, so install it first:

```bash
uv sync --extra gui
uv run sv-graph-gui --filelist tests/fixtures/flow/design.f --top flow_top
```

Same two required arguments as `sv-graph` (`--filelist`, `--top`); design
loading and graph construction happen once at startup behind a "Loading …"
splash, never again on a click. On a design the size of Chipyard's `ChipTop`
that startup takes ~7 s — see "Pointing this at a real design" above for how
to build a filelist for it.

Four panels, left to right:

- **Instances** — the module hierarchy as a tree, populated lazily on expand
  (`ChipTop` has 1356 instances across 8 levels; the whole tree is never
  built at once).
- **Signals** — the signals owned by whichever instance is selected.
- **Drivers** — a header line (`b.summary`) plus one row per immediate driver
  of the selected signal. Expanding a row walks one more hop back
  (`driver_rows` again), rather than rendering the full cone.
- **Path** — "Set as source" / "Set as sink" capture the current signal
  selection; "Find path" renders `b.path_rows(source, sink)` one row per hop
  with its kind, or the literal text "no path found" if there is none.

What it deliberately does not do: no graph/node-link rendering (tree and list
widgets only), no combinational-only toggle (filter the graph yourself, as
above, and pass the result to `DesignBrowser`), no bit- or gate-level detail.

## Development

```bash
uv sync --extra gui
uv run pytest
```

`--extra gui` pulls in PySide6 so the GUI tests run too; the library and
`sv-graph` CLI tests don't need it. `tests/conftest.py` sets
`QT_QPA_PLATFORM=offscreen` before any `QApplication` is created, so the Qt
tests run headless in CI or over SSH with no display required.
