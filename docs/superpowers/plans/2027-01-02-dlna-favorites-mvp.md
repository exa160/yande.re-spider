# 收藏夹分类 DLNA 服务 — MVP 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development (recommended) or executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在图库服务内加入可配置开关的 DLNA/UPnP MediaServer，以虚拟目录暴露收藏夹、我的最爱、随机浏览和最近下载。

**Architecture:** `DlnaConfig` + `DlnaLifecycle` 管理启停；`services/dlna.py` 负责目录、过滤、分页和媒体变体；`infrastructure/dlna` 使用 `async-upnp-client` 提供 SSDP/SOAP/DIDL/媒体路由；前端新增独立 DLNA 配置分区。所有容器共享现有媒体文件和预览缓存。

**Tech Stack:** Python 3.12、FastAPI、async-upnp-client 0.49.x、aiohttp、Pillow；Vue 3 + Element Plus + Vitest。

**Spec:** `docs/superpowers/specs/2027-01-02-dlna-favorites-mvp-design.md`

## Global Constraints

- 不修改数据库表结构，不引入迁移；不修改 `backend/src/middleware/`。
- `dlna.enabled` 默认 `False`；关闭时不监听 DLNA 端口、不发送 SSDP。
- `rating_mode` 是 `list[Rating]`，允许空列表；空列表运行时等价 `[s]`；默认配置写 `[s]`。
- 收藏夹容器跟随 `favorites.enable_favorite_folder`；我的最爱跟随 `enable_my_favorites`；随机浏览跟随 `enable_random_browse`；最近下载跟随 `enable_recent_downloads`。
- `enable_favorite_folder=false` 时，`recent-downloads` 强制出现，无视 `enable_recent_downloads`。
- 所有容器返回过滤后的真实 `TotalMatches`；`max_items_per_container=200` 只是单次响应上限；所有容器支持 `StartingIndex` / `RequestedCount` 分页。
- 同一张图片只保留一份原图、一份预览；容器只产生查询和 XML 构造开销，不按容器复制媒体。
- 不实现视频/音频、转码、字幕、MediaRenderer、用户鉴权、GENA、`SortCriteria`、IPv6 SSDP、多实例。
- 媒体默认 `media_source=auto`：JPEG 原图直出，PNG/WebP/GIF 使用现有 600×600 JPEG 预览；不预生成全部预览。
- 按 `AGENTS.md`：未经用户审核不得 commit / push；本计划不包含自动提交步骤。

## Review Focus

- `rating_mode=[]`：必须等价 Safe，不能变成“不过滤”而泄露 Explicit/Questionable。
- 收藏夹关闭且 `enable_recent_downloads=false`：根目录仍必须有 `recent-downloads` 兜底，且兜底也应用评级过滤。
- 随机浏览、最近下载分页：`TotalMatches` 必须是真实总数，不能被 200 截断；随机 seed 在同一实例内稳定。
- 无预览/原图损坏：首次请求按需生成；失败时缩略图仅对存在且为 JPEG 的原图回退，媒体路由不得改变 MIME。
- 同一图片跨容器：ObjectID 必须不同，媒体 URL 必须相同，不产生第二份文件或预览；根目录不逐收藏夹 COUNT。

## File Structure

| 文件 | 责任 |
|---|---|
| `backend/src/common/settings.py` | `DlnaConfig`、`Config.dlna`、`effective_ratings` |
| `backend/src/services/favorites.py` | 抽出共享标签解析器 `parse_favorites_tags`，保留负标签 |
| `backend/src/dao/yande_data_dao.py` | `query_dlna`、`query_random_dlna` |
| `backend/src/dao/my_favorite_dao.py` | `list_downloaded_paginated` |
| `backend/src/dao/download_task_dao.py` | `list_recent_downloaded_paginated` |
| `backend/src/services/dlna.py` | `DlnaCatalogService`、目录对象、媒体变体、预览补齐 |
| `backend/src/infrastructure/dlna/didl.py` | DIDL-Lite 序列化 |
| `backend/src/infrastructure/dlna/device.py` | MediaServer 设备、ContentDirectory、ConnectionManager、X_MS |
| `backend/src/infrastructure/dlna/media.py` | `/media`、`/thumbnail` 路由、预览生成锁 |
| `backend/src/infrastructure/dlna/server.py` | `DlnaServer`、IP 探测、UDN、UpnpServer 启停 |
| `backend/src/lifecycle/dlna.py` | `DlnaLifecycle` 启停、配置热应用 |
| `backend/src/services/config.py` | DLNA 配置读写、reset_map |
| `backend/src/api/v1/config.py` | `GET/PUT /config/dlna`、reset 应用 |
| `backend/src/__init__.py` | 注册 `DlnaLifecycle.lifespan` |
| `frontend/src/views/config/DlnaConfigSection.vue` | DLNA 配置 UI |
| `frontend/src/views/Config.vue` | 菜单、表单、加载、保存、重置 |
| `docs/dlna.md` | 配置、Docker host 网络、Windows 防火墙、故障排查 |

---

### Task 1: DlnaConfig 模型与评级语义

**Files:**
- Modify: `backend/src/common/settings.py`（新增 `DlnaConfig`、`Config.dlna`、`update_config` 联合类型）
- Test: `unit_test/common/test_dlna_config.py`

