"""A vector the browser draws (layerType geeVector) reaches it in degrees.

The browser reads a geeVector layer's coordinates as longitude and latitude.
sal.simple_buffer returns a square in EPSG:3857, in metres: added as a
geeVector it was drawn nowhere, with no error, while its legend entry stayed
(a "200 km Radius" layer in a chat, 2026-12-28). Needs Earth Engine.
"""
import json

import pytest

import geeViz.geeView as gv
import geeViz.getSummaryAreasLib as sal

ee = gv.ee


def _sent(m):
    """The GeoJSON the browser gets for the last layer."""
    item = m.idDictList[-1]["item"]
    return ee.deserializer.decode(json.loads(item)).getInfo()


def test_a_square_in_metres_is_sent_in_degrees():
    m = gv.mapper()
    square = sal.simple_buffer(ee.Geometry.Point([-118.24, 34.05]), size=200000)
    m.addLayer(square, {"layerType": "geeVector"}, "square")
    ring = _sent(m)["features"][0]["geometry"]["coordinates"][0]
    for lon, lat in ring:
        assert -125 < lon < -111 and 31 < lat < 37, (lon, lat)


def test_a_layer_drawn_by_earth_engine_is_left_as_it_was():
    m = gv.mapper()
    square = sal.simple_buffer(ee.Geometry.Point([-118.24, 34.05]), size=200000)
    m.addLayer(square, {}, "square")
    assert "Feature.transform" not in m.idDictList[-1]["item"]
