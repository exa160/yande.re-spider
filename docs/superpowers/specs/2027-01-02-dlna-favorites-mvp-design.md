# 收藏夹分类 DLNA 服务 — MVP 设计文档

**状态**：已批准（待实施）
**日期**：2027-01-02
**类型**：新功能（内嵌 DLNA/UPnP MediaServer，收藏夹/我的最爱/随机浏览/最近下载虚拟目录）
**前置**：收藏夹、我的最爱、随机浏览、最近下载均已存在；本设计只读复用现有数据，不新增表

---

## 1. 目标

在图库服务内增加一个可由配置开关启停的 DLNA/UPnP MediaServer，把现有收藏体系以虚拟目录形式暴露给局域网电视、播放器和其他 DLNA 客户端。

成功标准：

- `dlna.enabled=false` 时不监听 DLNA 端口、不发送 SSDP 广播；
- 开启后设备可被发现，根目录按固定顺序展示：我的最爱、随机浏览、最近下载、收藏夹；
- 收藏夹容器跟随 `favorites.enable_favorite_folder`；我的最爱跟随 `favorites.enable_my_favorites`；随机浏览跟随 `favorites.enable_random_browse`；最近下载跟随 `favorites.enable_recent_downloads`；
- 收藏夹总开关关闭时，最近下载强制作为兜底容器出现，即使 `enable_recent_downloads=false`；
- 所有容器只返回本地已下载图片，并统一应用评级过滤；
- `rating_mode=[]` 合法，运行时等价于只允许 Safe；
- 所有容器都有数量上限，避免一次性生成过大的 DIDL-Lite XML；
- 同一张图片只存在一份媒体文件和一份预览缓存，不按容器复制；
- 开关和评级配置变更后无需重启应用；DLNA 总开关和网络/设备标识变更由生命周期处理。

### 1.1 范围内

| 模块 | 范围 |
|---|---|
| 配置 | 新增 `DlnaConfig`，挂到 `Config.dlna`；新增 `GET/PUT /api/v1/config/dlna` 和 reset 支持 |
| 生命周期 | 新增 `DlnaLifecycle`，随应用启停，并支持配置热应用 |
| 业务层 | 新增 `DlnaCatalogService`：根目录、容器、图片、媒体变体、评级过滤、回退和上限 |
| 协议层 | 新增 `infrastructure/dlna`：MediaServer 设备、ContentDirectory、ConnectionManager、X_MS_MediaReceiverRegistrar、SSDP、DIDL、媒体 HTTP 路由 |
| 数据访问 | 只读复用 `FavoriteDao`、`YandeDataRepository`、`MyFavoriteDao`、`DownloadTaskDao`；补少量只读查询和共享标签解析 |
| 前端 | 新增 DLNA 配置分区；评级使用多选复选框，空选提示“按 Safe 处理” |
| 文档 | 新增 Docker/Windows 网络与防火墙说明 |

### 1.2 不在范围内（YAGNI）

- 不做视频/音频、转码、字幕、投屏渲染器（MediaRenderer）；
- 不做全尺寸 PNG/WebP 转 JPEG 缓存；非 JPEG 原图使用现有 600px 预览；
- 不做 GENA 事件订阅，仅提供 `SystemUpdateID` 轮询；
- 不做真正的 DLNA Search 表达式解析；`Search` 作为兼容动作映射到 `BrowseDirectChildren`；
- 不做用户鉴权、访问令牌、容器级访问控制；DLNA 无鉴权，默认关闭且只建议局域网使用；
- 不新增收藏夹/我的最爱/随机/最近下载的独立 DLNA 开关；只跟随现有开关；
- 不改 `middleware/` 目录；DLNA 不是 ASGI 请求中间件；
- 不改数据库表结构，不引入迁移；
- 不做 IPv6 SSDP、多用户、多个 DLNA 实例；MVP 仅 IPv4、单实例；
- 不实现 `SortCriteria` 和 `ContainerUpdateIDs` 事件；容器顺序固定。

## 2. 架构决策

### 2.1 不放在 middleware

`backend/src/middleware/` 的职责是 ASGI 请求处理（session、errors、loggers、frontend static）。DLNA 是长期运行的独立网络服务，有自己的 TCP/SSDP 监听和启停生命周期，不参与 FastAPI 请求链。