**Interfaces:**
- Produces: `DlnaConfig(enabled=False, device_name="Yande.re Gallery", port=8200, advertise_ip="", rating_mode=[Rating.S], media_source="auto", max_items_per_container=200)`
- Produces: `DlnaConfig.effective_ratings: frozenset[Rating]`；空列表返回 `frozenset({Rating.S})`
- Produces: `Config.dlna: DlnaConfig`

- [ ] **Step 1: 写失败测试**

在 `unit_test/common/test_dlna_config.py` 写：

```python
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
```

- [ ] **Step 2: 运行测试确认失败**

Run: `PYTHONPATH=backend .venv/bin/python -m pytest unit_test/common/test_dlna_config.py -v`
Expected: FAIL，`DlnaConfig` 尚不存在。

- [ ] **Step 3: 实现 `DlnaConfig`**

在 `backend/src/common/settings.py`：
1. 从 `src.common.constant` 导入 `Rating`。
2. 新增 `DlnaConfig(ConfigModel)`，字段按 Interfaces；`rating_mode` 使用 `default_factory=lambda: [Rating.S]`，不加 `min_length`。
3. `@field_validator("rating_mode")` 去重并按 `(Rating.S, Rating.R15, Rating.R18)` 排序；空列表直接返回 `[]`。
4. 增加 `@property def effective_ratings(self) -> frozenset[Rating]`，返回 `frozenset(self.rating_mode) or frozenset({Rating.S})`。
5. `Config` 增加 `dlna: DlnaConfig = DlnaConfig()`；`update_config` 联合类型加入 `DlnaConfig`。

- [ ] **Step 4: 运行测试确认通过**

Run: `PYTHONPATH=backend .venv/bin/python -m pytest unit_test/common/test_dlna_config.py -v`
Expected: PASS。

---

### Task 2: 共享标签解析与 DLNA 只读查询

**Files:**
- Modify: `backend/src/services/favorites.py`
- Modify: `backend/src/dao/yande_data_dao.py`
- Modify: `backend/src/dao/my_favorite_dao.py`
- Modify: `backend/src/dao/download_task_dao.py`
- Test: `unit_test/services/test_favorite_tag_parser.py`
- Test: `unit_test/dao/test_dlna_queries.py`

**Interfaces:**
- Produces: `parse_favorites_tags(tags: str) -> YandeDataRepository.YandeDataQueryParams`；保留 `-` 排除 token、`*` 通配和现有 meta tag 解析。
- Produces: `YandeDataRepository.query_dlna(self, query_params: YandeDataRepository.YandeDataQueryParams, ratings: frozenset[Rating], offset: int, limit: int) -> tuple[list[YandeData], int]`
- Produces: `YandeDataRepository.query_random_dlna(self, ratings: frozenset[Rating], seed: int, offset: int, limit: int) -> tuple[list[YandeData], int]`
- Produces: `MyFavoriteDao.list_downloaded_paginated(session, ratings: frozenset[Rating], offset: int, limit: int) -> tuple[list[YandeData], int]`
- Produces: `MyFavoriteDao.max_created_at(session) -> datetime | None`
- Produces: `DownloadTaskDao.list_recent_downloaded_paginated(session, ratings: frozenset[Rating], offset: int, limit: int) -> tuple[list[YandeData], int]`

- [ ] **Step 1: 写失败测试**

`unit_test/services/test_favorite_tag_parser.py`：

```python
from src.common.constant import Rating
from src.services.favorites import parse_favorites_tags

def test_parse_keeps_negative_tag():
    p = parse_favorites_tags("rating:s -foo bar* order:id")
    assert p.rating == [Rating.S]
    assert p.tags == "-foo bar*"
    assert p.sort_by == "id"
```

`unit_test/dao/test_dlna_queries.py` 使用 in-memory SQLite（`Base.metadata.create_all`）和 `YandeDataRepository(session)`：

```python
def test_query_dlna_filters_rating_and_downloaded(session):
    # 插入 id=1(Safe,down=True), id=2(Safe,down=True), id=3(R18,down=True), id=4(Safe,down=False)
    repo = YandeDataRepository(session)
    params = parse_favorites_tags("")
    rows, total = repo.query_dlna(params, frozenset({Rating.S}), offset=0, limit=2)
    assert [r.id for r in rows] == [2, 1]
    assert total == 2

def test_query_dlna_multi_rating(session):
    repo = YandeDataRepository(session)
    rows, total = repo.query_dlna(parse_favorites_tags(""), frozenset({Rating.S, Rating.R18}), offset=0, limit=2)
    assert [r.id for r in rows] == [3, 2]
    assert total == 3

def test_random_dlna_total_is_real_and_seed_stable(session):
    repo = YandeDataRepository(session)
    a, total_a = repo.query_random_dlna(frozenset({Rating.S}), seed=42, offset=0, limit=2)
    b, total_b = repo.query_random_dlna(frozenset({Rating.S}), seed=42, offset=0, limit=2)
    assert [x.id for x in a] == [x.id for x in b]
    assert total_a == total_b == 3
```

再补：`query_dlna` 的 `-foo` 排除、`query_random_dlna` 的 rating；`MyFavoriteDao.list_downloaded_paginated` 只返回 down/rating 命中且按 `created_at DESC`；`MyFavoriteDao.max_created_at` 返回最大收藏时间；`DownloadTaskDao.list_recent_downloaded_paginated` 只含 completed + completed_at 非空、去重、按 `MAX(completed_at) DESC`。

- [ ] **Step 2: 运行测试确认失败**

Run: `PYTHONPATH=backend .venv/bin/python -m pytest unit_test/services/test_favorite_tag_parser.py unit_test/dao/test_dlna_queries.py -v`
Expected: FAIL，`parse_favorites_tags` 和新 DAO 方法尚不存在。

