# sv-graph

Signal and module connectivity graphs for SystemVerilog designs, built on
[pyslang](https://github.com/MikePopoloski/slang).

## Status

Stage 0 (input handling) is implemented: filelist + top module ingestion,
producing a fully elaborated `pyslang` `Compilation` for later stages to
traverse.

Not yet built: module-level graph (Stage 1), signal-level driver graph
(Stage 2), path queries (Stage 3), GUI (Stage 4).

## Usage

```bash
uv run sv-graph --filelist tests/fixtures/simple/design.f --top chip_top
```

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

`load_design` raises `FilelistError`, `TopModuleError`, or `ElaborationError`
(all subclasses of `DesignLoadError`). Elaboration errors are fatal by design:
building a graph from a half-elaborated design is exactly the failure mode this
tool exists to avoid.

## Development

```bash
uv sync
uv run pytest
```
