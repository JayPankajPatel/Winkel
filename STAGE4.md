# Stage 4 handoff — the GUI

Everything except the Qt widget layer is built and tested. This document is the
brief for finishing it on a machine with a display.

**Why it stopped here:** the machine this was developed on is headless
(`DISPLAY` unset), so a GUI could be constructed offscreen but never *seen*.
Rather than ship widgets nobody looked at, the Qt-free half was finished and
verified, and the visual half was left for a machine that can confirm it.

## Start here

```bash
uv sync --extra gui        # installs PySide6; already declared in pyproject.toml
uv run pytest              # 86 tests, all passing — confirm before changing anything
```

Only one file needs to be written: **`src/sv_graph/gui.py`**, exposing `main()`.
The console script `sv-graph-gui = "sv_graph.gui:main"` is already registered.

## What already exists (do not rebuild)

`src/sv_graph/browser.py` — `DesignBrowser`, a Qt-free view model. This is the
entire API the GUI needs; every method returns plain sorted data.

```python
from sv_graph.browser import DesignBrowser

b = DesignBrowser.from_design("design.f", "chip_top")   # slow path, call once

b.root()                    # "chip_top" — root of the tree
b.children_of(inst)         # ["chip_top.u_alu", ...] sorted child instances
b.signals_of(inst)          # ["chip_top.u_alu.y", ...] sorted signals
b.driver_rows(sig)          # [(driver_path, kind), ...] ONE hop back
b.path_rows(src, snk)       # [(signal, kind_of_next_hop), ...] or None
b.summary(sig)              # {"drivers": n, "cone": n, "roots": n}
```

`kind` is one of `comb_assign`, `comb_always`, `seq_always`, `port_connection`.
The last row of `path_rows` has kind `None` (nothing leaves the final signal).

Errors: `sv_graph.queries.UnknownSignalError` and
`sv_graph.browser.UnknownInstanceError`, both `KeyError` subclasses.

## What to build

A `QMainWindow` with four panels:

1. **Instance tree** (`QTreeWidget`). Root from `b.root()`, children from
   `b.children_of()`. **Populate lazily** on expand — ChipTop has 1356
   instances across 8 levels. Store the full hierarchical path on each item
   (`setData(0, Qt.UserRole, path)`); the display text should be the last
   segment only, or the tree is unreadable.

2. **Signal list** (`QListWidget`). Repopulate from `b.signals_of(path)` when
   the tree selection changes. Same split: display the short name, keep the
   full path in `UserRole`.

3. **Driver panel** (`QTreeWidget`). On selecting a signal, show a header line
   from `b.summary(sig)` — e.g. `16 drivers · cone 6643 · 1345 roots` — and one
   row per `b.driver_rows(sig)` entry, showing the driver path and its `kind`.
   **Expanding a row calls `driver_rows` on that driver.** That is how the user
   walks the full driver path: one bounded hop at a time.

   Do **not** render the whole cone. A real signal's cone is 6643 rows.

4. **Path panel.** Two labelled slots (source, sink) filled by "Set as source"
   / "Set as sink" buttons acting on the current signal selection, plus a
   "Find path" button. Render `b.path_rows(src, snk)` one row per hop with its
   kind. When it returns `None`, display literally **"no path found"**.

## Requirements that matter

- **Build both graphs once, at startup.** `DesignBrowser.from_design()` does
  this. Never re-elaborate on a click. On ChipTop it takes ~7 s, so show a
  progress or splash message rather than a frozen window — consider loading on
  a `QThread` if it feels bad, but a blocking load with a status message is
  acceptable for the MVP.
- **CLI reuses Stage 0:** `sv-graph-gui --filelist design.f --top chip_top`.
  Same two required arguments as `sv-graph`; mirror `cli.py`'s parser and its
  `DesignLoadError` handling (print to stderr, return 1, no traceback).
- **Import PySide6 inside `gui.py` only.** The library and the `sv-graph` CLI
  must keep working without Qt installed.

## Do NOT build

These are deliberate scope decisions, not oversights:

- **No graph rendering / node-link view.** The plan is explicit: tree and list
  widgets plus a text path display. No embedded Graphviz.
- **No combinational-only toggle.** Explicitly deferred. The seam already
  exists if it is ever wanted — `DesignBrowser` takes graphs, so pass
  `graph.edge_subgraph([(u, v) for u, v, d in graph.edges(data=True) if d["kind"] != "seq_always"])`.
- **No `QAbstractItemModel`.** `QTreeWidget` handles 1356 instances fine; a
  custom model is a week of work for no MVP benefit.
- **No bit-level or gate-level anything.** Signal-level only.

## Testing

Put this at the top of `tests/conftest.py` (the file does not exist yet), before
any `QApplication` is created:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
```

`uv add --dev pytest-qt`. Keep the Qt tests thin — two are enough:

1. The window constructs and its tree root equals `browser.root()`.
2. Selecting an instance populates the signal list with `signals_of()`.

Correctness is already carried by the 86 existing tests. Widget-interaction
tests are where GUI projects sink time; resist adding more.

**Then actually look at it.** That is the whole reason this was handed off:
run `uv run sv-graph-gui --filelist tests/fixtures/flow/design.f --top flow_top`,
click through the tree, select a signal, walk its drivers, and set a
source/sink pair. Then repeat against ChipTop (recipe in README.md) to see it
under real scale — that is where lazy loading and the 7 s startup will actually
be judged.

## Fixtures worth clicking through

| Design | Command | What it shows |
|---|---|---|
| `flow` | `--filelist tests/fixtures/flow/design.f --top flow_top` | all four edge kinds, a generate block, a feedback register (`flow_top.count` has 0 roots) |
| `hier` | `--filelist tests/fixtures/hier/design.f --top hier_top` | deep hierarchy, generate blocks, instance arrays, a module instantiated twice |
| ChipTop | see README "Pointing this at a real design" | 1356 instances, 31944 signals — the real scale test |

Useful known values on ChipTop for sanity-checking the panels: the driver cone
of
`ChipTop.system.tile_prci_domain.element_reset_domain_rockettile.frontend.icache.io_resp_bits_data`
is 6643 signals with 1345 roots and 16 immediate drivers.