- [ ] **Step 3: 实现共享解析器和只读查询**

1. 在 `favorites.py` 把 `_parse_tags_to_params` 的解析体抽为模块级 `parse_favorites_tags`；`_parse_tags_to_params` 委托它；保留负标签 token。
2. `YandeDataRepository.query_dlna`：复用 `_tag_filter` 和现有 `query_params` 的 tags/file_types/尺寸/大小/作者过滤；固定 `down_flag=True`；评级只用传入 `ratings`；固定 `id DESC`；`offset/limit`；返回过滤后实际 total。
3. `YandeDataRepository.query_random_dlna`：`down_flag=True` + `ratings`；`seeded_order_expr(session, seed), YandeData.id`；`offset/limit`；返回过滤后实际 total。
4. `MyFavoriteDao.list_downloaded_paginated`：`YandeData` JOIN `MyFavorite`，`down_flag=True`，`YandeData.rating.in_(ratings)`，`order_by(MyFavorite.created_at.desc(), YandeData.id.desc())`，`offset/limit`，同口径 total。
5. `MyFavoriteDao.max_created_at`：`func.max(MyFavorite.created_at)`，无记录返回 `None`。
6. `DownloadTaskDao.list_recent_downloaded_paginated`：`DownloadTask` JOIN `YandeData`，`status=COMPLETED`、`completed_at IS NOT NULL`、`down_flag=True`、`rating.in_(ratings)`，按 `image_id` 分组取 `MAX(completed_at)`，按 `MAX(completed_at) DESC, image_id DESC`，`offset/limit`，同口径 `COUNT(DISTINCT image_id)` total。

- [ ] **Step 4: 运行测试确认通过**

Run: `PYTHONPATH=backend .venv/bin/python -m pytest unit_test/services/test_favorite_tag_parser.py unit_test/dao/test_dlna_queries.py -v`
Expected: PASS。

---

### Task 3: DlnaCatalogService 根目录、开关与分页

**Files:**
- Create: `backend/src/services/dlna.py`
- Test: `unit_test/services/test_dlna_catalog_root.py`

**Interfaces:**
- Produces: `DlnaObjectNotFound(Exception)`
- Produces: `DlnaContainer(object_id, parent_id, title, upnp_class, child_count=None)`
- Produces: `DlnaImage(object_id, parent_id, title, image_id, date, media, album_art_uri)`
- Produces: `DlnaMedia(path, url_path, mime_type, converted, size, needs_generation=False)`
- Produces: `DlnaCatalogService(cfg: Config | None = None, random_seed: int | None = None)`；`random_seed` 属性；`_load_folders()`；`list_root()`；`get_object(object_id)`；`list_children(object_id, start, count)`；`recent_visible` 属性。
- Produces: `get_object("0")` 返回根容器；`list_root()` 返回可见子容器（不含根）；`list_children("0", ...)` 返回根子容器分页结果。

- [ ] **Step 1: 写失败测试**

```python
def test_recent_forced_when_favorite_folder_off(monkeypatch):
    cfg = Config(
        dlna=DlnaConfig(max_items_per_container=200),
        favorites=FavoritesConfig(enable_favorite_folder=False, enable_recent_downloads=False),
    )
    svc = DlnaCatalogService(cfg=cfg, random_seed=1)
    monkeypatch.setattr(svc, "_load_folders", lambda: [])
    assert [c.object_id for c in svc.list_root()] == ["recent-downloads"]

def test_root_order_and_visibility(monkeypatch):
    # favorites: folder=True, my=True, random=True, recent=False; 2 folders
    cfg = Config(
        dlna=DlnaConfig(max_items_per_container=200),
        favorites=FavoritesConfig(
            enable_favorite_folder=True, enable_my_favorites=True,
            enable_random_browse=True, enable_recent_downloads=False,
        ),
    )
    svc = DlnaCatalogService(cfg=cfg, random_seed=1)
    monkeypatch.setattr(svc, "_load_folders", lambda: [_folder(1), _folder(2)])
    assert [c.object_id for c in svc.list_root()] == [
        "my-favorites", "random", "folder:1", "folder:2"
    ]
```

再补：`get_object("0")` 的 title/child_count；`get_object("folder:1")`；`get_object("folder:999")` 抛 `DlnaObjectNotFound`；`list_children("0", 0, 0)` 受 `max_items=2` 限制返回 2 项但 total 为 3；`my-favorites` 关闭时 `get_object("my-favorites")` 抛错。

- [ ] **Step 2: 运行测试确认失败**

Run: `PYTHONPATH=backend .venv/bin/python -m pytest unit_test/services/test_dlna_catalog_root.py -v`
Expected: FAIL，`DlnaCatalogService` 尚不存在。

- [ ] **Step 3: 实现根目录与可见性**

