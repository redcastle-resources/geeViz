"""No deprecated Earth Engine asset id in the library's code or its examples.

A deprecated id still resolves: it only warns, and quietly costs the newest
data. Each id below was reported deprecated by Earth Engine itself, which
named its successor (in the comment). Comments are stripped first, so an id
mentioned only in prose does not count.
"""
import io
import json
import pathlib
import re
import tokenize

ROOT = pathlib.Path(__file__).resolve().parents[1]

# id (matched whole, up to its closing quote) -> successor Earth Engine names
DEPRECATED = {
    "TIGER/2018/States": "TIGER/2026/States",
    "TIGER/2018/Counties": "TIGER/2026/Counties",
    "USGS/3DEP/10m": "USGS/3DEP/10m_collection",
    "USGS/NLCD_RELEASES/2016_REL": "USGS/NLCD_RELEASES/2019_REL/NLCD",
}
# Examples that use old versions on purpose: they compare releases.
ALLOWED = {"examples/areaChart_examples.ipynb"}


def _strip_comments(code):
    try:
        toks = tokenize.generate_tokens(io.StringIO(code).readline)
        return "".join(t.string + " " for t in toks if t.type != tokenize.COMMENT)
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return "\n".join(line.split("#", 1)[0] for line in code.splitlines())


def _code(path):
    if path.suffix == ".ipynb":
        nb = json.loads(path.read_text(encoding="utf-8"))
        return "\n".join(_strip_comments("".join(c["source"])) for c in nb["cells"] if c["cell_type"] == "code")
    return _strip_comments(path.read_text(encoding="utf-8"))


def _files():
    for pattern in ("*.py", "fireLib/*.py", "outputLib/*.py", "examples/*.py", "examples/*.ipynb"):
        yield from ROOT.glob(pattern)


def _uses(code, asset_id):
    return re.search(r"[\"']" + re.escape(asset_id) + r"(/[^\"']*)?[\"']", code) is not None


def test_the_comment_stripper_drops_comments_but_keeps_strings():
    code = 'x = "TIGER/2018/States"  # was "USGS/3DEP/10m"\n'
    stripped = _strip_comments(code)
    assert _uses(stripped, "TIGER/2018/States")
    assert not _uses(stripped, "USGS/3DEP/10m")


def test_a_successor_id_is_not_mistaken_for_the_deprecated_one():
    assert not _uses('ee.ImageCollection("USGS/3DEP/10m_collection")', "USGS/3DEP/10m")
    assert _uses('ee.Image("USGS/NLCD_RELEASES/2016_REL/2011")', "USGS/NLCD_RELEASES/2016_REL")


def test_no_deprecated_asset_ids_in_code_or_examples():
    found = []
    for path in _files():
        rel = path.relative_to(ROOT).as_posix()
        if rel in ALLOWED or rel.startswith("tests/"):
            continue
        code = _code(path)
        for old, new in DEPRECATED.items():
            if _uses(code, old):
                found.append(f"{rel}: {old} (use {new})")
    assert not found, "\n".join(found)
