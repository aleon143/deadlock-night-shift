"""JSON exports for the site: the facts files and the page payloads that need no rates.

Rates, intervals and percentiles are computed once, in ``site/src/lib/metrics.ts``, from the
facts files (plan section 7); the pages that show them are assembled by the site. Every file
written here is validated against its contract in ``contracts/`` first. See ``docs/export.md``.
"""

from dlns.export.cli import main
from dlns.export.pipeline import Document, build_documents, export

__all__ = ["Document", "build_documents", "export", "main"]