采用：

```text
backend/src/services/dlna.py                 # 目录、过滤、媒体变体策略（业务层）
backend/src/infrastructure/dlna/server.py    # DlnaServer：UpnpServer 启停、SSDP/HTTP
backend/src/infrastructure/dlna/device.py    # MediaServer 设备与三类服务定义
backend/src/infrastructure/dlna/didl.py      # DIDL-Lite 序列化
backend/src/infrastructure/dlna/media.py     # /media、/thumbnail HTTP 路由
backend/src/lifecycle/dlna.py                # 生命周期 + 配置重载
```

依赖方向：`lifecycle` 组装 `DlnaServer` 和 `DlnaCatalogService`；`DlnaServer` 通过注入的 catalog 回调提供目录和媒体解析，不反向 import 业务模块。`DlnaCatalogService` 可以调用 DAO 和 `GalleryService.generate_preview`。

### 2.2 协议层选型

使用 `async-upnp-client`（PyPI `async-upnp-client`，Apache-2.0）作为协议骨架：

- 提供 `UpnpServer`、`UpnpServerDevice`、`UpnpServerService`、`callable_action`、SSDP 搜索响应和周期广播；
- 自带 aiohttp HTTP 服务，可挂载设备描述、SCPD、SOAP 控制路由和自定义 `ROUTES`；
- 运行在现有 uvicorn 的 asyncio 事件循环中，不需要额外进程；
- 版本 0.49.x 要求 Python >=3.11，项目当前要求 Python >=3.12；
- 传递依赖包括 `aiohttp`、`python-didl-lite`、`defusedxml`、`voluptuous`。

不选用完整媒体服务器（Gerbera/MiniDLNA/Jellyfin）作为运行依赖：它们需要外部进程或重量级运行时，且无法直接读取本项目收藏夹标签语义。

### 2.3 虚拟视图，不复制媒体

所有容器都是运行时计算出来的逻辑视图。同一张图片可以出现在多个容器，但：

- `yande_data`、`my_favorite`、`download_task` 仍只有一份记录；
- 原图只有一个 `downloads/originals/<id>.<ext>`；
- 预览只有一个 `downloads/previews/<id>.jpg`，按 `image_id` 共享；
- 不同容器使用不同 ObjectID，但 `res` 媒体 URL 指向同一个 `image_id`；
- 容器只增加 Browse 查询和 XML 构造开销，不增加持久化副本。

### 2.4 开关联动

| 现有开关 | DLNA 行为 |
|---|---|
| `favorites.enable_favorite_folder` | 控制所有 `folder:<id>` 收藏夹容器；关闭时隐藏全部收藏夹 |
| `favorites.enable_my_favorites` | 控制 `my-favorites` 容器 |
| `favorites.enable_random_browse` | 控制 `random` 容器 |
| `favorites.enable_recent_downloads` | 控制正常情况下的 `recent-downloads` 容器；收藏夹关闭时该容器被强制作为兜底 |
| `favorites.enable_favorite_autodownload` | 与 DLNA 展示无关，不参与 |
| `dlna.enabled` | DLNA 服务总开关；关闭时不监听端口、不广播 |

收藏夹/我的最爱/随机/最近下载开关在每次 Browse 时实时读取，变更后无需重启 DLNA。

## 3. 配置设计

### 3.1 `DlnaConfig`

在 `backend/src/common/settings.py` 新增：

```python
class DlnaConfig(ConfigModel):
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
```

`Config` 增加 `dlna: DlnaConfig = DlnaConfig()`。`rating_mode` 使用 `src.common.constant.Rating` 枚举值：`s`=Safe、`q`=Questionable、`e`=Explicit。

### 3.2 `rating_mode` 语义

- 三个选项独立勾选，允许空列表；
- 默认配置写 `[s]`；若用户全部取消勾选，保存 `[]`；
- 运行时有效集合：`set(rating_mode) or {Rating.S}`；
- 保存时去重，并按 `Safe → Questionable → Explicit` 固定顺序输出；
- 不做 `min_length=1` 限制；
- 收藏夹 tags 中自带的 `rating:*` 与有效集合取交集；
- 收藏夹、我的最爱、随机浏览、最近下载、最近下载兜底容器以及媒体路由全部使用同一有效集合。

### 3.3 生效方式