在 `backend/src/services/dlna.py`：
1. 定义 dataclass 和 `DlnaObjectNotFound`；`DlnaCatalogService.__init__` 保存 `cfg`（默认全局 `config`）和 `random_seed`（默认 `secrets.randbits(31)`）。
2. `_load_folders()` 用 `with FavoriteDao() as dao: return dao.get_all()`。
3. `recent_visible = cfg.favorites.enable_recent_downloads or not cfg.favorites.enable_favorite_folder`。
4. `list_root()` 按 `my-favorites → random → recent-downloads → folder:<id>` 生成 `DlnaContainer`；虚拟容器标题按设计文档；收藏夹按 `sort_order`。子容器 `child_count=None`。
5. `get_object("0")` 返回 `DlnaContainer("0", "-1", cfg.dlna.device_name, "object.container", len(list_root()))`；虚拟容器按当前可见性返回；`get_object("folder:<id>")` 从 `_load_folders()` 找；关闭/不存在抛 `DlnaObjectNotFound`。
6. `list_children("0", start, count)` 对 `list_root()` 分页：`limit = count if count > 0 else cfg.dlna.max_items_per_container`，再与 `max_items` 取小；返回 `(slice, total)`。非根容器先抛 `DlnaObjectNotFound`，Task 4 补全。

- [ ] **Step 4: 运行测试确认通过**

Run: `PYTHONPATH=backend .venv/bin/python -m pytest unit_test/services/test_dlna_catalog_root.py -v`
Expected: PASS。

---

### Task 4: DlnaCatalogService 容器图片、评级与媒体变体

**Files:**
- Modify: `backend/src/services/dlna.py`
- Test: `unit_test/services/test_dlna_catalog_items.py`

**Interfaces:**
- Produces: `list_children("folder:<id>" | "my-favorites" | "random" | "recent-downloads", start, count)` 返回 `(list[DlnaContainer | DlnaImage], int)`；`total` 均为真实总数。
- Produces: `get_object` 支持 `item:<folder_id>:<image_id>`、`my-favorite:<image_id>`、`random:<image_id>`、`recent:<image_id>`。
- Produces: `resolve_media(image_id: int, ext: str) -> DlnaMedia | None`；`resolve_thumbnail(image_id: int) -> DlnaMedia | None`；`resolve_original(image_id: int) -> DlnaMedia | None`；`ensure_preview(image_id: int, file_ext: str) -> Path | None`。
- Produces: `system_update_id() -> int`。

- [ ] **Step 1: 写失败测试**

用 fake DAO 注入（`monkeypatch.setattr("src.services.dlna.YandeDataRepository", ...)` 等）验证：

```python
def test_duplicate_image_has_distinct_ids_and_shared_media(monkeypatch):
    # folder:1 与 my-favorites 都返回 image_id=10
    # 断言 item:1:10 / my-favorite:10 的 media.url_path 都是 "/media/10.jpg"

def test_random_total_is_real_not_truncated(monkeypatch):
    # max_items=2，fake random 查询返回 total=5
    items, total = svc.list_children("random", 0, 2)
    assert len(items) == 2
    assert total == 5

def test_rating_empty_effective_safe(monkeypatch):
    # cfg.rating_mode=[]；断言 fake repo 收到的 ratings 是 {Rating.S}

def test_auto_png_uses_preview_and_needs_generation(monkeypatch):
    # 原图 png 存在、preview 不存在；media_source=auto
    # resolve_media 返回 mime image/jpeg, converted=True, needs_generation=True
```

再补：`media_source=auto` JPEG 原图；`preview`；`original`；`resolve_thumbnail` 始终 JPEG 预览；`ensure_preview` 命中缓存/生成/失败返回 None；`system_update_id` 随开关/评级变化；收藏夹/我的最爱 `total` 真实。

- [ ] **Step 2: 运行测试确认失败**

Run: `PYTHONPATH=backend .venv/bin/python -m pytest unit_test/services/test_dlna_catalog_items.py -v`
Expected: FAIL，容器查询与媒体变体尚未实现。

- [ ] **Step 3: 实现容器查询与媒体策略**

0. `list_children` 对非根容器先计算 `limit = min(count or cfg.dlna.max_items_per_container, cfg.dlna.max_items_per_container)`，用 `start` 作为 offset 调用对应 `_page_*`；`_page_*` 返回的 total 不因 limit 截断。
1. `_page_folder`：`parse_favorites_tags(folder.tags)`；`folder_ratings = (set(params.rating) & cfg.dlna.effective_ratings) if params.rating else cfg.dlna.effective_ratings`；空交集返回 `([], 0)`；`repo.query_dlna(params, frozenset(folder_ratings), offset, limit)`。
2. `_page_my_favorites` / `_page_recent` / `_page_random`：分别调用 Task 2 的 DAO 方法；`total` 直接使用 DAO 返回真实值。
3. `_make_image(image, object_id, parent_id)`：标题 `yande-<id>`，`date` 用 `image.created_at.isoformat()`（可为 None），`album_art_uri="/thumbnail/<id>.jpg"`，`media` 由 `_media_for` 选择。
4. `_media_for(image)`：按 `media_source` 选择；`auto` 仅 JPEG 原图直出，其他走预览；`preview` 全部预览；`original` 全部原图。返回 `DlnaMedia`，预览缺失时 `needs_generation=True`。
5. `resolve_media`：校验图片存在、`down_flag=True`、rating 在 `effective_ratings`；`ext` 必须等于所选变体扩展名；返回 `_media_for`；否则 `None`。
6. `resolve_thumbnail` / `resolve_original` 先按图片存在、`down_flag=True`、rating 允许校验；缩略图返回预览变体（缺失时 `needs_generation=True`），原图返回原图 `DlnaMedia`；`ensure_preview` 命中缓存直接返回，否则 `GalleryService.generate_preview(image_id, file_ext)`，失败返回 None。
7. `system_update_id` 用可见容器集合、收藏夹 `updated_at`、`MyFavoriteDao.max_created_at`、`DownloadTaskDao.max_completed_at`、有效评级、随机 seed 做稳定 hash，返回正整数。
8. `get_object` 对图片 ID 解析出 parent，验证父容器可见、图片存在且 rating 允许；容器 `BrowseMetadata` 返回实际 child_count（根除外）。

