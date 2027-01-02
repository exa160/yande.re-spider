"""收藏夹共享标签解析器测试：meta tag、负标签与通配保留。"""

from src.common.constant import Rating
from src.dao.yande_data_dao import SortBy
from src.services.favorites import FavoritesService, parse_favorites_tags


def test_parse_keeps_negative_tag():
    p = parse_favorites_tags("rating:s -foo bar* order:id")
    assert p.rating == [Rating.S]
    assert p.tags == "-foo bar*"
    assert p.sort_by == "id"


def test_parse_empty_returns_defaults():
    p = parse_favorites_tags("")
    assert p.tags is None
    assert p.rating is None
    assert p.sort_by == SortBy.CREATED_AT


def test_parse_meta_tags_and_keeps_negative_wildcards():
    p = parse_favorites_tags(
        "rating:q order:score_asc ext:png pan* -p*n -bar foo"
    )
    assert p.rating == [Rating.R15]
    assert p.sort_by == "score"
    assert p.sort_order == "asc"
    assert p.file_types == ["png"]
    assert p.tags == "pan* -p*n -bar foo"


def test_service_delegates_and_keeps_negative_tag():
    p = FavoritesService._parse_tags_to_params("rating:s -foo bar*")
    assert p.rating == [Rating.S]
    assert p.tags == "-foo bar*"


def test_parse_width_height_bounds():
    p = parse_favorites_tags("width:>=1000 width:<=2000 height:>=500 height:<=900")
    assert p.min_width == 1000
    assert p.max_width == 2000
    assert p.min_height == 500
    assert p.max_height == 900
    assert p.tags is None


def test_parse_dlna_folder_tag_string():
    p = parse_favorites_tags(
        "rating:s -sketch pan* width:>=1200 height:<=2400 order:id"
    )
    assert p.rating == [Rating.S]
    assert p.min_width == 1200
    assert p.max_height == 2400
    assert p.sort_by == "id"
    assert p.tags == "-sketch pan*"
