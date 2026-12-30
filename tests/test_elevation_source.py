"""The DEM helpers accept the 3DEP collection, which replaced the deprecated
USGS/3DEP/10m image, and keep its 10 m grid.

A mosaic of a collection has a 1 degree default projection, so slope and
focal means computed from it come out at about 111 km unless the mosaic is
given the collection's own projection. These tests need Earth Engine and
skip without it.
"""
import pytest

ee = pytest.importorskip("ee")


@pytest.fixture(scope="module")
def initialized():
    try:
        import geeViz.geeView  # noqa: F401  (initializes Earth Engine)
        ee.Number(1).getInfo()
    except Exception as e:  # pragma: no cover - environment dependent
        pytest.skip(f"Earth Engine unavailable: {e}")


def _scale(img):
    return ee.Image(img).projection().nominalScale().getInfo()


def test_getImagesLib_elevation_from_a_collection_id_keeps_its_10m_grid(initialized):
    from geeViz import getImagesLib as gil
    assert _scale(gil.elevationImage("USGS/3DEP/10m_collection")) < 20


def test_getImagesLib_elevation_from_a_collection_object_keeps_its_grid(initialized):
    from geeViz import getImagesLib as gil
    assert _scale(gil.elevationImage(ee.ImageCollection("USGS/3DEP/10m_collection"))) < 20


def test_getImagesLib_elevation_passes_an_image_through(initialized):
    from geeViz import getImagesLib as gil
    assert _scale(gil.elevationImage("USGS/SRTMGL1_003")) < 40


def test_fuels_terrain_from_the_3dep_collection_keeps_its_10m_grid(initialized):
    from geeViz.fireLib import fuels
    assert _scale(fuels.terrain_layers().select("slope")) < 20


def test_simpleWaterMask_defaults_to_the_3dep_collection():
    import inspect
    from geeViz import getImagesLib as gil
    default = inspect.signature(gil.simpleWaterMask).parameters["elevationImagePath"].default
    assert default == "USGS/3DEP/10m_collection"
