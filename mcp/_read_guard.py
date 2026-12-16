"""What a run_code block may not read or write, by any route.

The sandbox's audit hook sees files and sockets that Python opens. It took the
first library on the stack as proof of good intent, so
``pd.read_csv("/proc/self/environ")`` returned the server's keys; and GDAL
(rasterio, pyogrio) opens files and addresses in C, which raises no audit event
at all. Both ask :func:`refusal` now.

A guard, not a boundary: Python in this process can always be taken further.
What holds is that the process has nothing worth taking: start it without the
web app's secrets, as a user and a service account that can do little.
"""
from __future__ import annotations

import functools
import os
import re
import sys
from urllib.parse import unquote

#: Never a data file, whoever opens it.
_SECRET = re.compile(
    r"/proc/[^\s\"'<>]*?\b(?:environ|mem|root|cwd|fd)\b|/sys/kernel/|/dev/k?mem\b"
    r"|/etc/(?:g?shadow|sudoers|ssh/)|/\.(?:ssh|gnupg|aws)/|/\.docker/config\.json|/\.netrc|\.pgpass"
    r"|/\.env\b|service-account")
#: The headers Google's metadata service wants before it hands out the
#: server's own access token.
_METADATA_HEADER = re.compile(r"metadata-(?:flavor|request)")
_URL = re.compile(r"https?://[^\s\"'<>&]+")


def _plain(text: str) -> str:
    text = unquote(unquote(text)).replace("\\", "/").lower()
    return text


def _squeeze(path: str) -> str:
    """``path`` without the detours that spell the same file differently."""
    was = None
    while path != was:
        was, path = path, re.sub(r"/[^/]+/\.\./", "/", re.sub(r"/(?:\./)+|/{2,}", "/", path))
    return path


def secret_file(path) -> bool:
    """Whether ``path`` (or the file a link there leads to) is one of those."""
    text = os.fsdecode(path) if isinstance(path, (bytes, os.PathLike)) else str(path)
    if _SECRET.search(_squeeze(_plain(text))):
        return True
    try:
        return bool(_SECRET.search(os.path.realpath(text).replace("\\", "/").lower()))
    except (OSError, ValueError):
        return False


def code_file(path, outputs: str) -> bool:
    """Whether ``path`` is inside what this server runs from: its packages and
    the folder they sit in, apart from ``outputs``."""
    real = os.path.normcase(os.path.realpath(os.fsdecode(path)))
    inside = lambda folder: real.startswith(os.path.normcase(os.path.realpath(folder)) + os.sep)
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return not inside(outputs) and (inside(here) or inside(sys.prefix))


@functools.lru_cache(256)
def _address_refusal(origin: str):
    from geeViz._ssrf import BlockedAddressError, check_url
    try:
        check_url(origin)
    except BlockedAddressError as e:
        return str(e)
    return None


def refusal(value):
    """Why GDAL may not be given ``value`` (a path, an address, inline XML or
    the value of a setting), or None."""
    if isinstance(value, os.PathLike):
        value = os.fspath(value)
    if not isinstance(value, str):
        return None
    text = _plain(value)
    if _METADATA_HEADER.search(text):
        return "Sandbox: that request header is refused (it asks for the server's credentials)."
    for url in _URL.findall(text):
        why = _address_refusal("/".join(url.split("/", 3)[:3]))
        if why:
            return "Sandbox: " + why
    if _SECRET.search(_squeeze(_URL.sub("", text))) or ("://" not in text and secret_file(value)):
        return "Sandbox: reading that file is blocked (sensitive path)."
    return None


def _check(*values, writes_outside=None):
    for v in values:
        why = refusal(v)
        if why:
            raise PermissionError(why)
        if writes_outside and isinstance(v, (str, os.PathLike)) and "://" not in str(v) \
                and not str(v).startswith("/vsi") and code_file(v, writes_outside):
            raise PermissionError(f"Sandbox: writing to '{v}' is blocked. Save files with save_file().")