- [ ] **Step 4: 运行测试确认通过**

Run: `PYTHONPATH=backend .venv/bin/python -m pytest unit_test/services/test_dlna_catalog_items.py -v`
Expected: PASS。

---

### Task 5: DIDL-Lite 序列化

**Files:**
- Create: `backend/src/infrastructure/dlna/didl.py`
- Test: `unit_test/infrastructure/test_dlna_didl.py`

**Interfaces:**
- Produces: `xml_text(value: str) -> str`、`xml_attr(value: str) -> str`、`didl_xml(objects: Sequence[DlnaContainer | DlnaImage], base_uri: str) -> str`。
- `didl_xml` 返回不带 XML 声明的 DIDL-Lite；容器/图片字段按设计文档 §6.3。

- [ ] **Step 1: 写失败测试**

```python
def test_container_and_item_didl():
    xml = didl_xml([container, image], "http://192.168.1.2:8200")
    assert "<container id=\"folder:1\" parentID=\"0\"" in xml
    assert "object.container.storageFolder" in xml
    assert "<item id=\"item:1:10\"" in xml
    assert "object.item.imageItem.photo" in xml
    assert "http-get:*:image/jpeg:DLNA.ORG_OP=01" in xml
    assert "DLNA.ORG_CI=1" in xml
    assert "http://192.168.1.2:8200/thumbnail/10.jpg" in xml

def test_didl_namespaces_and_escaping():
    xml = didl_xml([container], "http://192.168.1.2:8200")
    assert "xmlns:dc=" in xml and "xmlns:upnp=" in xml
    assert "xmlns:dlna=" in xml and "xmlns:sec=" in xml
    assert xml_attr("A & B") == "A &amp; B"
    assert xml_text("A < B") == "A &lt; B"
```

再补：`child_count=None` 省略 `childCount`；`CI=0` 原图；`size` 可选；标题引号/中文可用。

- [ ] **Step 2: 运行测试确认失败**

Run: `PYTHONPATH=backend .venv/bin/python -m pytest unit_test/infrastructure/test_dlna_didl.py -v`
Expected: FAIL，模块不存在。

- [ ] **Step 3: 实现序列化**

手写字符串序列化，不依赖通用 XML 库直接嵌入 SOAP：
1. `xml_text` 只替换 `&`、`<`、`>`；
2. `xml_attr` 转义 `&`、`<`、`>`，优先使用值中不存在的引号作为属性定界符；两种引号都存在时再转义 `"`；
3. 根节点写 `xmlns:dc/upnp/dlna/sec`；容器/图片按设计文档字段输出；`res` 的 `protocolInfo` 按 `DLNA.ORG_OP=01;DLNA.ORG_CI=<0|1>;DLNA.ORG_FLAGS=00f00000000000000000000000000000`；
4. URL 用 `base_uri.rstrip("/") + media.url_path` 和 `album_art_uri`。

- [ ] **Step 4: 运行测试确认通过**

Run: `PYTHONPATH=backend .venv/bin/python -m pytest unit_test/infrastructure/test_dlna_didl.py -v`
Expected: PASS。

---

### Task 6: 协议服务与 async-upnp-client 接入

**Files:**
- Modify: `pyproject.toml`、`uv.lock`（新增 `async-upnp-client`）
- Create: `backend/src/infrastructure/dlna/device.py`
- Test: `unit_test/infrastructure/test_dlna_protocol.py`

**Interfaces:**
- Produces: `ContentDirectoryService(requester, catalog)`；动作 `Browse`、`Search`、`GetSearchCapabilities`、`GetSortCapabilities`、`GetSystemUpdateID`。
- Produces: `ConnectionManagerService(requester)`；`MsMediaReceiverRegistrarService(requester)`。
- Produces: `build_media_server_device(catalog, *, friendly_name: str, udn: str) -> type[UpnpServerDevice]`；返回动态 MediaServer 设备类，`DEVICE_DEFINITION` 为 `MediaServer:1`，`SERVICES` 绑定 catalog。
- Produces: `DlnaObjectNotFound` → `UpnpActionError(error_code=701, error_desc="No such object")`；其他异常 → 501。

- [ ] **Step 1: 写失败测试**

```python
from types import SimpleNamespace
from async_upnp_client.aiohttp import AiohttpRequester

async def test_browse_root_returns_didl():
    catalog = FakeCatalog()
    svc = ContentDirectoryService(requester=AiohttpRequester(), catalog=catalog)
    svc._device = SimpleNamespace(base_uri="http://192.168.1.2:8200")
    result = await svc.async_handle_action(
        "Browse", BrowseFlag="BrowseDirectChildren", Filter="*",
        ObjectID="0", StartingIndex=0, RequestedCount=0, SortCriteria="",
    )
    assert result["NumberReturned"] == 1
    assert result["TotalMatches"] == 1
    assert "DIDL-Lite" in result["Result"]

async def test_unknown_object_is_701():
    svc = ContentDirectoryService(requester=AiohttpRequester(), catalog=FakeCatalog())
    svc._device = SimpleNamespace(base_uri="http://192.168.1.2:8200")
    with pytest.raises(UpnpActionError) as exc:
        await svc.async_handle_action("Browse", BrowseFlag="BrowseDirectChildren",
            Filter="*", ObjectID="folder:999", StartingIndex=0, RequestedCount=0, SortCriteria="")
    assert exc.value.error_code == 701
```

