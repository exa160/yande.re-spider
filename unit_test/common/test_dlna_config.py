import pytest
from pydantic import ValidationError
from src.common.constant import Rating
from src.common.settings import Config, DlnaConfig


def test_defaults():
    c = DlnaConfig()
    assert c.enabled is False
    assert c.device_name == "Yande.re Gallery"
    assert c.port == 8200
    assert c.rating_mode == [Rating.S]
    assert c.media_source == "auto"
    assert c.max_items_per_container == 200
    assert c.effective_ratings == frozenset({Rating.S})


def test_empty_rating_mode_effective_safe():
    c = DlnaConfig(rating_mode=[])
    assert c.rating_mode == []
    assert c.effective_ratings == frozenset({Rating.S})


def test_rating_mode_dedup_and_order():
    c = DlnaConfig(rating_mode=[Rating.R18, Rating.S, Rating.R15, Rating.S])
    assert c.rating_mode == [Rating.S, Rating.R15, Rating.R18]


def test_invalid_rating_rejected():
    with pytest.raises(ValidationError):
        DlnaConfig(rating_mode=["x"])


def test_bounds():
    with pytest.raises(ValidationError):
        DlnaConfig(port=0)
    with pytest.raises(ValidationError):
        DlnaConfig(max_items_per_container=1001)


def test_config_has_dlna():
    assert Config().dlna.enabled is False
