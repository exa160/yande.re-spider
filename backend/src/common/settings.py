from functools import wraps
from pathlib import Path
from typing import Literal, Optional

import yaml
from loguru import logger
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_serializer, field_validator

from src.common.constant import Rating, path_constant


class ConfigModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    @staticmethod
    def set_frozen_data_(func):
        @wraps(func)
        def wrapper(self, *args, **kwargs):
            self.model_config['frozen'] = False
            f = func(self, *args, **kwargs)
            self.model_config['frozen'] = True
            return f

        return wrapper


class ApiConfig(ConfigModel):
    class ProxiesConfig(ConfigModel):
        http: str = ""
        https: str = ""

    class Headers(ConfigModel):
        model_config = ConfigDict(populate_by_name=True, extra='allow')

        user_agent: str = Field(
            '', alias='User-agent', serialization_alias='User-agent'
        )
        accept: str = Field(
            '', alias='Accept', serialization_alias='Accept'
        )
        accept_language: str = Field(
            '', alias='Accept-Language', serialization_alias='Accept-Language'
        )

    proxy_enable: Optional[bool] = Field(
        default=None,
        description="True=自定义代理, False=关闭代理, None=使用系统代理(读取后端进程环境变量 HTTP_PROXY 等)。",
    )
    proxies: ProxiesConfig = ProxiesConfig()
    timeout: int = Field(default=30)
    retry: int = Field(3, description='yandere失败重试')
    headers: Optional[Headers] = Field(default_factory=Headers)


class DownloaderConfig(ConfigModel):
    thread_num: int = Field(4, description='切片最大线程')
    max_concurrent_tasks: int = Field(3, ge=1, le=8, description='最大同时下载数')
    chunk_size: int = Field(10 * 1024, ge=1024, description='最大同时下载数')
    split_size: int = Field(50 * 1024 * 1024, ge=5 * 1024 * 1024, description='最大同时下载数')
    retry_times: int = Field(default=3, ge=0, le=50, description='最大重试次数')
    verify_md5: bool = Field(
        default=True,
        description=(
            '是否校验下载文件的 MD5。yande.re 少数 post 的 md5 字段与实际下发的文件'
            '不一致（如 1207570：下发文件底部被改动，md5 永久对不上），'
            '这类图片会无限重试直至失败；关闭后跳过校验，直接采纳下载到的文件。'
        ),
    )


class SchedulerConfig(ConfigModel):
    max_pages_per_run: int = Field(
        10, ge=1, le=200,
        description="单收藏夹单次最多翻页数。每页固定 PER_PAGE_LIMIT=100 条，"
                    "故单轮最多扫描 max_pages_per_run * 100 张。"
                    "本期不提供 UI 入口，需调整时直接改 config.yaml 的 scheduler 段；"
                    "新建大 tag 收藏夹追平存量时可临时调大（如 200）。",
    )


class DatabaseConfig(ConfigModel):
    enable: bool = Field(default=False)
    host: str = Field(default="localhost")
    port: int = Field(default=3306)
    user: str = Field(default="root")
    password: SecretStr = Field(default=SecretStr(""))
    schema_name: str = Field(default="Pictures")

    @field_serializer('password', when_used="json")
    def serialize_password(self, password: SecretStr) -> str:
        return password.get_secret_value()


class AppConfig(ConfigModel):
    debug: bool = Field(default=False, description='开启时接口返回完整错误信息')


class FavoritesConfig(ConfigModel):
    """收藏相关配置（我的最爱 / 收藏夹通用入口）

    字段命名约定：以 enable_<feature>_autodown 命名表示「开关 + 自动下载相关」。
    """
    enable_favorite_autodownload: bool = Field(
        default=True,
        description="加入我的最爱时，若图片未下载（down_flag=False）则自动入下载队列",
    )
    button_mode: str = Field(
        default="shown",
        description="主页收藏夹按钮显示: hidden | shown | default",
    )
    tile_size: str = Field(
        default="adaptive",
        description="收藏夹 tile 大小: adaptive | 4 | 6 | 8",
    )
    preview_order: str = Field(
        default="random",
        description="预览图排序: random | asc | desc",
    )
    include_online: bool = Field(
        default=False,
        description="预览是否包含未下载图片",
    )
    enable_my_favorites: bool = Field(
        default=False,
        description="我的最爱功能总开关",
    )
    enable_random_browse: bool = Field(
        default=False,
        description="随机浏览功能总开关",
    )
    enable_recent_downloads: bool = Field(
        default=False,
        description="最近下载功能总开关",
    )
    enable_favorite_folder: bool = Field(
        default=True,
        description="收藏夹展示总开关",
    )

    @field_validator("button_mode")
    @classmethod
    def _validate_button_mode(cls, v: str) -> str:
        if v not in ("hidden", "shown", "default"):
            raise ValueError("button_mode must be 'hidden' | 'shown' | 'default'")
        return v

    @field_validator("tile_size")
    @classmethod
    def _validate_tile_size(cls, v: str) -> str:
        if v not in ("adaptive", "4", "6", "8"):
            raise ValueError("tile_size must be 'adaptive' | '4' | '6' | '8'")
        return v

    @field_validator("preview_order")
    @classmethod
    def _validate_preview_order(cls, v: str) -> str:
        if v not in ("random", "asc", "desc"):
            raise ValueError("preview_order must be 'random' | 'asc' | 'desc'")
        return v


