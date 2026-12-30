"""save_file writes text exactly as it is given.

pandas ends each CSV line with os.linesep, so on Windows
``df.to_csv(index=False)`` returns "\\r\\n" endings. Written through a
text-mode file, each "\\n" became "\\r\\n" again: "\\r\\r\\n", which Excel
reads as a blank row after every record. (On Linux neither step adds a
"\\r", so these tests only catch the fault on Windows.)
"""
import pytest

import geeViz.mcp.server as srv


@pytest.mark.parametrize("text", ["a,b\r\n1,2\r\n", "a,b\n1,2\n", "caf\u00e9,\u2265\n"])
def test_text_is_written_byte_for_byte(tmp_path, text):
    path = srv._safe_write_file("t.csv", text, output_dir=str(tmp_path))
    with open(path, "rb") as f:
        assert f.read() == text.encode("utf-8")


def test_a_pandas_csv_has_no_blank_rows(tmp_path):
    pd = pytest.importorskip("pandas")
    csv = pd.DataFrame({"a": [1, 2], "b": ["x", "y"]}).to_csv(index=False)
    path = srv._safe_write_file("t.csv", csv, output_dir=str(tmp_path))
    with open(path, "rb") as f:
        data = f.read()
    assert b"\r\r\n" not in data
    assert b"" not in data.splitlines()


def test_bytes_are_untouched(tmp_path):
    raw = b"\x89PNG\r\n\x1a\n\r\r\n"
    path = srv._safe_write_file("t.png", raw, output_dir=str(tmp_path))
    with open(path, "rb") as f:
        assert f.read() == raw
