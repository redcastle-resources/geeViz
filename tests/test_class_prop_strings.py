"""Class properties stored as one comma-joined string, as LCMS 2025-11 stores them.

The separator is a bare comma; a comma inside a class name is followed by a
space ("Insect, Disease, or Drought Stress" is one name). Split on every
comma and the change band reads 18 names for 16 values, so every class after
that one is labeled with its neighbor's name.
"""
from geeViz.outputLib import charts

# Copied from projects/gtac-data-publish/assets/LCMS/Product_Version/2025-11
LCMS_CHANGE_NAMES = (
    "Wind,Hurricane,Snow or Ice Transition,Desiccation,Inundation,Prescribed Fire,Wildfire,"
    "Mechanical Land Transformation,Tree Removal,Defoliation,Southern Pine Beetle,"
    "Insect, Disease, or Drought Stress,Other Loss,Vegetation Successional Growth,Stable,"
    "Non-Processing Area Mask"
)
LCMS_CHANGE_VALUES = "1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16"


def test_a_name_with_commas_and_spaces_stays_one_name():
    names = charts._normalize_class_prop(LCMS_CHANGE_NAMES)
    assert len(names) == 16
    assert names[11] == "Insect, Disease, or Drought Stress"
    assert names[12] == "Other Loss"


def test_names_line_up_with_values():
    names = charts._normalize_class_prop(LCMS_CHANGE_NAMES)
    values = charts._normalize_class_prop(LCMS_CHANGE_VALUES, as_int=True)
    assert dict(zip(values, names))[13] == "Other Loss"


def test_lists_pass_through_unchanged():
    assert charts._normalize_class_prop(["Insect, Disease", "Wind"]) == ["Insect, Disease", "Wind"]
