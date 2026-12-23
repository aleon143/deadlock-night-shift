"""No document links to a file or heading that does not exist. Reviews are kept word for word."""

import re

from dlns_live.config import PROJECT_ROOT


def anchors(text: str) -> set[str]:
    heads = re.findall(r"^#+ (.+)$", re.sub(r"```.*?```", "", text, flags=re.S), re.M)
    return {re.sub(r"[^\w\- ]", "", h.lower()).strip().replace(" ", "-") for h in heads}


def test_links_between_documents():
    docs = PROJECT_ROOT / "docs"
    pages = [PROJECT_ROOT / "README.md", *docs.rglob("*.md")]
    broken = []
    for page in pages:
        if page.parent == docs / "reviews":
            continue
        for link in re.findall(r"\]\(([^)\s]+)\)", page.read_text(encoding="utf-8")):
            path, _, anchor = link.partition("#")
            if ":" in path:
                continue
            target = (page.parent / path).resolve() if path else page
            if not target.exists() or (
                anchor and anchor not in anchors(target.read_text(encoding="utf-8"))
            ):
                broken.append(f"{page.relative_to(PROJECT_ROOT)}: {link}")
    assert not broken


def test_every_folder_index_lists_its_pages():
    for name in ("how-it-works", "readers", "reports", "project"):
        folder = PROJECT_ROOT / "docs" / name
        index = (folder / "README.md").read_text(encoding="utf-8")
        missing = [
            p.name for p in folder.glob("*.md") if p.name not in index and p.name != "README.md"
        ]
        assert missing == []