再补：`Search` 走容器子项；`GetSystemUpdateID`；`ConnectionManager.GetProtocolInfo`；`X_MS` 三个动作返回 1；`build_media_server_device` 的 `DEVICE_DEFINITION.device_type == "urn:schemas-upnp-org:device:MediaServer:1"` 且服务数量为 3。

- [ ] **Step 2: 安装依赖并运行测试确认失败**

Run: `uv add "async-upnp-client>=0.49,<0.50"`
Run: `PYTHONPATH=backend .venv/bin/python -m pytest unit_test/infrastructure/test_dlna_protocol.py -v`
Expected: FAIL，协议服务尚未实现。

- [ ] **Step 3: 实现协议服务**

1. `ContentDirectoryService` 继承 `UpnpServerService`，`__init__(self, requester, catalog)` 保存 catalog 后调用 super；定义 `SERVICE_DEFINITION`、`STATE_VARIABLE_DEFINITIONS`、`Browse`/`Search` 等 `@callable_action`。
2. `Browse`：`BrowseMetadata` 用 `catalog.get_object`，`BrowseDirectChildren` 用 `catalog.list_children`；用 `didl_xml(objects, self.device.base_uri)`；`TotalMatches` 用 catalog 返回值；`UpdateID = catalog.system_update_id()`；异常转 `UpnpActionError`。
3. `Search`：对 `ContainerID` 调 `catalog.list_children`，忽略 `SearchCriteria`。
4. `ConnectionManagerService` 实现 `GetProtocolInfo`（返回四字段 `http-get:*:image/jpeg:*,http-get:*:image/png:*,http-get:*:image/webp:*`）、`GetCurrentConnectionIDs`、`GetCurrentConnectionInfo`。
5. `MsMediaReceiverRegistrarService` 实现 `IsAuthorized`、`IsValidated`、`RegisterDevice`，均返回 `1`。
6. `build_media_server_device` 用 `type` 生成 `MediaServerDevice` 子类，`DEVICE_DEFINITION` 填 `friendly_name`、`udn=udn`、`manufacturer="Yande.re"`、`device_type="urn:schemas-upnp-org:device:MediaServer:1"`；`SERVICES` 用 `functools.partial` 注入 catalog。

实现备注：`async_upnp_client` 的 `_create_error_action_response` 会把 SOAP `errorDescription` 固定写成 `Action Failed`，但保留 `UpnpActionError.error_code=701`；MVP 接受该库级差异，`No such object` 作为服务内部 `error_desc` 传入，客户端 PoC 再验证是否必须替换 action handler。

- [ ] **Step 4: 运行测试确认通过**

Run: `PYTHONPATH=backend .venv/bin/python -m pytest unit_test/infrastructure/test_dlna_protocol.py -v`
Expected: PASS。

---

### Task 7: DlnaServer、媒体路由与预览补齐

**Files:**
- Create: `backend/src/infrastructure/dlna/server.py`
- Create: `backend/src/infrastructure/dlna/media.py`
- Test: `unit_test/infrastructure/test_dlna_media_route.py`
- Test: `unit_test/infrastructure/test_dlna_server.py`

**Interfaces:**
- Produces: `media_route(request, catalog)`、`thumbnail_route(request, catalog)`；返回 `aiohttp.web.StreamResponse`。
- Produces: `DlnaServer(catalog, *, host: str, port: int, udn: str, device_name: str)`；`async start()`、`async stop()`、`running` 属性。
- Produces: `detect_local_ipv4() -> str`、`load_or_create_udn(path: Path) -> str`。

- [ ] **Step 1: 写失败测试**

```python
async def test_media_route_serves_file(tmp_path):
    path = tmp_path / "1.jpg"
    path.write_bytes(b"jpeg")
    catalog = FakeCatalog(media=DlnaMedia(path, "/media/1.jpg", "image/jpeg", False, 4))
    req = make_mocked_request("GET", "/media/1.jpg", match_info={"filename": "1.jpg"})
    resp = await media_route(req, catalog=catalog)
    assert resp.status == 200
    assert resp.headers["Content-Type"] == "image/jpeg"

async def test_thumbnail_falls_back_to_jpeg_original(tmp_path):
    # preview 缺失且 ensure_preview 返回 None；original 为 JPEG
    # thumbnail_route 返回 200，MIME 为 image/jpeg

async def test_dlna_server_start_stop(monkeypatch):
    fake = FakeUpnpServer()
    monkeypatch.setattr("src.infrastructure.dlna.server.UpnpServer", lambda *a, **k: fake)
    server = DlnaServer(FakeCatalog(), host="192.168.1.2", port=8200, udn="uuid:test", device_name="Test")
    await server.start()
    assert server.running is True and fake.started is True
    await server.stop()
    assert server.running is False and fake.stopped is True
```

再补：未知/未下载/rating 不允许返回 404；`ext` 不匹配返回 404；`thumbnail_route` 非 JPEG 原图失败返回 404；`DlnaServer` 的 `ROUTES` 含 `/media/{filename}` 和 `/thumbnail/{filename}`；`load_or_create_udn` 持久化并复用 UUID。

- [ ] **Step 2: 运行测试确认失败**

Run: `PYTHONPATH=backend .venv/bin/python -m pytest unit_test/infrastructure/test_dlna_media_route.py unit_test/infrastructure/test_dlna_server.py -v`
Expected: FAIL，模块不存在。

