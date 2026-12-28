"""测试 services.favorites._preview_count_for_local_count 的 tile_size 契约

背景：
- ``FavoritesConfig.tile_size`` 的合法取值是 ``'adaptive' | '4' | '6' | '8'``
  （见 backend/src/common/settings.py::_validate_tile_size）。
- 前端 ``useFavoriteFoldersList.js`` 的 ``PREVIEW_COUNT_FOR_TILE_SIZE``
  同样是 ``{adaptive: 8, '4': 4, '6': 6, '8': 8}``。
- 后端该函数旧实现只认 ``small/medium/large``，传 ``'4'/'6'/'8'`` 一律返回 8，
  导致后端返回的预览图数量与前端展示的 tile 数量不一致。

本测试直接调用纯函数（不涉及 DB / DAO），覆盖：
- 新契约：'adaptive' / '4' / '6' / '8'
- 旧值兼容：'small' / 'medium' / 'large'
- 兜底：None / '' / 未知值 → 8
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]) + "/backend")

from src.services.favorites import _preview_count_for_local_count


def test_adaptive_returns_8():
    """'adaptive' → 8（前端按 tile 宽度像素裁剪 4/6/8，后端给上限）"""
    assert _preview_count_for_local_count(0, "adaptive") == 8
    assert _preview_count_for_local_count(10, "adaptive") == 8
    assert _preview_count_for_local_count(300, "adaptive") == 8


def test_numeric_tile_sizes_return_matching_counts():
    """新契约：数字字符串 '4' / '6' / '8' → 4 / 6 / 8"""
    assert _preview_count_for_local_count(10, "4") == 4
    assert _preview_count_for_local_count(10, "6") == 6
    assert _preview_count_for_local_count(10, "8") == 8


def test_legacy_tile_sizes_are_compatible():
    """兼容旧值：small/medium/large → 4/6/8"""
    assert _preview_count_for_local_count(10, "small") == 4
    assert _preview_count_for_local_count(10, "medium") == 6
    assert _preview_count_for_local_count(10, "large") == 8


def test_invalid_tile_size_falls_back_to_8():
    """非法 / 空值兜底：None、空串、未知值 → 8（不返回 0 张）"""
    assert _preview_count_for_local_count(10, None) == 8
    assert _preview_count_for_local_count(10, "") == 8
    assert _preview_count_for_local_count(10, "unknown") == 8
    assert _preview_count_for_local_count(10, "16") == 8


def test_default_tile_size_is_adaptive():
    """默认参数为 'adaptive' → 8"""
    assert _preview_count_for_local_count(10) == 8


def test_count_independent_of_local_count():
    """结果与 local_count 无关（新契约固定张数）"""
    for local_count in (0, 1, 5, 50, 200, 1000):
        assert _preview_count_for_local_count(local_count, "4") == 4
        assert _preview_count_for_local_count(local_count, "6") == 6
        assert _preview_count_for_local_count(local_count, "8") == 8
