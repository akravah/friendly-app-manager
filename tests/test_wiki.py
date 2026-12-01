"""The wiki must stay healthy: frontmatter, sources that exist, working links, an index that lists every page."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("wiki_lint", ROOT / "scripts" / "wiki_lint.py")
wiki_lint = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wiki_lint)


def test_the_wiki_is_healthy():
    assert wiki_lint.check() == []


def make_wiki(tmp_path, page, index="- [p](pages/p.md)\n", log=""):
    (tmp_path / "wiki/pages").mkdir(parents=True)
    (tmp_path / "wiki/pages/p.md").write_text(page)
    (tmp_path / "wiki/pages/other.md").write_text(
        "---\ntitle: o\ntype: concept\nsources: []\nupdated: 2026-01-01\n---\n[p](p.md)\n"
    )
    (tmp_path / "wiki/index.md").write_text(index + "- [o](pages/other.md)\n")
    (tmp_path / "wiki/log.md").write_text(log)
    return wiki_lint.check(tmp_path)


GOOD = "---\ntitle: P\ntype: concept\nsources: [a.txt]\nupdated: 2026-01-01\n---\n[o](other.md)\n"


def test_lint_catches_each_kind_of_problem(tmp_path):
    (tmp_path / "a.txt").write_text("x")
    assert make_wiki(tmp_path, GOOD) == []

    bad = tmp_path / "bad"
    bad.mkdir()
    problems = make_wiki(bad, "no frontmatter here [x](missing.md)\n", index="", log="## [2026] oops | x\n")
    text = "\n".join(problems)
    for expected in ("no frontmatter", "broken link", "not listed in wiki/index.md", "malformed entry"):
        assert expected in text

    worse = tmp_path / "worse"
    worse.mkdir()
    page = "---\ntitle: P\ntype: nonsense\nsources: [nowhere.txt]\nupdated: today\n---\n"
    text = "\n".join(make_wiki(worse, page))
    assert "is not one of" in text and "nowhere.txt' does not exist" in text and "not YYYY-MM-DD" in text