`PUT /api/v1/config/dlna` 保存后调用 `DlnaLifecycle.apply_config()`：

| 配置变化 | 处理 |
|---|---|
| `enabled` | 停止或启动 DLNA 服务 |
| `port`、`advertise_ip`、`device_name` | 需要重启 DLNA 服务；`device_name` 变化保留同一 UDN |
| `rating_mode`、`media_source`、`max_items_per_container` | 实时读取，不重启服务 |
| `favorites.*` 开关 | 不触发 DLNA 重启，下一次 Browse 生效 |

启动失败不阻塞主应用：记录错误日志；配置接口返回失败信息；配置保留，用户修正端口后重试。关闭服务失败也要记录日志，但不得让应用关闭流程异常。

## 4. 虚拟目录

### 4.1 根目录与顺序

```text
0（根）
├── my-favorites        我的最爱（enable_my_favorites）
├── random              随机浏览（enable_random_browse）
├── recent-downloads    最近下载（enable_recent_downloads 或收藏夹关闭兜底）
├── folder:1            收藏夹 A（enable_favorite_folder）
├── folder:2            收藏夹 B
└── ...
```

根目录直接列出容器，不加额外的“收藏夹”父目录。顺序固定为虚拟容器在前、收藏夹在后；收藏夹按 `FavoriteFolder.sort_order` 升序。

可见性计算：

```python
recent_visible = (
    config.favorites.enable_recent_downloads
    or not config.favorites.enable_favorite_folder
)
```

因此当收藏夹总开关关闭时，`recent-downloads` 必定出现；即使 `enable_recent_downloads=false` 也出现。收藏夹开启时，最近下载仍只跟随自己的开关。

### 4.2 ObjectID

| 对象 | ObjectID | parentID |
|---|---|---|
| 根容器 | `0` | `-1` |
| 我的最爱容器 | `my-favorites` | `0` |
| 随机浏览容器 | `random` | `0` |
| 最近下载容器 | `recent-downloads` | `0` |
| 收藏夹容器 | `folder:<folder_id>` | `0` |
| 我的最爱图片 | `my-favorite:<image_id>` | `my-favorites` |
| 随机浏览图片 | `random:<image_id>` | `random` |
| 最近下载图片 | `recent:<image_id>` | `recent-downloads` |
| 收藏夹图片 | `item:<folder_id>:<image_id>` | `folder:<folder_id>` |

同一张图片在不同容器中有不同 ObjectID，避免一个 ID 对应多个父容器。所有 ID 的 `<image_id>` 必须是整数；收藏夹 ID 必须能在当前 `FavoriteFolder` 中找到。

### 4.3 容器数据口径

| 容器 | 来源 | 过滤 | 排序 | 总数口径 |
|---|---|---|---|---|
| `folder:<id>` | `FavoriteFolder.tags` 查询 `yande_data` | `down_flag=True` + 标签查询 + 有效评级 | 固定 `id DESC` | 过滤后实际总数 |
| `my-favorites` | `my_favorite JOIN yande_data` | `down_flag=True` + 有效评级 | `my_favorite.created_at DESC, image_id DESC` | 过滤后实际总数 |
| `random` | `yande_data` 已下载图片 | `down_flag=True` + 有效评级 | 稳定 seed 的确定性随机 | 过滤后实际总数 |
| `recent-downloads` | `download_task` 完成记录 JOIN `yande_data` | `status=completed`、`completed_at IS NOT NULL`、`down_flag=True` + 有效评级 | `MAX(completed_at) DESC, image_id DESC` | 过滤后实际总数 |

标签查询必须复用 `YandeDataRepository._tag_filter` 的语义，支持 `*` 通配和 `-` 排除。实施时把 `FavoritesService._parse_tags_to_params` 抽成共享解析器，并修正其丢弃负标签的问题；DLNA 和收藏夹共用同一解析器，避免两套语义漂移。该修正会同步修复现有收藏夹本地查询忽略负标签的问题，需补回归测试。

现有 `/my_favorites/images`、随机浏览、最近下载查询没有完整评级过滤；DLNA 新增只读查询方法，不改变这些现有接口的行为。

“最近下载”按 `image_id` 去重，取 `MAX(completed_at)`；重复下载同一张图只出现一次。与现有最近下载功能保持一致。

### 4.4 分页与上限

