from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path


def test_v3_rar_extraction_falls_back_to_bsdtar_when_unar_returns_empty_member(tmp_path):
    root = Path(__file__).resolve().parents[1]
    plugin_root = root / "plugins.v3" / "subtitlemanualupload"
    pkg_name = "subtitlemanualupload_v3_upload_testpkg"
    if pkg_name not in sys.modules:
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(plugin_root)]
        sys.modules[pkg_name] = pkg
        for sub in ("upload", "matching"):
            sub_mod = types.ModuleType(f"{pkg_name}.{sub}")
            sub_mod.__path__ = [str(plugin_root / sub)]
            sys.modules[f"{pkg_name}.{sub}"] = sub_mod
    spec = importlib.util.spec_from_file_location(
        f"{pkg_name}.upload.upload_session",
        plugin_root / "upload" / "upload_session.py",
    )
    upload_mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = upload_mod
    spec.loader.exec_module(upload_mod)

    archive = tmp_path / "sample.rar"
    archive.write_bytes(b"Rar!\x1a\x07\x01\x00dummy")
    called = {"unar": 0, "bsdtar": 0}

    def fake_unar(*args, **kwargs):
        called["unar"] += 1
        raise upload_mod.SubtitleContentError("字幕文件为空: S01E05.ass")

    def fake_bsdtar(source_name, archive_path, session_dir, bsdtar_path, *, resource_limits=None):
        called["bsdtar"] += 1
        stored = session_dir / "ep5.ass"
        stored.write_bytes(b"[Script Info]\nTitle: S01E05\n")
        return [{"upload_id": "ep5", "source_name": "S01E05.ass", "stored_path": str(stored), "ext": ".ass"}]

    result = upload_mod.extract_rar_subtitle_files(
        "sample.rar",
        archive,
        tmp_path,
        rar_python_available_func=lambda: False,
        extract_with_rarfile=lambda *a, **k: [],
        rar_tool_func=lambda: "/usr/bin/unar",
        extract_command_archive_subtitle_files_func=fake_unar,
        rar_python_package="rarfile",
        bsdtar_tool_func=lambda: "/usr/bin/bsdtar",
        extract_with_bsdtar=fake_bsdtar,
    )

    assert called == {"unar": 1, "bsdtar": 1}
    assert [item["source_name"] for item in result] == ["S01E05.ass"]
