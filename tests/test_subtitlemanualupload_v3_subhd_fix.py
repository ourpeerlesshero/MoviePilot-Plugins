from __future__ import annotations

import importlib.util
import sys
import time
import types
from pathlib import Path


def _load_v3_online_module():
    root = Path(__file__).resolve().parents[1]
    plugin_root = root / "plugins.v3" / "subtitlemanualupload"
    pkg_name = "subtitlemanualupload_v3_fix_testpkg"
    if pkg_name in sys.modules:
        return sys.modules[f"{pkg_name}.online.online_subtitle"]

    app_module = types.ModuleType("app")
    sdk_module = types.ModuleType("app.sdk")
    config_module = types.ModuleType("app.sdk.config")
    config_module.settings = types.SimpleNamespace(PROXY=None, PROXY_SERVER=None)
    log_module = types.ModuleType("app.sdk.logging")
    log_module.logger = types.SimpleNamespace(
        info=lambda *args, **kwargs: None,
        warning=lambda *args, **kwargs: None,
        error=lambda *args, **kwargs: None,
    )
    sys.modules.setdefault("app", app_module)
    sys.modules.setdefault("app.sdk", sdk_module)
    sys.modules.setdefault("app.sdk.config", config_module)
    sys.modules.setdefault("app.sdk.logging", log_module)

    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(plugin_root)]
    sys.modules[pkg_name] = pkg

    for sub in ("online", "online_subtitles", "online_subtitles.providers", "online_subtitles.captcha"):
        sub_mod = types.ModuleType(f"{pkg_name}.{sub}")
        sub_mod.__path__ = [str(plugin_root / sub.replace(".", "/"))]
        sys.modules[f"{pkg_name}.{sub}"] = sub_mod

    spec = importlib.util.spec_from_file_location(
        f"{pkg_name}.online.online_subtitle",
        plugin_root / "online" / "online_subtitle.py",
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class _FakeFetcher:
    use_proxy = False

    def __init__(self, pages=None):
        self.pages = pages or {}
        self.requested = []

    def get_text(self, url, *, referer=""):
        self.requested.append(url)
        for marker, body in self.pages.items():
            if marker in url:
                return 200, body, url
        return 404, "", url

    def close(self):
        return None


def test_v3_subhd_relevant_detail_candidates_accepts_single_season_tv_poster_alt():
    module = _load_v3_online_module()
    search_html = """
    <a href='/d/36243809'><img alt="嗜血法医：杀魔复生 第一季 Dexter: Resurrection"></a>
    <a href='/d/35225519'><img alt="嗜血法医：杀魔新生 Dexter: New Blood"></a>
    <a href='/d/35225519'><img alt="嗜血法医：杀魔新生 Dexter: New Blood"></a>
    """
    targets = [
        {
            "media_type": "tv",
            "title": "嗜血法医：杀魔新生",
            "original_title": "Dexter: New Blood",
            "season": 1,
            "episode": ep,
            "year": 2021,
        }
        for ep in range(1, 11)
    ]

    candidates = module.SubHDProvider._relevant_detail_candidates(search_html, "Dexter: New Blood S01", targets)
    assert candidates == ["35225519"]


def test_v3_subhd_tv_fetches_one_detail_page_when_search_page_has_few_results():
    module = _load_v3_online_module()
    search_html = """
    <a href='/d/35225519'><img alt="嗜血法医：杀魔新生 Dexter: New Blood"></a>
    <a href='/a/PuDP8N'>Dexter - New Blood (2021) S01</a>
    """
    detail_html = """
    <a href="https://www.imdb.com/title/tt14164730">tt14164730</a>
    <a href='/a/PuDP8N'>Dexter - New Blood (2021) S01</a>
    <a href='/a/OyMfbJ'>嗜血法医：杀魔新生.S01E01-S01E10.中英双语字幕</a>
    <a href='/a/8gUYxR'>嗜血法医：杀魔新生.Dexter.New.Blood.S01E01.1080p</a>
    <a href='/a/QR9cSA'>嗜血法医：杀魔新生.Dexter.New.Blood.S01E02.1080p</a>
    """
    fetcher = _FakeFetcher({"/search/": search_html, "/d/35225519": detail_html})
    provider = module.SubHDProvider(fetcher)
    targets = [
        {
            "media_type": "tv",
            "title": "嗜血法医：杀魔新生",
            "original_title": "Dexter: New Blood",
            "season": 1,
            "episode": ep,
            "year": 2021,
        }
        for ep in range(1, 11)
    ]

    results = provider.search("Dexter: New Blood S01", targets, "batch")
    ids = [item.result_id for item in results]
    assert "PuDP8N" in ids
    assert "OyMfbJ" in ids
    assert "8gUYxR" in ids
    assert "QR9cSA" in ids
    assert sum(1 for u in fetcher.requested if "/d/35225519" in u) == 1


def test_v3_subhd_tv_episode_exact_match_skips_extra_detail_fetch():
    module = _load_v3_online_module()
    search_html = """
    <a href='/d/35225519'><img alt="嗜血法医：杀魔新生 Dexter: New Blood"></a>
    <a href='/a/8gUYxR'>嗜血法医：杀魔新生.Dexter.New.Blood.S01E01.1080p</a>
    """
    fetcher = _FakeFetcher({"/search/": search_html})
    provider = module.SubHDProvider(fetcher)
    targets = [
        {
            "media_type": "tv",
            "title": "嗜血法医：杀魔新生",
            "original_title": "Dexter: New Blood",
            "season": 1,
            "episode": 1,
            "year": 2021,
        }
    ]

    results = provider.search("Dexter: New Blood S01E01", targets, "episode")
    assert [item.result_id for item in results] == ["8gUYxR"]
    assert len(fetcher.requested) == 1


def test_v3_subhd_movie_direct_hit_skips_extra_detail_fetch():
    module = _load_v3_online_module()
    search_html = """
    <a href='/d/36860212'><img alt="揭秘日 Disclosure Day"></a>
    <a href='/a/vlSDLm'>Disclosure.Day.2026.2160p 简体中文字幕</a>
    """
    fetcher = _FakeFetcher({"/search/": search_html})
    provider = module.SubHDProvider(fetcher)
    targets = [{"media_type": "movie", "title": "揭秘日", "original_title": "Disclosure Day", "year": "2026"}]

    results = provider.search("揭秘日", targets, "movie")
    assert [item.result_id for item in results] == ["vlSDLm"]
    assert len(fetcher.requested) == 1


def test_v3_western_keywords_exclude_non_english_non_chinese_translations():
    module = _load_v3_online_module()
    media = {
        "media_type": "tv",
        "title": "嗜血法医：杀魔新生",
        "original_title": "Dexter: New Blood",
        "original_language": "en",
        "origin_country": ["US"],
        "translations": [
            {"iso_639_1": "pt", "data": {"title": "Dexter: Sangue Novo"}},
            {"iso_639_1": "ko", "data": {"title": "덱스터: 뉴 블러드"}},
            {"iso_639_1": "ru", "data": {"title": "Декстер: Новая кровь"}},
            {"iso_639_1": "zh", "data": {"title": "嗜血法医：杀魔新生"}},
        ],
    }
    targets = [{**media, "season": 1, "episode": ep} for ep in range(1, 11)]

    keywords = module.build_search_keywords(media, targets, "batch")
    assert keywords == ["Dexter: New Blood S01", "嗜血法医：杀魔新生 S01"]


def test_v3_subhd_batch_parse_performance_with_80_duplicate_detail_links():
    module = _load_v3_online_module()
    repeated_details = "\n".join(
        "<a href='/d/35225519'><img alt='嗜血法医：杀魔新生 Dexter: New Blood'></a>"
        for _ in range(80)
    )
    repeated_subs = "\n".join(
        "<a href='/a/PuDP8N'>Dexter - New Blood (2021) S01</a>"
        for _ in range(40)
    )
    html_body = repeated_details + "\n" + repeated_subs
    targets = [
        {
            "media_type": "tv",
            "title": "嗜血法医：杀魔新生",
            "original_title": "Dexter: New Blood",
            "season": 1,
            "episode": ep,
            "year": 2021,
            "aliases": [f"Alias {i}" for i in range(40)],
        }
        for ep in range(1, 11)
    ]

    t0 = time.perf_counter()
    details = module.SubHDProvider._relevant_detail_candidates(html_body, "Dexter: New Blood S01", targets)
    elapsed = time.perf_counter() - t0
    assert details == ["35225519"]
    assert elapsed < 1.0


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


def test_v3_manual_batch_timeline_low_confidence_keeps_original_instead_of_aborting(tmp_path):
    """Manual batch upload/history timeline fix must not abort the whole season on 1 low-confidence item."""
    from dataclasses import dataclass

    plugin_root = Path(__file__).resolve().parents[1] / "plugins.v3" / "subtitlemanualupload"
    pkg_name = "_test_v3_writer_pkg"
    if pkg_name not in sys.modules:
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(plugin_root)]
        sys.modules[pkg_name] = pkg
    for sub in ("matching", "upload"):
        sub_full = f"{pkg_name}.{sub}"
        if sub_full not in sys.modules:
            sub_mod = types.ModuleType(sub_full)
            sub_mod.__path__ = [str(plugin_root / sub)]
            sys.modules[sub_full] = sub_mod

    spec = importlib.util.spec_from_file_location(
        f"{pkg_name}.matching.subtitle_writer",
        plugin_root / "matching" / "subtitle_writer.py",
    )
    writer_mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = writer_mod
    spec.loader.exec_module(writer_mod)

    @dataclass
    class FakeTimelineResult:
        enabled: bool
        applied: bool
        reason: str
        base: str
        offset_seconds: float
        scale_factor: float
        score: float
        confidence: str = "high"
        score_margin: float = 0.05
        risk_flags: list = None

        def to_dict(self):
            return {
                "enabled": self.enabled,
                "applied": self.applied,
                "reason": self.reason,
                "base": self.base,
                "offset_seconds": self.offset_seconds,
                "scale_factor": self.scale_factor,
                "score": self.score,
                "confidence": self.confidence,
                "score_margin": self.score_margin,
                "risk_flags": list(self.risk_flags or []),
            }

    class FakeHTTPException(Exception):
        def __init__(self, status_code: int, detail: str):
            super().__init__(detail)
            self.status_code = status_code
            self.detail = detail

    class FakeLogger:
        def __init__(self):
            self.warnings = []
        def info(self, *args, **kwargs):
            pass
        def warning(self, msg, *args, **kwargs):
            self.warnings.append(msg % args if args else msg)
        def error(self, *args, **kwargs):
            pass

    class FakeOwner:
        _stream_exts = {".strm"}
        _traditional_to_simplified = False
        _emby_refresh_after_subtitle_write = False
        _timeline_max_offset_seconds = 120
        _timeline_min_offset_seconds = 0.2
        _timeline_vad_mode = "webrtc"
        _timeline_allow_risky_offset = False
        _subtitle_exts = {".srt", ".ass"}

        def __init__(self):
            self.tasks = []
            self.services = types.SimpleNamespace(
                subtitle_inventory=lambda: types.SimpleNamespace(invalidate_directory=lambda p: None),
                emby_refresh=lambda: None,
            )

        def _normalize_text(self, value):
            return str(value or "").strip()

        def _normalize_language_suffix(self, value):
            return str(value or "").strip().lower() or "und"

        def _set_timeline_task(self, op, *, status, message, timeline_result=None):
            self.tasks.append((op["upload_info"]["source_name"], status, message))

        def _run_timeline_fix(self, *, video_path, subtitle_path, output_path, allow_risky_offset=False):
            if "E02" in video_path.name:
                # Simulate low-confidence rejection (should NOT write shifted file)
                output_path.write_text("CORRUPTED_SHIFT", encoding="utf-8")
                return FakeTimelineResult(
                    enabled=True, applied=False, reason="timeline alignment rejected",
                    base="audio:webrtc", offset_seconds=0.05, scale_factor=1.0, score=0.245,
                    confidence="low", score_margin=0.002, risk_flags=["weak_score_margin"],
                )
            output_path.write_text("SHIFTED_E01", encoding="utf-8")
            return FakeTimelineResult(
                enabled=True, applied=True, reason="timeline adjusted",
                base="audio:webrtc", offset_seconds=1.1, scale_factor=1.0, score=0.85,
                confidence="high", score_margin=0.2, risk_flags=[],
            )

        def _timeline_result_blocks_auto_write(self, result):
            return result.confidence in {"low", "rejected"}

        def _timeline_rejection_message(self, result):
            return f"confidence={result.confidence} offset={result.offset_seconds:.3f}s"

        def _target_from_entry(self, entry):
            return {"label": entry["target_label"], "subtitles": []}

        def _remove_ext_marks(self, video_path):
            pass

        def _invalidate_match_history_cache(self):
            pass

    session_dir = tmp_path / "session"
    session_dir.mkdir()
    media_dir = tmp_path / "Season 4"
    media_dir.mkdir()
    v1 = media_dir / "Friends - S04E01.mkv"
    v2 = media_dir / "Friends - S04E02.mkv"
    v1.write_text("v1", encoding="utf-8")
    v2.write_text("v2", encoding="utf-8")
    s1 = session_dir / "u1.ass"
    s2 = session_dir / "u2.ass"
    s1.write_text("ORIG_E01", encoding="utf-8")
    s2.write_text("ORIG_E02", encoding="utf-8")

    session_payload = {
        "uploads": [
            {"upload_id": "u1", "source_name": "Friends.S04E01.chs&eng.ass", "stored_path": str(s1), "ext": ".ass"},
            {"upload_id": "u2", "source_name": "Friends.S04E02.chs&eng.ass", "stored_path": str(s2), "ext": ".ass"},
        ],
        "targets": [
            {"id": "t1", "path": str(v1), "basename": "Friends - S04E01", "storage": "local", "target_label": "S04E01"},
            {"id": "t2", "path": str(v2), "basename": "Friends - S04E02", "storage": "local", "target_label": "S04E02"},
        ],
    }

    owner = FakeOwner()
    logger = FakeLogger()
    writer = writer_mod.SubtitleWriter(
        owner,
        logger=logger,
        http_exception=FakeHTTPException,
        load_session=lambda sid: (session_dir, session_payload),
        timeline_fix_func=lambda **k: None,
        timeline_result_type=FakeTimelineResult,
        convert_subtitle_file_to_simplified=lambda src, dst: False,
        timeline_cache_dir=lambda: tmp_path / "cache",
    )

    # 1. Manual apply_upload_session should write BOTH episodes and preserve original E02
    payload, message = writer.apply_upload_session(
        session_id="sess1",
        items=[
            {"upload_id": "u1", "target_id": "t1", "ext": ".ass", "language_suffix": "chi&eng"},
            {"upload_id": "u2", "target_id": "t2", "ext": ".ass", "language_suffix": "chi&eng"},
        ],
        locked_skipped=[],
        fix_timeline=True,
    )
    assert payload["count"] == 2
    assert "低可信保留原轴 1 个" in message
    assert (media_dir / "Friends - S04E01.chi&eng.ass").read_text(encoding="utf-8") == "SHIFTED_E01"
    assert (media_dir / "Friends - S04E02.chi&eng.ass").read_text(encoding="utf-8") == "ORIG_E02"
    assert any("保留原始时间轴" in w for w in logger.warnings)

    # 2. Default write_operations_to_disk (auto-transfer safety) must still raise 409
    session_dir2 = tmp_path / "session2"
    session_dir2.mkdir()
    s2b = session_dir2 / "u2.ass"
    s2b.write_text("ORIG_E02", encoding="utf-8")
    try:
        writer.write_operations_to_disk(
            session_dir=session_dir2,
            operations=[{
                "upload_info": {"upload_id": "u2", "source_name": "Friends.S04E02.chs&eng.ass", "archive_name": ""},
                "target_entry": {"id": "t2", "path": str(v2), "basename": "Friends - S04E02", "storage": "local", "target_label": "S04E02"},
                "video_path": v2,
                "source_path": s2b,
                "language_suffix": "chi&eng",
                "destination_name": "Friends - S04E02.chi&eng.ass",
                "destination_path": media_dir / "Friends - S04E02.chi&eng.ass",
            }],
            fix_timeline=True,
        )
    except FakeHTTPException as exc:
        assert exc.status_code == 409
    else:
        raise AssertionError("default write_operations_to_disk should still raise 409 on low confidence")


