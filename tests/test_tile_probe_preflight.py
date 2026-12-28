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


class _Http(Exception):
    """What googleapiclient raises: Earth Engine re-raises it as an
    EEException carrying only the message, so the status is on __context__."""
    def __init__(self, status):
        super().__init__(status)
        self.status_code = status


def _from_earth_engine(message, status=None):
    import ee
    try:
        try:
            if status is not None:
                raise _Http(status)
            raise ee.EEException(message)
        except _Http:
            raise ee.EEException(message)
    except ee.EEException as e:
        return e


@pytest.mark.parametrize("error, busy", [
    (("Can't transform (0.0,0.0)", 400), False),
    (("Can't transform (500.0, 0.0)", 400), False),   # a number is not a status
    (("Image.select: Band 'x' not found.", None), False),
    (("User memory limit exceeded.", 400), True),
    (("Too many input pixels per output pixel. Need 2049, but only 2048 allowed.", 400), False),
    (("Too many concurrent aggregations.", 429), True),
    (("Service Unavailable", 503), True),
    (("Too Many Requests", 429), True),
    (ConnectionResetError(10054, "An existing connection was forcibly closed"), True),
    (TimeoutError("The read operation timed out"), True),
])
def test_only_a_refusal_from_earth_engine_fails_the_layer(error, busy):
    """A busy server or a dropped connection says nothing about the layer."""
    e = _from_earth_engine(*error) if isinstance(error, tuple) else error
    text, said_busy = _gv()._tile_failure(e)
    assert said_busy is busy and text


def test_the_tile_probed_is_the_one_the_map_opens_on():
    gv = _gv()
    assert gv._opening_tile((-120.65, 36.25, -120.10, 36.70), 10)[2] == 10
    assert gv._opening_tile((-110.0, 40.0, -105.0, 40.02))[2] == 8        # wide: fits its width
    assert gv._opening_tile((-105.01, 38.0, -104.99, 43.0))[2] <= 7       # tall: fits its height
    x, y, z = gv._opening_tile((-0.5, 89.0, 0.5, 89.5), 3)
    assert 0 <= x < 8 and 0 <= y < 8


def test_a_map_centered_on_a_point_is_probed_too():
    """setCenter records a point, not a box: judged at its zoom."""
    if not _ee_ok():
        pytest.skip("Earth Engine not reachable")
    near_peak, _ = _modis_case()
    m = _gv().mapper()
    m.addLayer(near_peak.unmask(0), {"min": 0, "max": 1}, "blank in the browser")
    m.setCenter(-120.375, 36.475, 10)
    assert _row(m, "blank in the browser")["status"] == "error"