def _check_settings(settings: dict):
    for key, value in settings.items():
        if str(key).upper() == "GDAL_HTTP_HEADER_FILE":
            raise PermissionError("Sandbox: GDAL_HTTP_HEADER_FILE is blocked.")
        _check(value)


def _guarded(fn, check):
    @functools.wraps(fn)
    def call(*args, **kw):
        check(*args, **kw)
        return fn(*args, **kw)
    call._read_guard = True
    return call


def _swap(modules, name, check):
    """Put a checked ``name`` in every module that holds the original."""
    fn = next((getattr(m, name) for m in modules if hasattr(m, name)), None)
    if fn is None or getattr(fn, "_read_guard", False):
        return
    new = _guarded(fn, check)
    for m in modules:
        if getattr(m, name, None) is fn:
            setattr(m, name, new)


def install(outputs: str) -> None:
    """Put the checks in front of rasterio and pyogrio. ``outputs`` is the one
    folder here that a block's files go to."""
    # A .vrt on the web can name any local file as its source. Raster ones are
    # read here (USGS elevation is one) and GDAL limits what they reach; the
    # vector kind has no use here and reads text files.
    os.environ.setdefault("OGR_SKIP", "OGR_VRT")
    _install_rasterio(outputs)
    _install_pyogrio(outputs)


def _install_rasterio(outputs):
    try:
        import rasterio
        import rasterio._env as _env
        import rasterio._path as _path
        import rasterio.env as env
        import rasterio.io as rio
    except ImportError:
        return
    if getattr(_path._vsi_path, "_read_guard", False):
        return
    plain = _path._vsi_path

    def vsi_path(path):
        out = plain(path)
        _check(out)
        return out
    vsi_path._read_guard = True
    _path._vsi_path = vsi_path

    for cls in (rio.DatasetWriter, rio.BufferedDatasetWriter):
        def init(self, path, *args, _base=cls.__init__, **kw):
            _check(getattr(path, "name", path), writes_outside=outputs)
            _base(self, path, *args, **kw)
        cls.__init__ = init

    class GDALEnv(_env.GDALEnv):
        def __init__(self, **settings):
            _check_settings(settings)
            super().__init__(**settings)

        def update_config_options(self, **settings):
            _check_settings(settings)
            return super().update_config_options(**settings)
    _env.GDALEnv = env.GDALEnv = GDALEnv
    made = env.Env.__init__

    @functools.wraps(made)
    def env_init(self, *args, **settings):
        _check_settings({k: v for k, v in settings.items() if isinstance(v, str)})
        made(self, *args, **settings)
    env.Env.__init__ = env_init
    _swap([_env, env, rasterio], "set_gdal_config", lambda key, val, *a, **k: _check_settings({key: val}))


def _install_pyogrio(outputs):
    try:
        import pyogrio
        import pyogrio._io as _io
        import pyogrio._ogr as _ogr
        import pyogrio.core as core
        import pyogrio.raw as raw
    except ImportError:
        return
    modules = [_io, _ogr, core, raw, pyogrio]

    def reads(path, *args, **kw):
        _check(path, *[v for v in kw.values() if isinstance(v, str)])

    def writes(path, *args, **kw):
        _check(path, writes_outside=outputs)
    for name in ("ogr_read", "ogr_open_arrow", "ogr_read_bounds", "ogr_read_info", "ogr_list_layers",
                 "ogr_vsi_listtree"):
        _swap(modules, name, reads)
    for name in ("ogr_write", "ogr_write_arrow", "ogr_vsi_unlink", "ogr_vsi_rmtree"):
        _swap(modules, name, writes)
    for module in (_ogr, core, pyogrio):  # core's own calls _ogr's under another name
        for name in ("set_gdal_config_options", "_set_gdal_config_options"):
            _swap([module], name, _check_settings)


def hide_process() -> None:
    """Linux: no process but root's can read this one's environment or memory,
    this one included."""
    if not sys.platform.startswith("linux"):
        return
    try:
        import ctypes
        ctypes.CDLL(None).prctl(4, 0, 0, 0, 0)  # PR_SET_DUMPABLE
    except Exception:
        pass