class TagCacheConfig(ConfigModel):
    """标签缓存配置（yande_tags / yande_artists 的保鲜策略）

    背景：标签面板的「本地 N / yande M」里，M 来自 ``yande_tags.count``，
    是 yande.re 的远端数据。此前只能靠 Config.vue 的手动按钮刷新
    （全量 / 增量），没有任何自动保鲜 → 面板上的在线数量会一直是旧快照。
    这里补一个可开关的定时增量刷新。
    """

    enable_daily_refresh: bool = Field(
        default=True,
        description="是否启用标签缓存定时增量刷新",
    )
    refresh_cron: str = Field(
        default="17 4 * * *",
        description="定时刷新 cron（5 段，服务器本地时区）。默认每天 04:17",
    )
    # 历史版本有 batch_limit（单次增量刷新的每页拉取条数），已下线并写死为
    # infrastructure.scheduler.TAG_CACHE_REFRESH_BATCH = 100。
    # 用户 yaml 里若残留该键，Pydantic v2 默认 extra='ignore' 会静默丢弃。

    @field_validator("refresh_cron")
    @classmethod
    def _validate_refresh_cron(cls, v: str) -> str:
        """写配置时就校验 cron，避免把非法表达式持久化后注册定时任务才报错"""
        from apscheduler.triggers.cron import CronTrigger

        if not v or not v.strip():
            raise ValueError("refresh_cron cannot be empty")
        try:
            CronTrigger.from_crontab(v.strip())
        except Exception as e:
            raise ValueError(f"invalid refresh_cron '{v}': {e}")
        return v.strip()


class DlnaConfig(ConfigModel):
    """DLNA 配置

    rating_mode 允许空列表；空列表运行时等价 Safe（见 effective_ratings）。
    """
    enabled: bool = Field(default=False, description="DLNA 服务总开关")
    device_name: str = Field(default="Yande.re Gallery", description="DLNA 设备显示名")
    port: int = Field(default=8200, ge=1, le=65535, description="DLNA HTTP/SSDP 端口")
    advertise_ip: str = Field(default="", description="空=自动探测；多网卡时手动指定")
    rating_mode: list[Rating] = Field(
        default_factory=lambda: [Rating.S],
        description="允许的评级列表；空列表运行时按 Safe 处理",
    )
    media_source: Literal["auto", "preview", "original"] = Field(default="auto")
    max_items_per_container: int = Field(default=200, ge=1, le=1000)

    @field_validator("rating_mode")
    @classmethod
    def _validate_rating_mode(cls, v: list[Rating]) -> list[Rating]:
        """去重并按 Safe -> Questionable -> Explicit 固定顺序输出；空列表保持 []。"""
        if not v:
            return []
        order = {rating: index for index, rating in enumerate(Rating)}
        return sorted(set(v), key=order.__getitem__)

    @property
    def effective_ratings(self) -> frozenset[Rating]:
        """运行时有效评级集合；空列表等价仅 Safe。"""
        return frozenset(self.rating_mode) or frozenset({Rating.S})


class Config(ConfigModel):
    app: AppConfig = AppConfig()
    database: DatabaseConfig = DatabaseConfig()
    yande_api: ApiConfig = ApiConfig()
    downloader: DownloaderConfig = DownloaderConfig()
    scheduler: SchedulerConfig = SchedulerConfig()
    favorites: FavoritesConfig = FavoritesConfig()
    tag_cache: TagCacheConfig = TagCacheConfig()
    dlna: DlnaConfig = DlnaConfig()

    @ConfigModel.set_frozen_data_
    def update_config(
        self,
        config_model: DatabaseConfig | ApiConfig | DownloaderConfig | SchedulerConfig | FavoritesConfig | TagCacheConfig | DlnaConfig,
    ):
        for config_name, config_data in self.__dict__.items():
            logger.info(f"{isinstance(config_model, type(config_data))}， Checking config: {config_name}, type: {type(config_data)}, new type: {type(config_model)}")
            if isinstance(config_model, type(config_data)):
                self.__setattr__(config_name, config_model)
                logger.info(f"Updated config: {config_name}, new value: {config_model}")
                break
        save_config(self, path_constant.config_file)


def load_config(config_path: Path = Path('config.yaml')) -> Config:
    from src.common.config_bootstrap import write_default_user_config
    write_default_user_config(config_path)

    if config_path.exists():
        try:
            data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
            if data is None:
                data = {}
            return Config.model_validate(data)
        except Exception as e:
            logger.warning(f"load config err: {e}")

    default_config = Config()
    save_config(default_config, config_path)
    return default_config


def save_config(_config: Config, config_path: Path = path_constant.config_file) -> None:
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(
        yaml.dump(
            _config.model_dump(mode="json", by_alias=True),
            default_flow_style=False,
            allow_unicode=True,
            sort_keys=False,
        ),
        encoding="utf-8"
    )


def get_config() -> Config:
    return load_config(path_constant.config_file)


config = get_config()
