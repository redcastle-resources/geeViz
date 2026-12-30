"""A hosted map (export_html, what a chat shows) is opened where this
process's georest view server cannot be reached: 127.0.0.1 there is the
visitor's own computer. What that server draws goes into the page."""
import json
import re
import socket
import urllib.error

import numpy as np
import pytest

pytest.importorskip("rio_tiler")

import geeViz.geeView as gv  # noqa: E402
from georest.cog import make_test_cogs  # noqa: E402

ee = gv.ee


@pytest.fixture(scope="module")
def cogs(tmp_path_factory):
    return make_test_cogs(tmp_path_factory.mktemp("cogs"), plain=False)


@pytest.fixture
def m():
    m = gv.mapper()
    m.setSkin("geoview")
    return m


def exported(m, tmp_path, **kw):
    path = m.export_html(str(tmp_path / "map.html"), **kw)
    html = open(path, encoding="utf-8").read()
    found = re.search(r'<script[^>]*id="geoview-document"[^>]*>(.*?)</script>', html, re.S)
    return html, json.loads(found.group(1).replace("<\\/", "</"))


def test_an_exported_cog_carries_its_tiles_and_names_no_local_server(m, cogs, tmp_path):
    m.addLayer(ee.Image(1), {"min": 0, "max": 1}, "One")
    m.addLayer(cogs["landcover"]["2019"], {}, "Land cover")
    m.addTimeLapse(cogs["landcover"], {}, "Over time")
    html, doc = exported(m, tmp_path)
    assert "127.0.0.1" not in html and "localhost" not in html
    assert doc["cog"] == {"base": None}
    one, cover, lapse = doc["layers"]
    assert one["type"] == "ee.image"
    assert cover["source"]["baked"]["tiles"]
    assert len(lapse["source"]["frames"]) == 5 and all(f["baked"]["tiles"] for f in lapse["source"]["frames"])


def test_the_layers_stay_on_the_live_map_after_an_export(m, cogs, tmp_path):
    m.addLayer(cogs["landcover"]["2019"], {}, "Land cover")
    exported(m, tmp_path)
    doc = m._build_document()
    assert "baked" not in doc["layers"][0]["source"] and doc["cog"]["base"]


def test_a_shallow_bake_says_to_what_zoom_it_is_sharp(m, cogs, tmp_path, monkeypatch):
    m.addLayer(cogs["landcover"]["2019"], {}, "Land cover")
    exported(m, tmp_path)
    assert m.export_notes == []  # all of it fits
    monkeypatch.setattr(gv, "_EXPORT_BAKE_SECONDS", 0)
    _, doc = exported(m, tmp_path)
    top = doc["layers"][0]["source"]["baked"]["maxZoom"]
    (note,) = m.export_notes
    assert "'Land cover'" in note and f"zoom {top}" in note


def test_a_wind_layer_is_not_called_unsharp_for_its_own_ceiling(m, cogs, tmp_path):
    m.addWindLayer(cogs["wind"]["2024-01-01T00"], {"units": "mph"})
    _, doc = exported(m, tmp_path)
    assert doc["layers"][0]["source"]["baked"]["tiles"]
    assert m.export_notes == []


def test_lidar_points_are_refused_with_what_to_map_instead(m, tmp_path):
    m.idDictList.append({"_is_cog": True, "name": "Points", "visible": "true", "_cog_layer": {
        "type": "lidar.points", "source": {"id": "x", "bounds": [-105, 40, -104, 41]}, "viz": {}, "name": "Points"}})
    with pytest.raises(ValueError, match="Points.*rasters"):
        exported(m, tmp_path)


def test_a_geodataframe_goes_on_the_map_in_degrees(m, tmp_path):
    gpd = pytest.importorskip("geopandas")
    g = gpd.GeoDataFrame({"category": ["minor", "major"]}, geometry=gpd.points_from_xy([-105.2, -105.1], [39.9, 39.95]),
                         crs=4326).to_crs(5070)
    m.addLayer(g, {"classProperty": "category", "class_values": ["minor", "major"],
                   "class_palette": ["ff9900", "ff0000"]}, "Gauges")
    _, doc = exported(m, tmp_path)
    (layer,) = doc["layers"]
    assert layer["type"] == "geojson"
    assert layer["source"]["geojson"]["features"][0]["geometry"]["coordinates"] == pytest.approx([-105.2, 39.9])
    assert doc["cog"] is None  # nothing here needs a server


