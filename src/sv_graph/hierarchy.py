"""Shared rules for reading hierarchical paths.

Both graphs need the same thing: given a hierarchical path, find the instance
that encloses it. Generate blocks and instance arrays contribute path segments
without being instances (``hier_top.g_arr[0].u_arr`` sits directly under
``hier_top``, and ``top.u_gen.g_blk.inner`` is owned by ``top.u_gen``), so this
cannot be done by cutting at the last dot.
"""

from __future__ import annotations

__all__ = ["enclosing_instance"]


def enclosing_instance(path: str, instance_paths: set[str]) -> str | None:
    """Return the nearest enclosing instance path, or None if there is none.

    Trailing segments are dropped until one names a known instance, which skips
    generate and array scopes by construction. Unlike a string-prefix search,
    this never mistakes ``top.u_mid`` for the parent of ``top.u_mid_b``.
    """
    while "." in path:
        path = path.rsplit(".", 1)[0]
        if path in instance_paths:
            return path
    return None