`max_items_per_container` 默认 200，是**单次 Browse 响应上限**，不是容器总数上限，也不是永久删除数据：

- 所有容器：`TotalMatches` 为过滤后的实际总数；`NumberReturned` 最多返回 200；
- 随机浏览、最近下载同样返回真实总数，并支持 `StartingIndex` / `RequestedCount` 分页；不截断容器总项数；
- `RequestedCount=0` 表示不限量，但单次仍最多返回 200；
- 支持 `StartingIndex`；超出范围时返回空列表和正确的 `TotalMatches`；
- `SortCriteria` 忽略，按固定顺序返回；
- 根目录 `childCount` 为可见容器数（可能大于本次返回数量）；根目录列出的子容器省略 `childCount`，避免对每个收藏夹实时 COUNT；
- 根目录同样受 `max_items_per_container` 上限；`TotalMatches` 为可见容器数，`NumberReturned` 最多 200；
- 具体容器的 `BrowseMetadata` 给出 `childCount`：均为过滤后实际总数（随机/最近也不截断）；
- `BrowseDirectChildren` 的 `TotalMatches` 按同一口径返回。

随机浏览的 seed 在 DLNA 服务启动时生成并保持到进程重启；同一 seed 用于该实例内所有随机 Browse 和分页，保证列表稳定。

随机/最近下载的分页基于当前查询结果；翻页期间新增下载完成或收藏变化可能造成 offset 偏移，这是现有 offset 分页的固有性质，MVP 接受，后续可改为游标或快照分页。

上限同时适用于 `Search`（映射到 `BrowseDirectChildren`）。

### 4.5 资源边界

- 不按容器创建数据库表、文件副本或独立预览缓存；
- 同一张图片出现在多个容器时，只有 ObjectID 不同，媒体 URL 和预览文件共享；
- 不预生成全部预览图；只在媒体/缩略图请求或需要时生成；
- 如果后续增加列表缓存，必须按 `image_id` 共享图片元数据，或使用有界 TTL 缓存，不能按容器无限复制；
- 根目录不逐收藏夹实时 COUNT；容器内分页查询按需执行。

## 5. 媒体输出

### 5.1 `media_source`

| 模式 | JPEG 原图 | PNG/WebP/GIF 原图 |
|---|---|---|
| `auto`（默认） | 原图 | 现有 JPEG 预览 |
| `preview` | 预览 | 预览 |
| `original` | 原图 | 原图 |

预览最大 600×600。`auto` 优先兼容性；如果电视端需要全尺寸 JPEG，后续再加独立的 DLNA 全尺寸转换缓存，不在本 MVP 范围。

### 5.2 媒体路由

- `GET/HEAD /media/<image_id>.<ext>`：按 `media_source` 返回原图或预览；扩展名必须与实际响应类型一致；
- `GET/HEAD /thumbnail/<image_id>.jpg`：始终返回预览 JPEG，用于 `upnp:albumArtURI`；
- 媒体路由再次校验 `down_flag=True` 和有效评级；未知/未下载/评级不允许返回 404；
- 文件路径由数据库中的 ID 和扩展名生成，不接收用户传入路径；
- 支持 GET/HEAD、`Content-Length`、`Accept-Ranges: bytes`；原图/预览按需支持 Range 206；
- 响应头设置 `Content-Type`、`contentFeatures.dlna.org`、`transferMode.dlna.org`；
- 预览不存在时按需生成，规则见 5.4；同一 `image_id` 的首次并发请求需要轻量锁或信号量，避免重复生成；
- 媒体 URL 按 `image_id` 共享，不按容器生成不同文件。

媒体路由不做“该图片是否属于某个当前可见容器”的成员校验；只做 `down_flag` 和评级校验。DLNA 无鉴权，默认关闭，不应暴露到公网。

### 5.3 缩略图

每个图片 item 的 `upnp:albumArtURI` 指向 `/thumbnail/<image_id>.jpg`，避免电视为了缩略图下载大原图。缩略图与预览共用 `downloads/previews/<id>.jpg`，不产生第二份缓存。

### 5.4 缺失预览的处理

预览文件位于 `downloads/previews/<image_id>.jpg`；不预生成全部预览，也不在 MVP 做后台批量预热。缩略图或需要预览的媒体请求按以下顺序处理：

