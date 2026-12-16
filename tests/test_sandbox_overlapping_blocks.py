"""The sandbox's audit hook guards every block for as long as it runs.

Chats share one server process. The hook was switched by a module-level True
and False, so the first block to finish switched it off for every other one
still running, and a thread left behind by a finished block ran without it.

The probe is georest asking for a closed port of this machine: refused by name
while the guard is on, an ordinary network error when it is off.
"""
import unittest

from geeViz.tests.test_sandbox_dask import run_blocks

PROBE = """
from georest.esri import _http
import time
def probe(tag):
    try:
        _http.fetch_json("http://127.0.0.1:9/x", timeout=2)
        print(tag, "connected")
    except BaseException as e:
        print(tag, "guarded" if "may not connect" in str(e) else "OPEN")
"""

BLOCKS = {
    "one": "print(1)",
    "slow": PROBE + "probe('before')\ntime.sleep(6)\nprobe('after')",
    "quick": "print('quick done')",
    "fails": "1/0",
    "threads": PROBE + """
from concurrent.futures import ThreadPoolExecutor
seen = []
def later():
    time.sleep(3)
    try:
        _http.fetch_json("http://127.0.0.1:9/x", timeout=2)
    except BaseException as e:
        seen.append(str(e))
own = ThreadPoolExecutor(1)
own.submit(later)
library = ThreadPoolExecutor(1)
library.submit(time.sleep, 3)
direct = library.submit(_http.fetch_json, "http://127.0.0.1:9/x", timeout=2)
""",
    "threads_after": ("print(['may not connect' in s for s in seen],"
                      " 'may not connect' in str(direct.exception()))"),
}

class OverlappingBlocks(unittest.TestCase):
    def test_a_block_stays_guarded_when_another_finishes(self):
        result, said = run_blocks(BLOCKS, """
            await block("one")
            slow, quick = await asyncio.gather(block("slow"), after(2, "quick", "b"))
            print("RESULT", *slow, *quick, flush=True)
        """)
        self.assertIn("before guarded after guarded quick done", result, said)

    def test_a_thread_left_behind_is_still_guarded(self):
        result, said = run_blocks(BLOCKS, """
            await block("threads")
            await asyncio.sleep(7)
            print("RESULT", *await block("threads_after"), flush=True)
        """)
        self.assertIn("RESULT [True] True", result, said)

    def test_the_count_comes_back_to_zero(self):
        result, said = run_blocks(BLOCKS, """
            await block("one")
            await asyncio.gather(*[block("one", "s%d" % i) for i in range(4)], block("fails"))
            print("RESULT", srv._audit_user_code_active, flush=True)
        """)
        self.assertIn("RESULT 0", result, said)


if __name__ == "__main__":
    unittest.main()
