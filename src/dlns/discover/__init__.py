"""Discovery: find tournament games in outside sources and propose them to the registry.

Every adapter turns its source into the same :class:`Candidate` records; :func:`merge`
compares them with the curated registry and adds what is new, fills blanks, and reports
contradictions instead of applying them. Run it with ``python -m dlns.discover``.

Tournament metadata comes from dlns-stats (https://github.com/Jonesyboy07/dlns-stats-site,
MIT licence), see ``docs/registry.md``.
"""

from dlns.discover.candidate import Candidate, EventRef, SeriesRef
from dlns.discover.merge import MergeReport, RegistryDraft, merge
from dlns.discover.runner import main

__all__ = [
    "Candidate",
    "EventRef",
    "MergeReport",
    "RegistryDraft",
    "SeriesRef",
    "main",
    "merge",
]