def test_earth_engine_objects_are_not_read_as_tables(m):
    point = ee.Geometry.Point([-105, 40])
    assert not gv._is_vector_table(point) and not gv._is_vector_table(ee.FeatureCollection([ee.Feature(point)]))
    assert not gv._is_vector_table({"type": "Point", "coordinates": [0, 0]})


def test_an_xarray_grid_is_a_layer_and_a_time_lapse(m, tmp_path):
    xr = pytest.importorskip("xarray")
    lat, lon = np.arange(41, 39, -0.1), np.arange(-106, -104, 0.1)
    da = xr.DataArray(np.random.default_rng(0).random((3, lat.size, lon.size)), dims=("time", "lat", "lon"),
                      coords={"time": ["2024-01-01", "2024-01-02", "2024-01-03"], "lat": lat, "lon": lon}, name="snow")
    viz = {"min": 0, "max": 1, "palette": ["ffffff", "0000ff"]}
    m.addLayer(da, viz, "Grid")
    m.addTimeLapse(da, viz, "Days")
    _, doc = exported(m, tmp_path)
    grid, days = doc["layers"]
    assert grid["source"]["baked"]["tiles"] and len(days["source"]["frames"]) == 3


# ── testLayers: what a layer's service answered ──────────────────────────


def _esri(m):
    m.idDictList.append({"_is_esri": True, "name": "Flood zones", "url": "https://x/arcgis/rest/services/a/MapServer",
                         "viz": "{}"})
    (layer,) = m.testLayers()["layers"]
    return layer


def _answers(monkeypatch, *answers):
    import time
    import urllib.request
    asked = []

    class Ok:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(req, timeout=None):
        a = answers[min(len(asked), len(answers) - 1)]
        asked.append(req)
        if isinstance(a, Exception):
            raise a
        return Ok()

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(time, "sleep", lambda s: None)
    return asked


RESET = urllib.error.URLError(ConnectionResetError(10054, "forcibly closed by the remote host"))


def test_one_dropped_connection_is_asked_again(m, monkeypatch):
    asked = _answers(monkeypatch, RESET, None)
    layer = _esri(m)
    assert layer["status"] == "ok" and "warnings" not in layer and len(asked) == 2


def test_a_service_that_keeps_dropping_warns_and_stays_on_the_map(m, monkeypatch):
    """FEMA's server drops one in several connections; one drop took the flood
    zones off a map that the visitor's browser would have drawn."""
    _answers(monkeypatch, RESET)
    layer = _esri(m)
    assert layer["status"] == "ok" and "did not answer" in layer["warnings"][0]


