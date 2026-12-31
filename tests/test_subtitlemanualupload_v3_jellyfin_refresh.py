from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path
from unittest.mock import Mock


def _load_v3_emby_refresh():
    root = Path(__file__).resolve().parents[1]
    plugin_root = root / "plugins.v3" / "subtitlemanualupload"
    pkg_name = "subtitlemanualupload_v3_jf_refresh_testpkg"
    if pkg_name not in sys.modules:
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(plugin_root)]
        sys.modules[pkg_name] = pkg
        sub_mod = types.ModuleType(f"{pkg_name}.integrations")
        sub_mod.__path__ = [str(plugin_root / "integrations")]
        sys.modules[f"{pkg_name}.integrations"] = sub_mod
    spec = importlib.util.spec_from_file_location(
        f"{pkg_name}.integrations.emby_refresh",
        plugin_root / "integrations" / "emby_refresh.py",
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _install_runtime(monkeypatch, services_map, request_utils):
    helper = Mock()
    helper.get_services.return_value = services_map
    helper_mod = types.ModuleType("app.application.mediaserver")
    helper_mod.MediaServerHelper = Mock(return_value=helper)
    monkeypatch.setitem(sys.modules, "app.application", types.ModuleType("app.application"))
    monkeypatch.setitem(sys.modules, "app.application.mediaserver", helper_mod)

    http_mod = types.ModuleType("app.adapters.network.http")
    http_mod.RequestUtils = Mock(return_value=request_utils)
    monkeypatch.setitem(sys.modules, "app.adapters", types.ModuleType("app.adapters"))
    monkeypatch.setitem(sys.modules, "app.adapters.network", types.ModuleType("app.adapters.network"))
    monkeypatch.setitem(sys.modules, "app.adapters.network.http", http_mod)


def test_jellyfin_refresh_uses_incremental_media_updated(monkeypatch):
    jf = Mock(_host="http://192.168.9.212:8096/", _apikey="jf-key")
    jf.is_inactive.return_value = False
    request_utils = Mock()
    request_utils.post_res.return_value = Mock(status_code=204)
    _install_runtime(
        monkeypatch,
        {"pve-jellyfin": types.SimpleNamespace(type="jellyfin", instance=jf)},
        request_utils,
    )

    mod = _load_v3_emby_refresh()
    service = mod.EmbyRefreshService(Mock())
    assert service.refresh_for_videos([
        {"path": "/Media/library/TV Shows/Show/S02E01.mkv"},
        {"path": "/Media/library/TV Shows/Show/S02E01.mkv"},
    ]) is True

    request_utils.post_res.assert_called_once_with(
        "http://192.168.9.212:8096/Library/Media/Updated",
        params={"api_key": "jf-key"},
        json={"Updates": [{"Path": "/Media/library/TV Shows/Show/S02E01.mkv", "UpdateType": "Modified"}]},
        timeout=15,
    )


def test_jellyfin_refresh_falls_back_to_library_refresh_on_error(monkeypatch):
    jf = Mock(_host="http://192.168.9.212:8096", _apikey="jf-key")
    jf.is_inactive.return_value = False
    request_utils = Mock()
    request_utils.post_res.side_effect = [Mock(status_code=500), Mock(status_code=204)]
    _install_runtime(
        monkeypatch,
        {"pve-jellyfin": types.SimpleNamespace(type="jellyfin", instance=jf)},
        request_utils,
    )

    mod = _load_v3_emby_refresh()
    service = mod.EmbyRefreshService(Mock())
    assert service.refresh_for_videos([{"path": "/Media/library/Movies/A.mkv"}]) is True

    assert request_utils.post_res.call_count == 2
    assert request_utils.post_res.call_args_list[0].args == ("http://192.168.9.212:8096/Library/Media/Updated",)
    assert request_utils.post_res.call_args_list[1].args == ("http://192.168.9.212:8096/Library/Refresh",)
