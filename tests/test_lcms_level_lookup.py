"""examples/lcmsLevelLookup.py matches LCMS v2025-11.

The finest level of each product's table must be the asset's own classes:
the LCMS levels notebook remaps 2025-11 imagery with it, and a table from an
older release (five Change classes) leaves most of the 16 classes unmapped.
The asset stores its class properties as comma-joined strings, copied here
from projects/gtac-data-publish/assets/LCMS/Product_Version/2025-11.
"""
import pytest

from geeViz.examples import lcmsLevelLookup as ll

ASSET_2025_11 = {
    "Change_class_values": "1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16",
    "Change_class_names": (
        "Wind,Hurricane,Snow or Ice Transition,Desiccation,Inundation,Prescribed Fire,Wildfire,"
        "Mechanical Land Transformation,Tree Removal,Defoliation,Southern Pine Beetle,"
        "Insect, Disease, or Drought Stress,Other Loss,Vegetation Successional Growth,Stable,"
        "Non-Processing Area Mask"),
    "Change_class_palette": (
        "ff09f3,541aff,e4f5fd,cc982e,0adaff,a10018,d54309,fafa4b,afde1c,ffc80d,a64c28,f39268,"
        "c291d5,00a398,3d4551,1b1716"),
    "Land_Cover_class_values": "1,2,3,4,5,6,7,8,9,10,11,12,13,14,15",
    "Land_Cover_class_names": (
        "Trees,Tall Shrubs & Trees Mix (AK Only),Shrubs & Trees Mix,Grass/Forb/Herb & Trees Mix,"
        "Barren & Trees Mix,Tall Shrubs (AK Only),Shrubs,Grass/Forb/Herb & Shrubs Mix,"
        "Barren & Shrubs Mix,Grass/Forb/Herb,Barren & Grass/Forb/Herb Mix,Barren or Impervious,"
        "Snow or Ice,Water,Non-Processing Area Mask"),
    "Land_Cover_class_palette": (
        "004e2b,009344,61bb46,acbb67,8b8560,cafd4b,f89a1c,8fa55f,bebb8e,e5e98a,ddb925,893f54,"
        "e4f5fd,00b6f0,1b1716"),
    "Land_Use_class_values": "1,2,3,4,5,6",
    "Land_Use_class_names": "Agriculture,Developed,Forest,Other,Rangeland or Pasture,Non-Processing Area Mask",
    "Land_Use_class_palette": "fbff97,e6558b,004e2b,9dbac5,a6976a,1b1716",
}


def test_classLists_keeps_a_name_with_commas_whole():
    values, names, palette = ll.classLists(ASSET_2025_11, "Change")
    assert len(values) == len(names) == len(palette) == 16
    assert dict(zip(values, names))[12] == "Insect, Disease, or Drought Stress"
    assert dict(zip(values, names))[13] == "Other Loss"


def test_classLists_refuses_mismatched_lists():
    with pytest.raises(ValueError, match="2 values, 3 names"):
        ll.classLists({"X_class_values": "1,2", "X_class_names": "a,b,c", "X_class_palette": "f,0"}, "X")


@pytest.mark.parametrize("band", ["Change", "Land_Cover", "Land_Use"])
def test_the_finest_level_is_the_2025_11_asset(band):
    finest = max(ll.product_levels[band])
    table = sorted(v for k, v in ll.all_lookup[band].items() if len(k.split("-")) == finest)
    values, names, palette = ll.classLists(ASSET_2025_11, band)
    assert [v for v, _, _ in table] == values
    assert [n for _, _, n in table] == names
    assert [c.lower() for _, c, _ in table] == palette


@pytest.mark.parametrize("band", ["Change", "Land_Cover", "Land_Use"])
def test_every_2025_11_class_is_remapped_at_every_level(band):
    values = ll.classLists(ASSET_2025_11, band)[0]
    for level in ll.product_levels[band]:
        remap = ll.getLevelNRemap(level, bandName=band)
        assert sorted(remap["remap_from"]) == values, (band, level)
