"""Stage 0: turn a filelist plus a top module name into an elaborated design.

Every later stage (module graph, driver graph, queries, GUI) takes the
``Compilation`` produced here as its input, so this is the single seam the rest
of the tool builds on.

Filelist handling is delegated to slang's own command-file parser rather than
hand-rolled, which means the standard EDA conventions come for free: ``//`` and
``#`` comments, blank lines, ``+incdir+``, ``+define+``, and nested ``-f``
includes. Source paths are resolved relative to the filelist's own directory,
not the current working directory.
"""

from __future__ import annotations

import re
from pathlib import Path

import pyslang
from pyslang.driver import Driver

__all__ = [
    "DesignLoadError",
    "ElaborationError",
    "FilelistError",
    "TopModuleError",
    "load_design",
]

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]*$")


class DesignLoadError(Exception):
    """Base class for every failure raised while loading a design."""


class FilelistError(DesignLoadError):
    """The filelist is missing, unreadable, or names sources that don't exist."""


class TopModuleError(DesignLoadError):
    """The requested top module is not a valid top-level module in the design."""


class ElaborationError(DesignLoadError):
    """The design elaborated with errors, so the resulting AST is untrustworthy."""


def load_design(filelist_path: str | Path, top_name: str) -> pyslang.ast.Compilation:
    """Elaborate the design described by ``filelist_path``, pinned to ``top_name``.

    Args:
        filelist_path: Path to a ``.f``-style filelist.
        top_name: Name of the top module. Never auto-detected -- a filelist
            usually holds several plausible tops (testbenches, alternate
            configs), and guessing is a classic source of silent wrong-graph
            bugs.

    Returns:
        A fully elaborated ``Compilation`` whose only top instance is
        ``top_name``.

    Raises:
        FilelistError: The filelist or one of its sources could not be read.
        TopModuleError: ``top_name`` is not a valid top-level module. The
            message lists the modules that are.
        ElaborationError: Parsing or elaboration produced errors.
    """
    filelist_path = Path(filelist_path)

    if not _IDENTIFIER.match(top_name):
        raise TopModuleError(
            f"{top_name!r} is not a valid SystemVerilog module identifier"
        )
    if not filelist_path.is_file():
        raise FilelistError(f"filelist not found: {filelist_path}")

    driver = Driver()
    driver.addStandardArgs()

    if not driver.parseCommandLine(f"sv-graph --top {top_name}"):
        raise DesignLoadError(f"slang rejected the options for top {top_name!r}")

    # makeRelative=True resolves paths against the filelist's directory.
    # separateUnit=False leaves slang's default compilation-unit model alone:
    # one unit per source file, so a bare `define does not leak between files
    # unless the filelist itself passes --single-unit.
    if not driver.processCommandFiles(str(filelist_path), True, False):
        raise FilelistError(
            f"slang could not read filelist {filelist_path} (see stderr for detail)"
        )
    if not driver.processOptions():
        raise FilelistError(
            f"slang could not resolve the sources in {filelist_path} "
            f"(see stderr for detail)"
        )
    if not driver.parseAllSources():
        raise FilelistError(
            f"slang failed to parse the sources in {filelist_path} "
            f"(see stderr for detail)"
        )

    compilation = driver.createCompilation()
    diagnostics = compilation.getAllDiagnostics()

    top_names = [inst.name for inst in compilation.getRoot().topInstances]
    if top_name not in top_names:
        candidates = sorted(
            defn.name
            for defn in compilation.getDefinitions()
            if defn.kind == pyslang.ast.SymbolKind.Definition
            and defn.definitionKind == pyslang.ast.DefinitionKind.Module
        )
        raise TopModuleError(
            f"{top_name!r} is not a valid top-level module in {filelist_path}. "
            f"Modules found: {', '.join(candidates) or '<none>'}"
        )
    if len(top_names) > 1:
        # A filelist carrying its own --top adds tops rather than replacing
        # ours, leaving extra roots for later stages to trip over. Refuse
        # rather than guess which root the user meant.
        extra = sorted(set(top_names) - {top_name})
        raise TopModuleError(
            f"{filelist_path} elaborates extra top-level module(s) "
            f"{', '.join(extra)} alongside {top_name!r}. Remove the --top "
            f"option from the filelist and pass it to sv-graph instead."
        )

    text, error_count = _render(diagnostics, driver)
    if error_count:
        raise ElaborationError(
            f"{error_count} error(s) elaborating {top_name!r}:\n{text}"
        )

    return compilation


def _render(diagnostics: pyslang.Diagnostics, driver: Driver) -> tuple[str, int]:
    """Render the non-ignored diagnostics to text and count the errors.

    Severity comes from ``driver.diagEngine``, which carries slang's own
    defaults plus whatever ``-W``/``-Werror`` options the filelist supplied --
    a freshly constructed engine has neither, and would disagree in both
    directions (reporting warnings slang leaves off, missing ones the filelist
    promoted to errors). The driver's engine does not feed text back to a
    client we attach, so a second engine handles rendering only, fed just the
    diagnostics the driver's severity mapping kept.
    """
    fatal = (pyslang.DiagnosticSeverity.Error, pyslang.DiagnosticSeverity.Fatal)
    ignored = pyslang.DiagnosticSeverity.Ignored

    error_count = 0
    reportable = []
    for diagnostic in diagnostics:
        severity = driver.diagEngine.getSeverity(diagnostic.code, diagnostic.location)
        if severity == ignored:
            continue
        reportable.append(diagnostic)
        if severity in fatal:
            error_count += 1

    client = pyslang.TextDiagnosticClient()
    engine = pyslang.DiagnosticEngine(driver.sourceManager)
    engine.addClient(client)
    for diagnostic in reportable:
        engine.issue(diagnostic)
    return client.getString(), error_count