1. 预览已存在：直接返回缓存文件；
2. 预览不存在、原图存在：调用现有 `GalleryService.generate_preview(image_id, file_ext)` 在 `asyncio.to_thread` 中生成，复用 600×600、RGBA→RGB、JPEG quality=85 的现有逻辑；
3. 生成成功：写入同一预览路径并返回；
4. 原图不存在或生成失败：记录带 `image_id` 的 warning；缩略图路由在原图存在且为 JPEG 时回退返回原图 JPEG，否则返回 404；媒体路由返回 404，不把 item 已声明的 JPEG 变体偷偷改成 PNG/WebP；
5. 不生成占位图、不创建第二份缩略图目录、不按容器复制预览。

并发生成控制：

- 按 `image_id` 使用轻量锁，拿到锁后再次检查预览文件是否已存在；
- 全局使用信号量限制同时生成数量（默认 2，常量），避免多个电视同时翻页时占满 CPU；
- 缩略图和媒体路由共用同一把锁和同一个预览路径；
- 生成失败不抛出到 Browse 流程，只影响对应媒体/缩略图请求。

因此，已有预览的图片走缓存；没有预览的图片首次请求时补齐，之后共享缓存；原图损坏或格式不支持时按上述降级策略处理。

## 6. 协议实现

### 6.1 设备与服务

- 设备类型：`urn:schemas-upnp-org:device:MediaServer:1`
- `ContentDirectory:1`
- `ConnectionManager:1`
- `X_MS_MediaReceiverRegistrar:1`（Xbox、Windows Media Player、部分 Samsung 固件需要）

设备描述：`friendlyName=device_name`，`manufacturer=Yande.re`，稳定 UDN，可选设备图标。UDN 持久化到 `user_config_dir/dlna/uuid`，不随重启变化。

### 6.2 ContentDirectory 动作

- `Browse`：支持 `BrowseMetadata` 和 `BrowseDirectChildren`；参数 `ObjectID`、`BrowseFlag`、`Filter`、`StartingIndex`、`RequestedCount`、`SortCriteria`；返回 `Result`、`NumberReturned`、`TotalMatches`、`UpdateID`。
- `Search`：声明以兼容部分电视；实现为对 `ContainerID` 执行 `BrowseDirectChildren`，忽略 `SearchCriteria`。
- `GetSearchCapabilities`、`GetSortCapabilities`：返回固定能力字符串或空字符串；不承诺真正排序。
- `GetSystemUpdateID`：返回轻量指纹。指纹包含可见容器集合、收藏夹 `updated_at`、我的最爱/最近下载的最大时间、有效评级集合和随机 seed；不直接用当前时间，避免无意义刷新。

`BrowseMetadata`：根和容器返回容器自身，图片返回 item 自身；`BrowseDirectChildren` 只对容器有效。

未知 ObjectID、已删除收藏夹、开关关闭的容器返回 SOAP `701 No such object`；内部查询异常返回 `501 Action Failed`，不返回裸 HTTP 错误页。

### 6.3 DIDL-Lite

- 根容器：`upnp:class=object.container`；虚拟容器和收藏夹：`object.container.storageFolder`；
- 图片：`upnp:class=object.item.imageItem.photo`；
- 容器字段：`id`、`parentID`、`restricted=1`、`searchable=1`、`dc:title`；根容器可带 `childCount`；
- 容器标题：根为 `device_name`；`my-favorites` 为“我的最爱”；`random` 为“随机浏览”；`recent-downloads` 为“最近下载”；`folder:<id>` 为 `FavoriteFolder.name`；
- 图片字段：`id`、`parentID`、`restricted=1`、`dc:title`（如 `yande-<id>`）、`dc:date`（图源创建时间）、`upnp:class`、`res`、`upnp:albumArtURI`；
- `res` 的 `protocolInfo` 使用 `http-get:*:<mime>:DLNA.ORG_OP=01;DLNA.ORG_CI=<0|1>;DLNA.ORG_FLAGS=<image flags>`；不填 `DLNA.ORG_PN`，避免声明不匹配的 JPEG 规格；
- 转换后的预览标 `CI=1`；原图标 `CI=0`；
- 原图可填 `size`/`resolution`；按需生成的预览可省略 `size`；
- DIDL-Lite 根节点保留 `xmlns:dc`、`xmlns:upnp`、`xmlns:dlna`、`xmlns:sec`；
- 属性/文本转义使用目标客户端验证过的策略。已知 Samsung 简化解析器对 `&#34;`/`&quot;` 敏感，不能把通用 XML 序列化结果直接嵌入 SOAP；实施时用 Samsung 兼容的转义和 PoC 验证。

