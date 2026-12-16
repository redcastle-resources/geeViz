"""run_code drops an import that would replace a name it provides (``ee``,
``Map``), and only that name: the rest of the line went with it, so
``import pandas as pd, shapely, ee`` left shapely undefined."""
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Runs blocks through run_code in a fresh process with the sandbox on.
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

async def main():
{body}

asyncio.run(main())
"""


def run_blocks(blocks, body):
    """What the body printed as RESULT, and everything the process said."""
    code = HARNESS.format(root=REPO_ROOT, blocks=blocks,
                          body=textwrap.indent(textwrap.dedent(body), "    "))
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "harness.py")
        with open(path, "w", encoding="utf-8") as f:
            f.write(code)
        done = subprocess.run([sys.executable, path], capture_output=True, text=True,
                              timeout=180, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    said = (done.stdout or "") + (done.stderr or "")
    return "\n".join(line for line in said.splitlines() if line.startswith("RESULT")), said[-3000:]


BLOCKS = {
    "mixed": "import pandas as pd, shapely, ee\nprint(shapely.Point(1, 2).x, ee.__name__)",
    "only": "from geeViz import geeView as Map\nprint(hasattr(Map, 'addLayer'), 'module' in str(type(Map)))",
}


class ImportLines(unittest.TestCase):
    def test_the_other_names_on_the_line_stay(self):
        result, said = run_blocks(BLOCKS, 'print("RESULT", *await block("mixed"), flush=True)')
        self.assertIn("RESULT 1.0 ee", result, said)

    def test_the_map_is_not_replaced_by_the_module(self):
        result, said = run_blocks(BLOCKS, 'print("RESULT", *await block("only"), flush=True)')
        self.assertIn("RESULT True False", result, said)


if __name__ == "__main__":
    unittest.main()
