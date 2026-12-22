"""``geeviz``: georest's terminal chat with the geeViz tools first.

``geeviz chat`` is ``georest chat`` with geeViz's MCP server attached ahead
of georest's: run_code with Earth Engine and geeViz, inspect_asset for Earth
Engine ids (and, through georest, everything else), maps in geeView, and
geeViz's skills. Install with ``pip install "geeViz[chat]"``, then
``geeviz login`` (a chat model) and ``geeviz login google`` (Earth Engine).

The loop, sign-in, sessions and help are georest's (georest.chat); this
module only registers the profile.
"""
from __future__ import annotations

import sys

#: what geeViz's tools read: Google and Earth Engine sign-in, the maps key,
#: and the data credentials georest's clients use inside run_code. Never a
#: chat model's key (georest.chat.servers refuses those whatever is listed).
GEEVIZ_KEYS = ("GOOGLE_APPLICATION_CREDENTIALS", "GOOGLE_CLOUD_PROJECT", "CLOUDSDK_CONFIG", "GEE_PROJECT",
               "EE_PROJECT", "EARTHENGINE_TOKEN", "GOOGLE_MAPS_API_KEY", "GOOGLE_MAPS_PLATFORM_API_KEY",
               "EARTHDATA_TOKEN", "USGS_API_KEY", "GEOREST_ESRI_TOKEN", "GEOREST_ESRI_PORTAL",
               "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AWS_PROFILE", "AWS_REGION",
               "AZURE_STORAGE_ACCOUNT_NAME", "AZURE_STORAGE_ACCOUNT_KEY", "AZURE_STORAGE_CONNECTION_STRING")


def geeviz_server():
    """geeViz's MCP server, on this machine (not sandboxed: run_code asks
    before it runs, and local files are the point of a local chat)."""
    from georest.chat.servers import ServerSpec
    return ServerSpec("geeviz", [sys.executable, "-m", "geeViz.mcp.server", "--no-sandbox"], GEEVIZ_KEYS,
                      required=True, env={"MPLBACKEND": "Agg"})


def _servers():
    from georest.chat.servers import georest_server
    return [geeviz_server(), georest_server()]


def register() -> None:
    """Add the ``geeviz`` chat profile to georest.chat."""
    from georest.chat.agent import register_profile
    register_profile("geeviz", _servers, ["model", "google"])


def main(argv=None) -> int:
    """The ``geeviz`` command (chat, login, logout, auth, help)."""
    try:
        from georest.chat import cli as _cli
    except ImportError:
        print('geeviz chat needs georest 0.8 or newer: pip install -U "geeViz[chat]"', file=sys.stderr)
        return 1
    register()
    return _cli.main(argv, profile="geeviz")


if __name__ == "__main__":
    sys.exit(main())
