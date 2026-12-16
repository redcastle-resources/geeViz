"""search_codebase finds georest by the path a block imports it from.

run_code imports georest's modules, and search_codebase is where a session
looks a function up first. Only georest.usfs was indexed: "netcdf", "zarr",
"pmtiles" and "lidar" answered 0 results, which the instructions tell the
agent to read as "it does not exist", so it wrote its own readers.
"""
import json
import types

import pytest

pytest.importorskip("georest")
from geeViz.mcp import server


@pytest.fixture(autouse=True)
def _index(monkeypatch):
    """The index alone: no Earth Engine, which the search does not need."""
    monkeypatch.setattr(server, "_ensure_initialized",
                        lambda session_id=None: types.SimpleNamespace(namespace={}))
    if not server._MODULE_TREE:
        server._build_module_tree()


def _names(**kw):
    return {(r.get("module"), r["name"]) for r in
            json.loads(server.search_codebase(**kw))["results"]}


@pytest.mark.parametrize("query, module, name", [
    ("netcdf", "georest.multidim", "open_multidim"),
    ("pmtiles", "georest.tilearchive", "open_tiles"),
    ("lidar", "georest.lidar", "lidar"),
    ("flood", "georest.fema.nfhl", "flood_zone"),
    ("alerts", "georest.noaa.nws", "alerts_geojson"),
])
def test_georest_is_found_by_subject(query, module, name):
    assert (module, name) in _names(query=query)


def test_packages_list_what_is_in_them():
    assert "nws" in {n for _, n in _names(module="georest.noaa")}
    assert "multidim" in {n for _, n in _names(module="georest")}


def test_a_name_comes_back_with_the_path_to_import_it_from():
    found = json.loads(server.search_codebase(name="open_multidim"))
    assert found["module"] == "georest.multidim"
    assert "crs" in found["signature"]


def test_what_is_not_for_a_block_is_not_offered():
    offered = {m["full_path"] for m in json.loads(server.search_codebase())["modules"]}
    assert "georest.noaa.nws" in offered
    assert not [m for m in offered if m.startswith(("georest.esri.cli", "georest.mcp"))]


def test_geeviz_modules_keep_their_short_names():
    found = json.loads(server.search_codebase(name="simpleMask"))
    assert "georest" not in found.get("module", "")
    assert "fia" in {r["name"] for r in json.loads(
        server.search_codebase(module="fsInsights"))["results"]}