@pytest.mark.parametrize("answer, says", [
    (urllib.error.HTTPError("u", 404, "Not Found", {}, None), "HTTP 404"),
    (urllib.error.HTTPError("u", 503, "Busy", {}, None), "HTTP 503"),
    (urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed")), "unreachable"),
])
def test_a_wrong_or_failing_service_is_still_an_error(m, monkeypatch, answer, says):
    _answers(monkeypatch, answer)
    layer = _esri(m)
    assert layer["status"] == "error" and says in layer["error"]


def test_a_layer_outside_the_opening_view_warns(m, cogs):
    from georest.view._map import bounds_of
    w, s, e, n = bounds_of(cogs["landcover"]["2019"])
    m.addLayer(cogs["landcover"]["2019"], {}, "Land cover")
    m.setCenter((w + e) / 2, (s + n) / 2, 12)
    (layer,) = m.testLayers()["layers"]
    assert "warnings" not in layer
    m.setCenter((w + e) / 2 + 20, (s + n) / 2, 12)
    (layer,) = m.testLayers()["layers"]
    assert layer["status"] == "ok" and "outside the view" in layer["warnings"][0]


def _raster(tmp_path, value, name="r.tif"):
    from rasterio.transform import from_origin

    from georest.cog import write_cog
    a = np.full((3, 256, 256), value, "float32")
    a[:, :3] += value / 10  # not one value throughout
    return write_cog(a, str(tmp_path / name), from_origin(-760000.0, 1990000.0, 30, 30), "EPSG:5070",
                     band_names=["red", "green", "blue"])


@pytest.mark.parametrize("value, warns", [(0.2, "at or below"), (9000, "above"), (1500, None)])
def test_a_raster_drawn_as_one_flat_color_warns(m, tmp_path, value, warns):
    """Reflectance of 0 to 1 drawn 0 to 3000: the map was solid black, and
    the layer test had passed it."""
    m.addLayer(_raster(tmp_path, value), {"bands": ["red", "green", "blue"], "min": 0, "max": 3000}, "Scene")
    (layer,) = m.testLayers()["layers"]
    assert layer["status"] == "ok"
    if warns is None:
        assert "warnings" not in layer
    else:
        assert warns in layer["warnings"][0] and "one flat" in layer["warnings"][0]


def test_a_service_layer_that_draws_only_closer_in_warns(m, monkeypatch):
    """FEMA's flood zones draw from zoom 14 in (minScale 36,112): a map
    opened at 12 was empty, with the layer named in its legend."""
    import io
    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=None: _Json({"minScale": 36111.909643}))

    class _Json(io.BytesIO):
        status = 200

        def __init__(self, body):
            super().__init__(json.dumps(body).encode())

    m.idDictList.append({"_is_esri": True, "name": "Flood zones", "url": "https://x/arcgis/rest/services/a/MapServer",
                         "viz": json.dumps({"esri": {"layers": "show:28"}})})
    m.setCenter(-95.37, 29.76, 12)
    (layer,) = m.testLayers()["layers"]
    assert layer["status"] == "ok" and "from zoom 14 in" in layer["warnings"][0] and "opens at zoom 12" in layer["warnings"][0]
    m.setCenter(-95.37, 29.76, 14)
    (layer,) = m.testLayers()["layers"]
    assert "warnings" not in layer
    m.mapCommandList = []  # nothing says where it opens: nothing to judge
    (layer,) = m.testLayers()["layers"]
    assert "warnings" not in layer


def _feature(geometry):
    return {"type": "Feature", "geometry": geometry, "properties": {}}


SQUARE = {"type": "Polygon", "coordinates": [[[-105, 40], [-104, 40], [-104, 41], [-105, 41], [-105, 40]]]}


@pytest.mark.parametrize("shapes, says", [
    ([None, None], "none of this layer's 2"),
    ([{"type": "MultiPolygon", "coordinates": []}], "none of this layer's 1"),
    ([], "has no features"),
    ([SQUARE, None, None], "2 of this layer's 3 features have no shape"),
    ([SQUARE, {"type": "GeometryCollection", "geometries": [SQUARE]}], None),
])
def test_features_with_no_shape_warn(m, shapes, says):
    """17 weather alerts, all issued for forecast zones, made an empty map
    that passed the layer check."""
    m.addLayer({"type": "FeatureCollection", "features": [_feature(g) for g in shapes]}, {}, "Alerts")
    r = m.testLayers()["layers"][0]
    assert r["status"] == "ok"
    assert (says in " ".join(r["warnings"])) if says else not r.get("warnings")


def test_geojson_outside_the_opening_view_warns(m):
    m.addLayer({"type": "FeatureCollection", "features": [_feature(SQUARE)]}, {}, "There")
    m.setCenter(-80, 25, 9)
    assert "outside the view" in m.testLayers()["layers"][0]["warnings"][0]


def _opens_on(m):
    return [c for c in m._build_document()["commands"] if c[0] in ("setCenter", "synchronousCenterObject")]


def test_a_map_nobody_centered_opens_on_its_layers(m, cogs):
    """A GeoTIFF link was a speck on a map of the whole United States."""
    m.addLayer(cogs["landcover"]["2019"], {}, "Land cover")
    w, s, e, n = m._build_document()["layers"][0]["source"]["bounds"]
    (name, box), = _opens_on(m)
    assert name == "synchronousCenterObject" and box["coordinates"][0][0] == [w, s] and box["coordinates"][0][2] == [e, n]


def test_the_view_that_was_asked_for_stays(m, cogs):
    m.addLayer(cogs["landcover"]["2019"], {}, "Land cover")
    m.setCenter(-100, 40, 5)
    assert _opens_on(m) == [["setCenter", -100, 40, 5]]


def test_a_map_of_one_point_opens_on_its_neighborhood(m):
    m.addLayer({"type": "FeatureCollection", "features": [_feature({"type": "Point", "coordinates": [-105, 40]})]}, {}, "Here")
    (_, box), = _opens_on(m)
    w, e = box["coordinates"][0][0][0], box["coordinates"][0][1][0]
    assert e - w == pytest.approx(0.01)


