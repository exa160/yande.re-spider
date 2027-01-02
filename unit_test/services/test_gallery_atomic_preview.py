"""GalleryService.generate_preview 原子写入测试（临时文件 + os.replace）。"""

from pathlib import Path

import pytest
from PIL import Image

import src.infrastructure.image_cache as _ic_module
import src.services.gallery as _gallery_module
from src.services.gallery import GalleryService


def _make_fake_path_constant(previews_dir: Path, originals_dir: Path):
    return type(
        "FakePathConstant",
        (),
        {"previews_dir": previews_dir, "originals_dir": originals_dir},
    )()


@pytest.fixture
def preview_dirs(tmp_path, monkeypatch):
    previews_dir = tmp_path / "previews"
    previews_dir.mkdir()
    originals_dir = tmp_path / "originals"
    originals_dir.mkdir()
    fake_pc = _make_fake_path_constant(previews_dir, originals_dir)
    monkeypatch.setattr(_gallery_module, "path_constant", fake_pc)
    monkeypatch.setattr(_ic_module, "path_constant", fake_pc)
    return previews_dir, originals_dir


def _write_original(originals_dir: Path, image_id: int = 1) -> Path:
    path = originals_dir / f"{image_id}.jpg"
    Image.new("RGB", (1200, 900), (200, 30, 30)).save(path, "JPEG")
    return path


def test_generate_preview_writes_temp_then_atomically_replaces(
    preview_dirs, monkeypatch
):
    previews_dir, originals_dir = preview_dirs
    _write_original(originals_dir)
    preview_path = previews_dir / "1.jpg"
    observed: list[tuple[Path, bool]] = []
    original_save = Image.Image.save

    def spy_save(self, fp, *args, **kwargs):
        saved = Path(fp)
        observed.append((saved, preview_path.exists()))
        assert saved.parent == previews_dir
        assert saved != preview_path
        assert not preview_path.exists()
        original_save(self, fp, *args, **kwargs)
        # 保存完成但尚未 os.replace：最终路径仍不可见
        assert not preview_path.exists()

    monkeypatch.setattr(Image.Image, "save", spy_save)

    result = GalleryService.generate_preview(1, "jpg")

    assert result == preview_path
    assert preview_path.exists()
    assert len(observed) == 1
    temp_path, existed_before_save = observed[0]
    assert existed_before_save is False
    assert not temp_path.exists()
    with Image.open(preview_path) as img:
        assert max(img.size) <= 600


def test_generate_preview_cleans_temp_file_when_save_fails(
    preview_dirs, monkeypatch
):
    previews_dir, originals_dir = preview_dirs
    _write_original(originals_dir)
    preview_path = previews_dir / "1.jpg"
    created_temp: list[Path] = []

    def failing_save(self, fp, *args, **kwargs):
        del self, args, kwargs
        created_temp.append(Path(fp))
        assert Path(fp).exists()
        raise OSError("disk full")

    monkeypatch.setattr(Image.Image, "save", failing_save)

    result = GalleryService.generate_preview(1, "jpg")

    assert result is None
    assert not preview_path.exists()
    assert created_temp and not created_temp[0].exists()
    assert list(previews_dir.iterdir()) == []


def test_generate_preview_returns_cached_file_without_original(preview_dirs):
    previews_dir, _ = preview_dirs
    preview_path = previews_dir / "1.jpg"
    preview_path.write_bytes(b"cached-preview")

    assert GalleryService.generate_preview(1, "jpg") == preview_path
