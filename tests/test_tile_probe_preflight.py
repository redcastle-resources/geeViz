"""A layer whose tiles Earth Engine refuses to draw must not validate.

From an AskTerra model benchmark (vegetation timing over a California
rectangle, MODIS MOD13Q1 NDVI): three chats built a four-class map through
``ndvi.gte(composite.multiply(0.9)).unmask(0)``. ``getMapId`` succeeded,
the visibility sample found pixels, ``map_control(export)`` printed PASS,
and every tile in the browser came back HTTP 400 "Can't transform
(0.0,0.0)". Each chat told the user the map was showing; it was blank.

``testLayers`` now fetches one real tile where the map opens and fails the
layer when Earth Engine refuses it. A slow tile says nothing.
"""
import pytest

from geeViz.tests.test_empty_layer_warning import _ee_ok, _gv


def _row(m, name):
    return next(r for r in m.testLayers()["layers"] if r["name"] == name)


def _modis_case():
    import ee
    ndvi = ee.Image("MODIS/061/MOD13Q1/2021_05_25").select("NDVI")
    peak = (ee.ImageCollection("MODIS/061/MOD13Q1")
            .filterDate("2021-04-07", "2021-10-01").select("NDVI").max())
    near_peak = ndvi.gte(peak.multiply(0.9))
    return near_peak, ee.Geometry.BBox(-120.65, 36.25, -120.10, 36.70)


def test_layer_whose_tiles_fail_is_an_error():
    if not _ee_ok():
        pytest.skip("Earth Engine not reachable")
    near_peak, area = _modis_case()
    m = _gv().mapper()
    m.addLayer(near_peak.unmask(0), {"min": 0, "max": 1}, "blank in the browser")
    m.addLayer(near_peak.unmask(0, False), {"min": 0, "max": 1}, "draws")
    m.centerObject(area, 10)
    bad = _row(m, "blank in the browser")
    assert bad["status"] == "error"
    assert "refused to draw a tile" in bad["error"]
    assert "unmask(value, False)" in bad["error"]  # the fix, named
    assert _row(m, "draws")["status"] == "ok"


def test_no_view_means_no_tile_probe():
    """Without a center there is no tile to pick; getMapId alone decides."""
    if not _ee_ok():
        pytest.skip("Earth Engine not reachable")
    near_peak, _ = _modis_case()
    m = _gv().mapper()
    m.addLayer(near_peak.unmask(0), {"min": 0, "max": 1}, "unknown view")
    assert _row(m, "unknown view")["status"] == "ok"