def test_layers_that_do_not_say_where_they_are_leave_the_default_view(m):
    m.addLayer(ee.Image(1), {"min": 0, "max": 1}, "One")
    assert _opens_on(m) == []


def test_geojson_colored_by_a_property_gets_its_legend(m):
    alerts = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": SQUARE, "properties": {"severity": s, "wind": w}} for s, w in (("Severe", 40), ("Minor", 10))]}
    m.addLayer(alerts, {"classProperty": "severity", "class_values": ["Severe", "Minor"],
                        "class_palette": ["d62728", "#ffd700"], "fillOpacity": 0.3, "opacity": 0.5}, "Alerts")
    m.addLayer(alerts, {"colorProperty": "wind"}, "Wind")
    classes, ramp = m._build_document()["layers"]
    assert classes["viz"]["legend"]["items"] == [{"label": "Severe", "color": "#d62728"}, {"label": "Minor", "color": "#ffd700"}]
    assert classes["viz"]["fillOpacity"] == 0.3 and 0.5 in (classes.get("opacity"), classes["viz"].get("opacity"))
    assert ramp["viz"]["legend"]["min"] == 10
    with pytest.raises(ValueError, match="not a property"):
        m.addLayer(alerts, {"classProperty": "severty", "class_values": ["Severe"], "class_palette": ["d62728"]}, "Typo")


@pytest.mark.parametrize("center, box", [
    (lambda m: m.setCenter(-105, 40, 9), (-105 - 360 / 512 * 2.5, -105 + 360 / 512 * 2.5)),
    (lambda m: m.centerObject([-106, 39, -104, 41]), (-105 - 360 / 256 * 2.5, -105 + 360 / 256 * 2.5)),
    (lambda m: m.centerObject([-106, 39, -104, 41], 9), (-105 - 360 / 512 * 2.5, -105 + 360 / 512 * 2.5)),
])
def test_the_view_a_map_opens_on(m, cogs, center, box):
    m.addLayer(cogs["landcover"]["2019"], {}, "Land cover")
    center(m)
    w, _, e, _ = gv._opens_over(m._build_document())
    assert (w, e) == pytest.approx(box)


def test_a_raster_much_larger_than_the_view_is_deep_around_it(m, tmp_path, monkeypatch):
    from georest.cog import write_cog
    from rasterio.transform import from_origin
    a = np.random.default_rng(0).integers(1, 250, (1, 3000, 3000)).astype("uint8")
    path = write_cog(a, str(tmp_path / "big.tif"), from_origin(-760000.0, 1990000.0, 30, 30), "EPSG:5070")
    monkeypatch.setattr(gv, "_EXPORT_BAKE_BYTES", 7_000_000)
    m.addLayer(path, {"min": 0, "max": 250, "palette": ["000000", "ffffff"]}, "Big")
    w, s, e, n = m._build_document()["layers"][0]["source"]["bounds"]
    m.setCenter((w + e) / 2, (s + n) / 2, 13)
    _, doc = exported(m, tmp_path)
    held = doc["layers"][0]["source"]["baked"]
    assert None in held["zooms"].values() and held["maxZoom"] > max(int(z) for z, part in held["zooms"].items() if part is None)
    assert any("'Big' is in detail around where the map opens" in x for x in m.export_notes)


def test_a_layer_too_large_with_every_field_says_which_it_lost(m, tmp_path, monkeypatch):
    gpd = pytest.importorskip("geopandas")
    from shapely.geometry import Point
    from geeViz import geeView
    path = tmp_path / "wells.gpkg"
    n = 400
    gpd.GeoDataFrame({"depth": range(n), "log": ["sand clay " * 60] * n},
                     geometry=[Point(-105 + i / 1e4, 40) for i in range(n)], crs=4326).to_file(path)
    monkeypatch.setattr(geeView, "_EXPORT_BAKE_BYTES", 120_000)
    m.addLayer(str(path), {"serve": True, "colorProperty": "depth", "min": 0, "max": n, "palette": ["fff", "000"]}, "Wells")
    m.export_html(str(tmp_path / "map.html"))
    (note,) = m.export_notes
    assert "'Wells'" in note and "does not show log." in note and "outFields" in note
