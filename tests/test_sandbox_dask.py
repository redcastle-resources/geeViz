"""dask works in the sandbox, which refuses every unpickle.

dask names its work by pickling it, then unpickles the result only to see that
it can: ``xr.open_zarr(url)`` could not be computed or mapped.
"""
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

BLOCKS = {
    "dask": """
import xarray as xr, numpy as np
da = xr.DataArray(np.arange(12.0).reshape(3, 4), dims=("y", "x")).chunk({"x": 2})
print(float(da.mean().values), da.compute().shape)
""",
    "unpickle": """
import pandas as pd
f = pd.compat.pickle_compat.loads
print("loaded", f(b"cdatetime\\ndate\\n."))
""",
}

HARNESS = """
import sys
sys.argv = ["harness", "--sandbox"]
sys.path.insert(0, {root!r})
import asyncio, json
import geeViz.mcp.server as srv
BLOCKS = {blocks!r}

async def block(name, session="a"):
    out = json.loads(await srv.run_code(BLOCKS[name], session_id=session))
    return ((out.get("stdout") or "") + str(out.get("error") or "")).split()

async def after(seconds, name, session):
    await asyncio.sleep(seconds)
    return await block(name, session)

async def main():
{body}

asyncio.run(main())
"""


def run_blocks(blocks, body):
    """What the body printed as RESULT, and everything the process said."""
    code = HARNESS.format(root=REPO_ROOT, blocks=blocks,
                          body=textwrap.indent(textwrap.dedent(body), "    "))
    # From a file: the guard takes code compiled from a string for a block's own.
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "harness.py")
        with open(path, "w", encoding="utf-8") as f:
            f.write(code)
        done = subprocess.run([sys.executable, path], capture_output=True, text=True,
                              timeout=180, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    said = (done.stdout or "") + (done.stderr or "")
    return "\n".join(line for line in said.splitlines() if line.startswith("RESULT")), said[-3000:]


class DaskUnderTheSandbox(unittest.TestCase):
    def test_a_dask_array_computes(self):
        try:
            import dask.array  # noqa: F401
            import xarray  # noqa: F401
        except ImportError:
            self.skipTest("dask and xarray are not installed")
        result, said = run_blocks(BLOCKS, """
            print("RESULT", *await block("dask"), flush=True)
        """)
        self.assertIn("RESULT 5.5 (3, 4)", result, said)

    def test_unpickling_is_still_refused(self):
        result, said = run_blocks(BLOCKS, """
            print("RESULT", *await block("unpickle"), flush=True)
        """)
        self.assertIn("unpickling is blocked", result, said)


if __name__ == "__main__":
    unittest.main()