- [ ] **Step 3: 实现媒体路由与服务器**

1. `media.py`：解析 `filename` 为 `<int>.<ext>`；`media_route` 调 `resolve_media`；`needs_generation` 时经 per-image `asyncio.Lock` + 全局 `asyncio.Semaphore(2)` 调用 `asyncio.to_thread(catalog.ensure_preview, ...)`；成功后返回 `web.FileResponse`，头含 `Content-Type`、`Accept-Ranges: bytes`、`contentFeatures.dlna.org`、`transferMode.dlna.org: Interactive`；失败返回 404。
2. `thumbnail_route`：调 `resolve_thumbnail`；缺失时同样补齐；失败后仅当 `resolve_original` 返回 `image/jpeg` 才回退原图，否则 404。
3. `server.py`：`DlnaServer.start` 用 `build_media_server_device(catalog, friendly_name=device_name, udn=udn)` 生成设备类，设置 `device_cls.ROUTES` 为 media/thumbnail 路由；`UpnpServer(device_cls, source=(host, 0), http_port=port)`；`async_start` 成功后置 `running`；`stop` 调 `async_stop`。
4. `detect_local_ipv4` 用 UDP 路由探测，失败后枚举非回环 IPv4；`load_or_create_udn` 读取/写入 `uuid` 文件，返回 `uuid:<uuid4>`。

- [ ] **Step 4: 运行测试确认通过**

Run: `PYTHONPATH=backend .venv/bin/python -m pytest unit_test/infrastructure/test_dlna_media_route.py unit_test/infrastructure/test_dlna_server.py -v`
Expected: PASS。

---

### Task 8: DlnaLifecycle、配置服务与 API

**Files:**
- Create: `backend/src/lifecycle/dlna.py`
- Modify: `backend/src/__init__.py`
- Modify: `backend/src/services/config.py`
- Modify: `backend/src/api/v1/config.py`
- Test: `unit_test/lifecycle/test_dlna_lifecycle.py`
- Test: `unit_test/services/test_config_dlna.py`
- Test: `unit_test/api/v1/test_config_dlna_route.py`

**Interfaces:**
- Produces: `DlnaLifecycle.lifespan(app)`、`DlnaLifecycle.apply_config(cfg: Config | None = None) -> bool`；类级 `_build_server(cfg: Config)` 可在测试中替换。
- Produces: `ConfigService.get_dlna_config() -> DlnaConfig`、`ConfigService.update_dlna_config(dlna_config) -> bool`；`reset_map` 增加 `dlna`。
- Produces: `GET /api/v1/config/dlna`、`PUT /api/v1/config/dlna`；PUT 保存后调用 `await DlnaLifecycle.apply_config()`。

- [ ] **Step 1: 写失败测试**

```python
async def test_enabled_starts_and_disabled_stops(monkeypatch):
    fake = FakeServer()
    monkeypatch.setattr(DlnaLifecycle, "_build_server", lambda cfg: fake)
    assert await DlnaLifecycle.apply_config(Config(dlna=DlnaConfig(enabled=True))) is True
    assert fake.started is True
    assert await DlnaLifecycle.apply_config(Config(dlna=DlnaConfig(enabled=False))) is True
    assert fake.stopped is True

async def test_live_fields_do_not_restart(monkeypatch):
    fake = FakeServer()
    monkeypatch.setattr(DlnaLifecycle, "_build_server", lambda cfg: fake)
    await DlnaLifecycle.apply_config(Config(dlna=DlnaConfig(enabled=True, rating_mode=[Rating.S])))
    await DlnaLifecycle.apply_config(Config(dlna=DlnaConfig(enabled=True, rating_mode=[])))
    assert fake.start_count == 1
```

API 测试：`PUT /api/v1/config/dlna` 返回 200 并调用 `apply_config`；`rating_mode=[]` 保存成功；非法 rating 返回 422；`POST /config/reset?section=dlna` 重置后触发应用。

- [ ] **Step 2: 运行测试确认失败**

Run: `PYTHONPATH=backend .venv/bin/python -m pytest unit_test/lifecycle/test_dlna_lifecycle.py unit_test/services/test_config_dlna.py unit_test/api/v1/test_config_dlna_route.py -v`
Expected: FAIL，生命周期与配置入口尚不存在。

- [ ] **Step 3: 实现生命周期与配置入口**

1. `DlnaLifecycle`：`@asynccontextmanager lifespan` 启动时 `await apply_config(config)`，finally `await stop`；`apply_config` 用 `asyncio.Lock` 串行；`enabled/port/advertise_ip/device_name` 变化才 stop/start；`rating_mode/media_source/max_items` 只更新 `_applied`；`_build_server(cfg)` 用 `DlnaCatalogService(cfg=cfg)`、`load_or_create_udn(path_constant.user_config_dir / "dlna" / "uuid")`、`cfg.dlna.advertise_ip or detect_local_ipv4()`、`DlnaServer(..., port=cfg.dlna.port, device_name=cfg.dlna.device_name)`。
2. `__init__.py` 在 `SchedulerLifecycle` 之后 `LifespanRegistry.register(DlnaLifecycle.lifespan)`。
3. `ConfigService` 增加 get/update；`update_dlna_config` 只负责校验并写配置；`reset_map` 增加 `dlna`。
4. `api/v1/config.py` 增加 GET/PUT `/dlna`；PUT 保存后 `if not await DlnaLifecycle.apply_config(): raise APIException(CONFIG_UPDATE_ERROR)`；reset 在 `section == "dlna"` 时同样 apply。
5. reset 路由的 Query 描述加入 `dlna`；`reset_map` 是实际白名单，不再修改未使用的 `ResetConfig` 模型。

