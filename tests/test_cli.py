"""geeviz chat: georest's chat with the geeViz (Earth Engine) tools first."""
import pytest

pytest.importorskip("georest.chat.cli")
from geeViz import cli  # noqa: E402


def test_help_names_geeviz(capsys):
    assert cli.main(["--help"]) == 0
    out = capsys.readouterr().out
    assert "geeviz chat" in out and "usage: geeviz" in out


def test_profile_servers_geeviz_first():
    from georest.chat.agent import PROFILES
    cli.register()
    servers = PROFILES["geeviz"]["servers"]()
    assert [s.name for s in servers] == ["geeviz", "georest"]
    assert PROFILES["geeviz"]["required_logins"] == ["model", "google"]
    gv = servers[0]
    assert gv.command[1:3] == ["-m", "geeViz.mcp.server"]
    assert "GEE_PROJECT" in gv.env_keys and "GEMINI_API_KEY" not in gv.env_keys


def test_typo_suggests(capsys):
    assert cli.main(["chta"]) == 2
    assert 'Did you mean "chat"?' in capsys.readouterr().err
