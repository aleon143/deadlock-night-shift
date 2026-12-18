"""JSON exports for the site: the facts files and every page payload.

Rates, intervals and percentiles for any scope are computed in ``site/src/lib/metrics.ts`` from
the facts files (plan section 7). Page payloads carry the default scope's numbers, computed by
:mod:`dlns.export.metrics`, a mirror of ``metrics.ts`` run on the same facts rows. Every file
written here is validated against its contract in ``contracts/`` first. See ``docs/export.md``.
"""

from dlns.export.cli import main
from dlns.export.pipeline import Document, build_documents, export

__all__ = ["Document", "build_documents", "export", "main"]
