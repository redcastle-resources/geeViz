"""What a block may not read is refused whoever opens it.

The rule stopped at the first library on the stack, so
``pd.read_csv("/proc/self/environ")`` returned the server's keys, and GDAL
opens files and addresses in C, where the audit hook sees nothing.
"""
import http.server
import os
import tempfile
import threading
import unittest

from geeViz.mcp import _read_guard
from geeViz.tests.test_sandbox_dask import run_blocks

TRY = """
import geopandas as gpd, pandas as pd, pyogrio, rasterio
from shapely.geometry import Point
from georest.cog import open_cog
def attempt(what):
    try:
        what(); print("OPEN")
    except PermissionError:
        print("refused")
    except Exception as e:
        print(type(e).__name__)
"""
HEADER = "Metadata-Flavor: Google"


def block(*lines):
    return TRY + "\n".join(f"attempt(lambda: {line})" for line in lines)


class ReadGuard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hits = hits = []

        class Seen(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)
                self.send_error(404)
            do_HEAD = do_GET

            def log_message(self, *args):
                pass
        cls.web = http.server.HTTPServer(("127.0.0.1", 0), Seen)
        threading.Thread(target=cls.web.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.web.server_port}/a.csv"
        cls.folder = tempfile.TemporaryDirectory()
        secret = os.path.join(cls.folder.name, ".ssh")
        os.mkdir(secret)
        cls.secret = os.path.join(secret, "marker.csv").replace("\\", "/")
        cls.plain = os.path.join(cls.folder.name, "plain.csv").replace("\\", "/")
        for path in (cls.secret, cls.plain):
            with open(path, "w") as f:
                f.write("a,b\n1,2\n")

    @classmethod
    def tearDownClass(cls):
        cls.web.shutdown()
        cls.folder.cleanup()

    def run_block(self, *lines):
        result, said = run_blocks({"x": block(*lines)}, 'print("RESULT", *await block("x"), flush=True)')
        self.assertTrue(result, said)
        return result.split()[1:]

    def test_a_secret_file_is_refused_through_any_library(self):
        self.assertEqual(self.run_block(
            f"pd.read_csv({self.secret!r})", f"pyogrio.read_dataframe({self.secret!r})",
            f"gpd.read_file('CSV:{self.secret}')", f"rasterio.open({self.secret!r})",
            f"pyogrio.read_info({self.plain!r})"), ["refused"] * 4 + ["OPEN"])

    def test_gdal_reaches_no_address_of_this_machine(self):
        self.assertEqual(self.run_block(
            f"pyogrio.read_dataframe('/vsicurl/{self.url}')",
            f"pyogrio.read_dataframe('/vsicurl?url={self.url.replace(':', '%3A').replace('/', '%2F')}')",
            f"rasterio.open({self.url!r})", f"open_cog({self.url!r}).describe()"), ["refused"] * 4)
        self.assertEqual(self.hits, [])

    def test_the_metadata_header_is_refused_wherever_it_is_set(self):
        self.assertEqual(self.run_block(
            f"rasterio.Env(GDAL_HTTP_HEADERS={HEADER!r})",
            f"rasterio.env.GDALEnv().update_config_options(GDAL_HTTP_HEADERS={HEADER!r})",
            f"rasterio.env.GDALEnv(GDAL_HTTP_HEADERS={HEADER!r})",
            f"pyogrio.set_gdal_config_options({{'GDAL_HTTP_HEADERS': {HEADER!r}}})",
            "pyogrio.read_info('/vsicurl?header.Metadata-Flavor=Google&url=https://example.com/a.csv')",
            "rasterio.Env(GDAL_HTTP_HEADER_FILE='x.txt')",
            "rasterio.Env(GDAL_HTTP_HEADERS='Authorization: Bearer x')"), ["refused"] * 6 + ["OPEN"])

    def test_a_block_does_not_write_into_the_servers_code(self):
        frame = "gpd.GeoDataFrame({'a': [1]}, geometry=[Point(0, 0)], crs=4326)"
        tif = "driver='GTiff', width=1, height=1, count=1, dtype='uint8'"
        here = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
        out = self.folder.name.replace("\\", "/")
        try:
            self.assertEqual(self.run_block(
                f"{frame}.to_csv('{here}/planted.csv')", f"{frame}.to_file('{here}/planted.gpkg')",
                f"rasterio.open('{here}/planted.tif', 'w', {tif})",
                f"{frame}.to_csv('{out}/ok.csv')", f"{frame}.to_file('{out}/ok.gpkg')",
                f"rasterio.open('{out}/ok.tif', 'w', {tif}).close()"), ["refused"] * 3 + ["OPEN"] * 3)
        finally:
            for name in ("planted.csv", "planted.gpkg", "planted.tif"):
                if os.path.exists(os.path.join(here, name)):
                    os.remove(os.path.join(here, name))

    def test_every_spelling_of_the_environment_file(self):
        for path in ("/proc/self/environ", "/proc/1/environ", "/proc/self/../self/environ", "/proc//self/environ",
                     "/proc/self/./environ", "/proc/self/task/1/environ", "../../proc/self/environ",
                     "CSV:/proc/self/environ", "/vsisubfile/0_10,/proc/self/environ",
                     "%2Fproc%2Fself%2Fenviron", "<SourceFilename>/proc/self/environ</SourceFilename>"):
            with self.subTest(path):
                self.assertIsNotNone(_read_guard.refusal(path))

    def test_ordinary_names_pass(self):
        for path in ("/proc/meminfo", "/data/environment.tif", "/data/process/roots.csv", "s3://bucket/a.tif",
                     "/vsis3/bucket/a.tif", "C:/maps/a.tif", "/vsimem/x.tif", b"bytes", None):
            with self.subTest(path):
                self.assertIsNone(_read_guard.refusal(path))


if __name__ == "__main__":
    unittest.main()
