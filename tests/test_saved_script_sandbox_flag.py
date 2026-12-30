"""A saved script runs when the sandbox is switched on after import.

The agent's web server runs saved scripts in its own process: it imports
this module (no ``--sandbox`` on its command line, so the module-level
sandbox setup is skipped) and then sets ``_SANDBOX_ENABLED = True``. The
read guard was imported only by that skipped setup, so every saved script
died before its first line with ``NameError: name '_read_guard' is not
defined``, reported as "Script executed successfully (no output)" (Ask
FIA prod, 2026-12-29).
"""
import asyncio
import json

import geeViz.mcp.server as srv


def test_a_saved_script_runs_with_the_sandbox_turned_on_after_import(monkeypatch):
    monkeypatch.setattr(srv, "_SANDBOX_ENABLED", True)
    out = json.loads(asyncio.run(srv.run_saved_script(
        code="answer = 6 * 7\nanswer", timeout=60, reset=True,
        session_id="test_saved_script_flag", ctx=None)))
    assert out.get("result") == 42, out
    assert "Exception in thread" not in (out.get("stderr") or ""), out


def test_a_block_that_dies_before_its_code_reports_the_whole_error(monkeypatch):
    """The thread's error is in stderr in full, ending in its message."""
    def broken(step):
        raise RuntimeError("the block could not start: a named cause")
    monkeypatch.setattr(srv, "_audit_block", broken)
    out = json.loads(asyncio.run(srv.run_code(
        code="1", timeout=60, reset=True, session_id="test_block_dies", ctx=None)))
    err = (out.get("stderr") or "") + (out.get("error") or "")
    assert "RuntimeError: the block could not start: a named cause" in err, out