### 6.4 ConnectionManager 与 X_MS

- `ConnectionManager`：`GetProtocolInfo` 返回图片协议；`GetCurrentConnectionIDs` 返回 `0`；`GetCurrentConnectionInfo` 返回默认连接信息；
- `X_MS_MediaReceiverRegistrar`：`IsAuthorized`、`IsValidated`、`RegisterDevice` 返回允许值 `1`；
- 这些服务即使不参与主要 Browse，也必须声明并响应，避免部分电视直接判定服务器无内容。

### 6.5 SSDP 与网络

- `UpnpServer` 使用配置的 `port` 和探测/指定的 `advertise_ip`；
- 只做 IPv4；多网卡或无默认路由时通过 `advertise_ip` 指定；
- 启动时发送 `ssdp:alive`，停止时发送 `ssdp:byebye`；
- 设备描述/控制 URL 使用实际可达的 LAN IP，不能用 `127.0.0.1`；
- Docker 默认 bridge 网络通常无法把 LAN 的 SSDP 组播送到容器；启用 DLNA 时需要 host 网络或等价组播配置；
- Windows 桌面端需要放行 UDP 1900 和 DLNA TCP 端口；安装器/首次启用提示的落地方式在实施阶段处理；
- 主应用绑定 `127.0.0.1` 的桌面模式不影响 DLNA 自己绑定 LAN 地址，但两者端口不能冲突。

## 7. 生命周期与配置接入

### 7.1 `DlnaLifecycle`

- 在 `init_app()` 中与 `DownloadLifecycle`、`SchedulerLifecycle` 一起注册；
- `lifespan`：启动时按 `config.dlna.enabled` 决定是否启动；关闭时停止服务；
- `apply_config()`：由配置接口调用，使用 asyncio.Lock 串行化；按 3.3 的规则决定重启或仅更新实时字段；
- 启动/停止失败只记录日志，不影响主应用退出；
- 测试需要能注入假配置和假 UpnpServer，避免真实 UDP 端口占用。

### 7.2 配置 API 与前端

- `GET /api/v1/config/dlna` 返回 `DlnaConfig`；
- `PUT /api/v1/config/dlna` 保存并调用 `DlnaLifecycle.apply_config()`；失败抛 `CONFIG_UPDATE_ERROR`；
- `ConfigService.reset_map` 和 reset API 的 section 白名单加入 `dlna`；
- 前端新增独立 DLNA 配置分区：enabled、device_name、port、advertise_ip、rating_mode 多选框、media_source、max_items；
- `rating_mode` 复选框允许全部取消；空选时显示“未选择 = 仅 Safe”；
- 保存失败显示后端错误，不把失败伪装成成功；
- 收藏夹配置页不新增 DLNA 开关，继续复用现有开关。

### 7.3 依赖与打包

- `pyproject.toml` 增加 `async-upnp-client`，更新 `uv.lock`；
- 确认 `aiohttp`、`python-didl-lite`、`defusedxml`、`voluptuous` 的版本与许可证；
- Windows PyInstaller 需要验证 aiohttp/async_upnp_client 的 hidden imports 和包体增量；
- Docker 镜像需要验证新增依赖与 host 网络下的运行。

## 8. 测试与验证

### 8.1 单元测试

- 配置：默认 `[s]`；空列表合法且有效集合为 Safe；去重与固定顺序；非法枚举值 422；`max_items` 边界；`port` 边界；
- 目录：四个开关分别控制可见性；收藏夹关闭时最近下载兜底；顺序固定；根目录不逐收藏夹 COUNT；
- 查询：收藏夹标签解析保留负标签和通配；评级交集；我的最爱过滤 `down_flag`；最近下载去重和 `completed_at` 条件；随机 seed 稳定；
- 分页：`StartingIndex`、`RequestedCount=0`、`TotalMatches`、`NumberReturned`、上限；
- ObjectID：重复图片在不同容器中的 ID 不同；未知/已关闭容器返回 701；
- DIDL：容器/图片类、命名空间、`albumArtURI`、`protocolInfo`、`CI`、属性转义；
- 媒体：auto/preview/original 变体；非 JPEG 预览；路径校验；Range/HEAD；预览生成并发锁；
- 缺失预览：缓存命中；无缓存按需生成；并发生成去重；原图缺失/生成失败返回 404；JPEG 缩略图失败回退原图 JPEG；
- 生命周期：开关启停；网络字段重启；实时字段不重启；启动失败不拖垮主应用；
- 资源：同一图片不产生第二份预览/媒体文件；没有新增表。

