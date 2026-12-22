"""geeViz's MCP server and georest's share one agent loop: data outside Earth
Engine is inspected by georest, georest's skills load here, outputs of any
kind can be looked at, credentials can be checked, and map_control adds a
layer by reference.

Hermetic: Earth Engine is never initialized (the session is a stand-in).
"""
import json
import types

import pytest

srv = pytest.importorskip("geeViz.mcp.server")


@pytest.fixture
def fake_session(monkeypatch, tmp_path):
    added = []

    class FakeMap:
        def addLayer(self, obj, viz=None, name=None, visible=True, opacity=None):
            added.append((obj, viz, name))

    sess = types.SimpleNamespace(output_dir=str(tmp_path), namespace={"Map": FakeMap(), "dem": "an ee.Image"},
                                 stdout_stream_file=str(tmp_path / "s.txt"))
    monkeypatch.setattr(srv, "_ensure_initialized", lambda session_id=None: sess)
    sess.added = added
    return sess


def test_inspect_asset_url_routes_to_georest(monkeypatch):
    seen = []
    monkeypatch.setattr(srv, "inspect_reference", lambda ref, allow_local=False: seen.append((ref, allow_local)) or {"kind": "cog"})
    out = json.loads(srv.inspect_asset("https://example.com/data/x.tif"))
    assert out == {"kind": "cog"} and seen == [("https://example.com/data/x.tif", True)]


def test_inspect_asset_ee_id_stays_in_earth_engine(monkeypatch):
    monkeypatch.setattr(srv, "inspect_reference", lambda *a, **k: pytest.fail("routed an EE id to georest"))
    assert not srv._is_georest_ref("USGS/SRTMGL1_003")
    assert not srv._is_georest_ref("projects/sat-io/open-datasets/x")


def test_load_skill_serves_georest_skills():
    text = srv.load_skill("weather")
    assert "HRRR" in text


def test_load_skill_did_you_mean():
    out = json.loads(srv.load_skill("wether"))
    assert out["did_you_mean"][0] == "weather"


def test_search_datasets_bad_source_suggests():
    out = json.loads(srv.search_datasets("lidar", source="offical"))
    assert "error" in out and out["did_you_mean"] == ["official"]


def test_view_output_csv_returns_every_row(fake_session, tmp_path):
    (tmp_path / "t.csv").write_text("a,b\n" + "".join(f"{i},{i * 2}\n" for i in range(500)))
    out = json.loads(srv.view_output("t.csv"))
    assert out["type"] == "table" and out["row_count"] == 500 and len(out["rows"]) == 500


def test_view_output_missing_suggests(fake_session, tmp_path):
    (tmp_path / "chart.png").write_bytes(b"x")
    out = json.loads(srv.view_output("chrat.png"))
    assert out["did_you_mean"] == ["chart.png"]


def test_env_info_credentials_never_values(monkeypatch):
    monkeypatch.setenv("EARTHDATA_TOKEN", "sekrit-value-2")
    out = json.loads(srv.env_info(action="credentials"))
    assert out["earthdata"]["configured"] and "sekrit-value-2" not in json.dumps(out)


def test_map_control_add_by_namespace_name(fake_session):
    out = json.loads(srv.map_control(action="add", source="dem", viz={"min": 0, "max": 3000}, name="DEM"))
    assert out["added"] == "DEM"
    assert fake_session.added == [("an ee.Image", {"min": 0, "max": 3000}, "DEM")]


def test_map_control_add_url(fake_session):
    srv.map_control(action="add", source="https://example.com/x.tif", name="x")
    assert fake_session.added[0][0] == "https://example.com/x.tif"


def test_map_control_unknown_action_suggests(fake_session):
    out = json.loads(srv.map_control(action="ad"))
    assert "add" in out["did_you_mean"]


@pytest.mark.parametrize("source", [
    json.dumps({"url": "C:/data/landcover.tif"}),
    "/vsizip/C:/x.zip/a.tif",
    "http://169.254.169.254/a.tif",
    "gs://private-bucket/a.tif",
    "C:/data/landcover.tif",
])
def test_sandboxed_map_control_add_reads_only_public_https(fake_session, monkeypatch, source):
    """A hosted, sandboxed server must not reach its disk, internal addresses
    or buckets through map_control add (review: Critical 1)."""
    monkeypatch.setattr(srv, "_SANDBOX_ENABLED", True)
    out = json.loads(srv.map_control(action="add", source=source, name="x"))
    assert "error" in out
    assert fake_session.added == []


def test_sandboxed_map_control_add_keeps_earth_engine_ids(fake_session, monkeypatch):
    monkeypatch.setattr(srv, "_SANDBOX_ENABLED", True)
    srv.map_control(action="add", source="USGS/SRTMGL1_003", name="dem")
    assert fake_session.added[0][0] == "USGS/SRTMGL1_003"


def test_search_datasets_all_stays_fast_and_points_to_georest(monkeypatch):
    """Every hosted agent's first search uses source='all': it must not wait
    on georest's cross-source search (review: Important 7)."""
    monkeypatch.setattr(srv, "_georest_search", lambda *a, **k: pytest.fail("georest searched on 'all'"))
    out = json.loads(srv.search_datasets("landsat", source="all", max_results=3))
    assert "georest_results" not in out
    assert "source='georest'" in out["outside_earth_engine"]


def test_search_datasets_georest_searches_georest(monkeypatch):
    monkeypatch.setattr(srv, "_georest_search", lambda q, n: ([{"title": "x", "source": "georest:stac"}], []))
    out = json.loads(srv.search_datasets("lidar", source="georest"))
    assert out["results"][0]["title"] == "x"