- [ ] **Step 4: 运行测试确认通过**

Run: `PYTHONPATH=backend .venv/bin/python -m pytest unit_test/lifecycle/test_dlna_lifecycle.py unit_test/services/test_config_dlna.py unit_test/api/v1/test_config_dlna_route.py -v`
Expected: PASS。

---

### Task 9: 前端 DLNA 配置分区

**Files:**
- Create: `frontend/src/views/config/DlnaConfigSection.vue`
- Modify: `frontend/src/views/Config.vue`
- Modify: `frontend/src/views/Config.spec.js`

**Interfaces:**
- Produces: `DlnaConfigSection` props `config: Object`、`saving: Boolean`；emits `save`、`reset`；包含 enabled、device_name、port、advertise_ip、rating_mode 复选组、media_source、max_items_per_container。
- Produces: `Config.vue` 的 `dlnaConfig`、`saveDlnaConfig()`、菜单项 `dlna`、`resetConfig("dlna")`；`loadConfig()` 从 `response.data.dlna` 回填，缺失时用默认值。

- [ ] **Step 1: 写失败测试**

在 `frontend/src/views/Config.spec.js` 增加：

```js
it("renders DLNA menu and saves empty rating_mode", async () => {
  const wrapper = factory()
  await flushPromises()
  expect(wrapper.text()).toContain("DLNA 服务")
  wrapper.vm.dlnaConfig.enabled = true
  wrapper.vm.dlnaConfig.rating_mode = []
  await wrapper.vm.saveDlnaConfig()
  expect(api.put).toHaveBeenCalledWith("/config/dlna", expect.objectContaining({
    enabled: true, rating_mode: [],
  }))
})
```

再补：`loadConfig()` 回填 `dlna`；`rating_mode` 三个复选框可独立勾选；全不选时显示“未选择 = 仅 Safe”；`POST /config/reset?section=dlna` 可触发。

- [ ] **Step 2: 运行测试确认失败**

Run: `cd frontend && npx vitest run src/views/Config.spec.js`
Expected: FAIL，无 DLNA 菜单/表单。

- [ ] **Step 3: 实现前端配置**

1. 新建 `DlnaConfigSection.vue`，使用现有配置分区样式；`rating_mode` 用 `el-checkbox-group` + 三个 `el-checkbox`（`s`/`q`/`e`），空选显示提示；保存按钮 `@click="$emit('save')"`，重置按钮 `@click="$emit('reset')"`。
2. `Config.vue` 新增 `dlnaConfig` reactive 默认值；模板新增菜单和分区；`loadConfig()` 回填；`saveDlnaConfig()` 调 `api.put("/config/dlna", ...)`；`RESET_SECTION_LABELS.dlna = "DLNA 配置"`。
3. `Config.spec.js` 的 `api.get` mock 增加 `dlna` 字段；补齐 `el-checkbox-group`/`el-checkbox` 桩。

- [ ] **Step 4: 运行测试确认通过**

Run: `cd frontend && npx vitest run src/views/Config.spec.js`
Expected: PASS。

---

### Task 10: 文档、全量回归与协议 PoC

**Files:**
- Create: `docs/dlna.md`
- Modify: `desktop/build/build_exe.py`（仅当 Windows 打包验证发现 hidden import 缺失）

**Interfaces:**
- Consumes: Task 1-9 的配置、生命周期、协议与前端。
- Produces: `docs/dlna.md` 中的配置样例、Docker host 网络、Windows 防火墙、故障排查和限制说明。

- [ ] **Step 1: 写文档**

`docs/dlna.md` 必须覆盖：`dlna.enabled` 默认关闭、`rating_mode` 空列表等价 Safe、四个容器及开关联动、收藏夹关闭时最近下载兜底、Docker `network_mode: host`、Windows UDP 1900/TCP 端口、`advertise_ip` 多网卡、无鉴权与局域网边界。

- [ ] **Step 2: 后端全量回归**

Run: `PYTHONPATH=backend .venv/bin/python -m pytest unit_test/ -v --tb=short`
Expected: 全量通过；新增 DLNA 测试全部通过。

- [ ] **Step 3: 前端全量回归**

Run: `cd frontend && npx vitest run`
Expected: 全量通过。

- [ ] **Step 4: 目标客户端 PoC**

1. 启动应用并临时开启 DLNA，确认端口和 SSDP 可达；
2. 在目标电视/VLC 上确认服务器发现、根目录四个容器、收藏夹/我的最爱/随机/最近下载 Browse、图片加载、分页；
3. 验证收藏夹关闭时最近下载兜底、`rating_mode=[]`、无预览图片首次补齐；
4. 验证 Samsung/Xbox 类客户端对 DIDL 转义、`albumArtURI`、`X_MS` 的兼容性；
5. 记录未通过的客户端与现象，作为后续修复输入。

- [ ] **Step 5: Windows 打包验证**

Run: `uv run --with pyinstaller python desktop/build/build_exe.py`
Expected: 构建成功；`_internal` 包含 `aiohttp`、`async_upnp_client`、`defusedxml`。若缺失，在 `desktop/build/build_exe.py` 增加对应 `--hidden-import` / `--collect-submodules` 后重跑并记录。

---

**Plan status:** Draft（待用户审阅）。按 `AGENTS.md` 未包含自动 commit/push。