### 8.2 协议与人工验证

1. 先做最小协议 PoC：只暴露一个收藏夹 + 我的最爱，启动 `UpnpServer`，在目标电视/VLC 上验证发现、Browse 根目录、收藏夹、图片加载、`BrowseMetadata`；
2. 验证收藏夹关闭时最近下载兜底、开关实时变化、`rating_mode=[]`、分页和 200 上限；
3. 验证无预览缓存图片首次加载时按需生成、并发生成去重和失败降级；
4. 验证 Samsung/Xbox/Windows Media Player 类客户端对 DIDL 转义、`albumArtURI`、`X_MS_MediaReceiverRegistrar` 的兼容性；
5. 验证 Docker host 网络、Windows 防火墙和 `advertise_ip` 多网卡场景；
6. 验证停止服务发送 `byebye`、重启后 UDN 不变。

不能只靠单元测试判断 DLNA 兼容性；目标电视验证是 MVP 的验收项。

## 9. 风险与回滚

- **客户端兼容性**：不同电视对 DIDL、转义、X_MS、albumArtURI 要求不同；PoC 不通过时优先修正协议层，不改变收藏夹数据模型；
- **网络发现**：Docker bridge/Windows 防火墙可能导致设备不可见；默认关闭，不影响现有服务；
- **资源**：容器是虚拟视图，但查询和 XML 构造会重复；通过 200 上限、根目录不 COUNT、预览共享和并发锁控制；
- **清晰度**：非 JPEG 原图只有 600px 预览；如需要全尺寸，后续增加独立缓存，不在 MVP；
- **安全**：DLNA 无鉴权，媒体路由只做下载状态和评级校验；默认关闭、默认 Safe、不暴露公网；
- **打包**：Windows PyInstaller 需要验证 aiohttp/async_upnp_client 打包；
- **回滚**：关闭 `dlna.enabled` 即可停止服务；不涉及数据库迁移；新增依赖和代码可独立移除。

## 10. 实施顺序（建议）

1. 协议 PoC：最小 MediaServer + 一个收藏夹 + 我的最爱，目标客户端验证；
2. 共享标签解析和只读查询：收藏夹、我的最爱、随机、最近下载，带评级和分页；
3. `DlnaConfig`、`DlnaLifecycle`、配置 API；
4. DIDL、ContentDirectory、ConnectionManager、X_MS、媒体路由和上限；
5. 前端配置分区、Docker/Windows 文档；
6. 单元测试、协议测试和人工验收。

## 11. 决策记录

| 决策 | 结论 |
|---|---|
| 放置位置 | 不放 `middleware/`；`services/dlna.py` + `infrastructure/dlna/` + `lifecycle/dlna.py` |
| 协议库 | `async-upnp-client`，不引入外部媒体服务器 |
| 容器 | 我的最爱、随机浏览、最近下载、收藏夹，全部虚拟视图 |
| 开关 | 复用 `favorites.*` 开关，不新增容器级开关；收藏夹关闭时最近下载强制兜底 |
| 评级 | `rating_mode` 列表，允许空列表，空列表等价 Safe，默认 `[s]` |
| 数量 | 单次 Browse 最多返回 200；所有容器返回真实总数并支持分页；根目录不逐收藏夹 COUNT |
| 媒体 | 共享原图/预览；auto 默认；缩略图用预览；非 JPEG 预览 600px |
| 持久化 | 不改表；稳定 UDN 存用户配置目录；不复制媒体 |
| 安全 | 默认关闭、默认 Safe、仅局域网；无鉴权 |

---

**已批准**：设计已确认，实施计划见 [2027-01-02-dlna-favorites-mvp.md](../plans/2027-01-02-dlna-favorites-mvp.md)。
