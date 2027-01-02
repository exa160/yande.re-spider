# DLNA 服务配置与部署说明

> 配置 UI 路径：配置中心 → DLNA 配置
>
> **安全边界**：DLNA 协议本身没有鉴权。本服务默认关闭、默认只允许 Safe 评级，仅建议在可信局域网内使用，请勿暴露到公网。

本服务把现有的收藏夹、我的最爱、随机浏览、最近下载以只读虚拟目录形式暴露给局域网内的电视、VLC 和其他 DLNA/UPnP 客户端。所有容器都是运行时计算的逻辑视图，不复制媒体文件、不按容器建立预览缓存，也不修改数据库表结构。

---

## 快速开始

1. 打开配置 UI 的「DLNA 配置」分区（或直接调用 API），开启「启用 DLNA」并保存；
2. 确认 `favorites.*` 中希望展示的容器开关已打开（收藏夹默认开启，我的最爱/随机浏览/最近下载默认关闭）；
3. 确认主机/容器网络与防火墙允许 DLNA 端口（见 [网络与部署](#网络与部署)）；
4. 在电视或 VLC 的「网络/UPnP/DLNA」中刷新设备列表，应出现 `device_name`（默认 `Yande.re Gallery`）；
5. 打开设备后根目录依次显示「我的最爱 / 随机浏览 / 最近下载 / 收藏夹」。

保存配置后立即生效，无需重启应用：开关、端口、广播地址、设备名变化会重启 DLNA 服务，评级、媒体来源和单容器上限热更新；`favorites.*` 开关在每次 Browse 时实时读取。

---

## 配置样例

运行时配置位于 `config_file`（POSIX：`~/.config/yande-spider/config/config.yaml`；Windows：`%APPDATA%\yande-spider\config\config.yaml`；Docker：`YANDE_USER_CONFIG_DIR=/app` 时为 `/app/config/config.yaml`）。在 YAML 中增加 `dlna` 段（首次启动的 placeholder 不写该段，Pydantic 默认值会自动补齐）：

```yaml
dlna:
  enabled: false                  # 默认关闭；关闭时不监听端口、不发送 SSDP 广播
  device_name: Yande.re Gallery   # 客户端中显示的设备名
  port: 8200                      # DLNA HTTP/描述/控制端口（TCP），范围 1-65535
  advertise_ip: ""                # 空=自动探测；多网卡时手动指定本机 LAN IP
  rating_mode: [s]                # 允许的评级：s=Safe / q=Questionable / e=Explicit
  media_source: auto              # auto | preview | original
  max_items_per_container: 200    # 单次 Browse 返回上限，范围 1-1000
```

对应的收藏夹开关（DLNA 不新增独立容器开关，完全跟随现有开关）：

```yaml
favorites:
  enable_favorite_folder: true     # 控制所有 folder:<id> 收藏夹容器
  enable_my_favorites: false       # 控制「我的最爱」容器
  enable_random_browse: false      # 控制「随机浏览」容器
  enable_recent_downloads: false   # 控制「最近下载」容器（收藏夹关闭时强制兜底）
```

### 字段说明

| 字段 | 默认值 | 说明 |
|---|---|---|
| `dlna.enabled` | `false` | DLNA 服务总开关；关闭时不监听端口、不广播，应用其余功能不受影响 |
| `dlna.device_name` | `Yande.re Gallery` | 设备描述中的 `friendlyName`，也是根目录容器标题 |
| `dlna.port` | `8200` | HTTP 设备描述 / SOAP 控制 / 媒体与缩略图路由的 TCP 端口；SSDP 发现固定使用 UDP 1900 |
| `dlna.advertise_ip` | `""` | 空字符串自动探测；多网卡或探测失败时手动填本机可达 LAN IPv4 |
| `dlna.rating_mode` | `[s]` | 允许的评级列表；合法值 `s` / `q` / `e`；允许空列表，空列表等价仅 Safe |
| `dlna.media_source` | `auto` | 媒体输出策略，见 [媒体来源与预览生成](#媒体来源与预览生成) |
| `dlna.max_items_per_container` | `200` | 单次 Browse 响应最多返回的条目数（1-1000），不是容器总数上限 |

### `rating_mode`：空列表等价 Safe

- 三个选项独立勾选，允许全部取消；UI 全部取消时显示「未选择 = 仅 Safe」；
- 默认配置写 `[s]`；用户全部取消后保存为 `[]`，运行时有效集合为 `set(rating_mode) or {Safe}`，即只允许 Safe；
- 保存时自动去重，并按 `Safe → Questionable → Explicit` 固定顺序输出；
- 非法枚举值返回 422；不做 `min_length=1` 限制；
- 所有容器、收藏夹 tags 中的 `rating:*` 以及 `/media`、`/thumbnail` 路由都使用同一个有效集合；
- 评级是内容过滤，不是用户级访问控制：仅允许 Safe 时，评级为 q/e 的媒体与缩略图请求返回 404；若 `rating_mode` 允许 q/e，任何能访问端口的局域网客户端都可以获取这些媒体，详见 [安全边界](#无鉴权与局域网边界)。

### 配置 API

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/v1/config/dlna` | 返回当前 `DlnaConfig` |
| `PUT` | `/api/v1/config/dlna` | 保存完整配置并立即应用；启动/重启失败返回 `CONFIG_UPDATE_ERROR`，配置保留，用户修正后重试 |
| `POST` | `/api/v1/config/reset?section=dlna` | 将 DLNA 段重置为默认值并重新应用 |

### 生效方式

| 配置变化 | 处理 |
|---|---|
| `enabled` | 停止或启动 DLNA 服务 |
| `port`、`advertise_ip`、`device_name` | 重启 DLNA 服务；`device_name` 变化保留同一 UDN |
| `rating_mode`、`media_source`、`max_items_per_container` | 热更新，不重启服务 |
| `favorites.*` 开关 | 不触发 DLNA 重启，下一次 Browse 生效 |

启动失败（构建阶段如无可用非回环 IPv4，启动阶段如端口被占用等）只记录错误日志并返回失败信息，不会阻塞或拖垮主应用；服务端日志会显示 `DLNA server started on port <port>`，失败时显示 `Failed to build DLNA server`（构建阶段）或 `Failed to start DLNA server`（启动阶段）。

---

## 虚拟目录与开关联动

根容器 ObjectID 为 `0`，固定顺序为虚拟容器在前、收藏夹在后：

```text
0（根）
├── my-favorites        我的最爱（enable_my_favorites）
├── random              随机浏览（enable_random_browse）
├── recent-downloads    最近下载（enable_recent_downloads 或收藏夹关闭兜底）
├── folder:1            收藏夹 A（enable_favorite_folder）
├── folder:2            收藏夹 B
└── ...
```

### 四个容器

| 容器 | ObjectID | 标题 | 可见条件 | 数据来源与排序 |
|---|---|---|---|---|
| 我的最爱 | `my-favorites` | 我的最爱 | `favorites.enable_my_favorites=true` | `my_favorite` JOIN `yande_data`；`created_at DESC, image_id DESC` |
| 随机浏览 | `random` | 随机浏览 | `favorites.enable_random_browse=true` | 已下载图片；按 DLNA 服务启动时生成的稳定 seed 确定性随机 |
| 最近下载 | `recent-downloads` | 最近下载 | `enable_recent_downloads=true` **或** `enable_favorite_folder=false` | 下载完成记录 JOIN `yande_data`；按 `image_id` 去重取 `MAX(completed_at)`，`completed_at DESC, image_id DESC` |
| 收藏夹 | `folder:<folder_id>` | 收藏夹名称 | `favorites.enable_favorite_folder=true` | 按收藏夹 tags 查询 `yande_data`；固定 `id DESC`，按 `sort_order` 升序排列 |

### 收藏夹关闭时的最近下载兜底

```python
recent_visible = (
    config.favorites.enable_recent_downloads
    or not config.favorites.enable_favorite_folder
)
```

- 收藏夹总开关开启时，「最近下载」只跟随自己的 `enable_recent_downloads`；
- 收藏夹总开关关闭时，所有 `folder:<id>` 容器隐藏，「最近下载」**强制出现**，即使 `enable_recent_downloads=false`；
- 这样在关闭收藏夹后，DLNA 根目录仍有一个可用入口，不会变成空列表。

### 数据口径

- 所有容器只返回本地已下载图片（`down_flag=True`）；
- 所有容器统一应用有效评级过滤；收藏夹 tags 中自带的 `rating:*` 与有效评级集合取交集；
- 收藏夹标签查询复用收藏夹本地标签解析语义：默认精确匹配，`*` 通配，`-` 排除；
- 同一张图片可以出现在多个容器中，但只有 ObjectID 不同，媒体 URL 与预览缓存按 `image_id` 共享；
- 根目录不逐个收藏夹实时 COUNT；根目录列出的子容器省略 `childCount`，容器自身 `BrowseMetadata` 才给出过滤后的真实总数；
- 未知 ObjectID、已删除收藏夹、当前开关关闭的容器返回 SOAP `701 No such object`。

### 分页与上限

- `max_items_per_container`（默认 200）是单次 Browse 响应上限，不是容器总数上限；
- `TotalMatches` 为过滤后的实际总数，`NumberReturned` 最多返回上限值；
- 支持 `StartingIndex` / `RequestedCount`；`RequestedCount=0` 表示不限量，但单次仍最多返回上限值；`StartingIndex` 超出范围返回空列表和正确的 `TotalMatches`；
- `SortCriteria` 被忽略，容器顺序固定；
- 随机浏览与最近下载也返回真实总数并支持分页；翻页期间新增下载完成或收藏变化可能造成 offset 偏移，这是 MVP 接受的固有性质。

---

## 媒体来源与预览生成

### `media_source`

| 模式 | JPEG 原图 | PNG / WebP / GIF 原图 |
|---|---|---|
| `auto`（默认） | 原图 | 现有 600×600 JPEG 预览 |
| `preview` | 预览 | 预览 |
| `original` | 原图 | 原图 |

`auto` 优先兼容性：只有 JPEG 原图直接输出，非 JPEG 原图使用现有预览；如果电视端需要全尺寸 JPEG，后续再增加独立的 DLNA 全尺寸转换缓存，不在本 MVP 范围。

### 媒体与缩略图路由

| 路由 | 行为 |
|---|---|
| `GET/HEAD /media/<image_id>.<ext>` | 按 `media_source` 返回原图或预览；扩展名必须与所选变体一致，否则 404 |
| `GET/HEAD /thumbnail/<image_id>.jpg` | 始终返回共享 JPEG 预览，用于 `upnp:albumArtURI`；只接受 `.jpg` |

- 两条路由都会再次校验 `down_flag=True` 与有效评级；未知/未下载/评级不允许返回 404；
- 文件路径由数据库中的 `image_id` 与扩展名生成，不接收用户传入的任意路径；
- 支持 GET/HEAD、`Content-Length`、`Accept-Ranges: bytes` 与 Range 206；
- 响应头设置 `Content-Type`、`contentFeatures.dlna.org`（与 DIDL `protocolInfo` 的 `DLNA.ORG_OP` / `CI` / `FLAGS` 一致）和 `transferMode.dlna.org: Interactive`；
- 媒体路由只做下载状态与评级校验，不做“该图片是否属于某个当前可见容器”的成员校验。

### 缺失预览的按需生成

预览文件位于 `downloads/previews/<image_id>.jpg`，与现有收藏夹预览共享，不产生第二份缩略图缓存：

1. 预览已存在：直接返回缓存文件；
2. 预览不存在、原图存在：调用现有 `GalleryService.generate_preview` 在 `asyncio.to_thread` 中生成（600×600、RGBA→RGB、JPEG quality=85）；
3. 生成成功：写入同一预览路径并返回；
4. 原图不存在或生成失败：记录带 `image_id` 的 warning；缩略图路由在原图存在且为 JPEG 时回退返回原图 JPEG，否则返回 404；媒体路由返回 404，不会把 item 已声明的 JPEG 变体偷偷改成 PNG/WebP；
5. 不生成占位图、不预生成全部预览、不按容器复制预览。

并发生成控制：

- 按 `image_id` 使用轻量锁，拿到锁后再次检查预览文件是否已存在；
- 全局信号量限制同时生成数量（默认 2），避免多个客户端同时翻页占满 CPU；
- 缩略图和媒体路由共用同一把锁和同一个预览路径；
- 生成失败不抛到 Browse 流程，只影响对应媒体/缩略图请求。

因此已有预览的图片走缓存；没有预览的图片首次请求时补齐，之后所有容器共享缓存；原图损坏或格式不支持时按上述降级策略处理。

### DIDL 与兼容性要点

- 根容器 `upnp:class=object.container`，虚拟容器和收藏夹为 `object.container.storageFolder`，图片为 `object.item.imageItem.photo`；
- 每个图片 item 的 `upnp:albumArtURI` 指向 `/thumbnail/<image_id>.jpg`，避免电视为了缩略图下载大原图；
- `res` 的 `protocolInfo` 固定 `http-get:*:<mime>:DLNA.ORG_OP=01;DLNA.ORG_CI=<0|1>;DLNA.ORG_FLAGS=<image flags>`，不填 `DLNA.ORG_PN`；转换后的预览标 `CI=1`，原图标 `CI=0`；
- DIDL-Lite 根节点保留 `xmlns:dc`、`xmlns:upnp`、`xmlns:dlna`、`xmlns:sec`，且不带 XML 声明；
- 文本只转义 `&`、`<`、`>`；属性优先选用值中不存在的引号作定界符，两种引号同时存在时用十六进制字符引用 `&#x22;`，避免 Samsung 简化解析器敏感的 `&quot;` / `&#34;`；
- 同时声明 `ContentDirectory:1`、`ConnectionManager:1`、`X_MS_MediaReceiverRegistrar:1`，其中 X_MS 的 `IsAuthorized` / `IsValidated` / `RegisterDevice` 恒返回允许值，兼容 Xbox、Windows Media Player 与部分 Samsung 固件；
- 兼容性不能只靠单元测试判断，目标电视/VLC 的验证清单见 [人工验收清单](#人工验收清单poc)。

---

## 网络与部署

### 端口与发现协议

| 协议 | 端口 | 用途 |
|---|---|---|
| TCP | `dlna.port`（默认 8200） | 设备描述 `/device.xml`、SCPD、SOAP 控制、`/media` 与 `/thumbnail` 媒体下载 |
| UDP | 1900 | SSDP 发现：多播地址 `239.255.255.250:1900`，启动发 `ssdp:alive`，停止发 `ssdp:byebye` |

- 仅支持 IPv4 与单实例；
- 设备描述/控制/媒体 URL 使用实际可达的 LAN IP，不会对外宣告 `127.0.0.1`；
- 服务绑定 `advertise_ip` 或自动探测到的非回环 IPv4；
- 设备 UDN 持久化在 `user_config_dir/dlna/uuid`（POSIX：`~/.config/yande-spider/dlna/uuid`；Windows：`%APPDATA%\yande-spider\dlna\uuid`；Docker 且 `YANDE_USER_CONFIG_DIR=/app`：`/app/dlna/uuid`），重启应用不变；修改 `device_name` 也保留同一 UDN。

### Docker：使用 host 网络

Docker 默认 bridge 网络通常无法把 LAN 的 SSDP 组播送到容器，且容器内探测到的 IP 不是 LAN 可达地址，电视端会发现不了服务器或拿到不可达的 LOCATION。启用 DLNA 时请使用 host 网络：

```yaml
services:
  picture-manager:
    image: exa160/picture-manager:latest
    network_mode: host          # 与宿主机共享网络栈：SSDP 组播与 LAN IP 才可达
    # network_mode: host 下 ports 映射会被忽略，无需再写 ports
    volumes:
      - ./config:/app/config
      - ./data:/app/data
      - ./downloads:/app/downloads
      - ./logs:/app/logs
      - ./dlna:/app/dlna         # 可选：持久化 UDN，容器重建后设备身份不变
    environment:
      - YANDE_USER_CONFIG_DIR=/app
      - HTTP_PROXY=${HTTP_PROXY:-}
      - HTTPS_PROXY=${HTTPS_PROXY:-}
      - ALL_PROXY=${ALL_PROXY:-}
      - NO_PROXY=${NO_PROXY:-}
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"
    cpus: 2
    mem_limit: 1024m
    restart: unless-stopped
```

说明：

- host 网络下主应用仍监听 8000（`ports` 不再需要），DLNA 直接监听宿主机的 `dlna.port`（默认 8200 TCP）；
- 容器内的 `dlna.advertise_ip` 留空时探测到的是宿主机默认路由出口 IP；多网卡宿主机请显式填写 LAN IP；
- 不要把 `dlna.port` 设成与主应用端口（默认 8000）相同；
- Docker Desktop（Windows/macOS）的 host 网络与 Linux 行为不同，SSDP 组播可能仍不可达；建议在 Linux 宿主机运行，或自行配置等价的组播转发；
- 宿主机防火墙同样需要放行 UDP 1900 与 TCP `dlna.port`；
- 容器重建会重新生成 UDN，除非把 `/app/dlna` 挂载到持久目录（DLNA 客户端可能缓存设备身份，重建后需重新扫描）。

### Windows：放行 UDP 1900 与 TCP 端口

Windows 桌面客户端的主应用只绑定 `127.0.0.1`，不影响 DLNA 自己绑定 LAN 地址；但 Windows 防火墙默认可能拦截入站发现与媒体请求。首次启用时需要在「Windows Defender 防火墙」中允许：

- 入站 **UDP 1900**：SSDP 发现（多播 `239.255.255.250:1900`）；
- 入站 **TCP `dlna.port`**（默认 8200）：设备描述、控制与媒体下载。

以管理员 PowerShell 示例（仅对「专用」网络配置文件放行）：

```powershell
New-NetFirewallRule -DisplayName "Yande.re DLNA (SSDP UDP 1900)" `
  -Direction Inbound -Protocol UDP -LocalPort 1900 -Action Allow -Profile Private

New-NetFirewallRule -DisplayName "Yande.re DLNA (HTTP TCP 8200)" `
  -Direction Inbound -Protocol TCP -LocalPort 8200 -Action Allow -Profile Private
```

如果修改过 `dlna.port`，请把第二条规则的 `-LocalPort` 改为实际端口。也可在首次弹窗中选择「允许访问」并勾选「专用网络」。建议只在「专用网络」放行，不要把规则应用到公用网络。

注意：

- 电视与电脑必须在同一可达子网，且路由器/交换机未开启客户端隔离（AP isolation）；
- 不要把 `dlna.port` 设为与主应用端口（默认 8000）相同；
- 若使用第三方安全软件，还需在其防火墙中放行相同端口；
- Windows 安装器不会自动创建上述防火墙规则，需要手动放行（后续版本可考虑首次启用提示）。

### 多网卡：`advertise_ip`

`advertise_ip` 为空时按以下顺序自动探测：

1. 通过 UDP 路由探测（连接 `8.8.8.8:80`）获取默认出口 IPv4；
2. 失败则枚举主机名解析出的非回环 IPv4；
3. 仍无可用地址时抛出错误，DLNA 启动失败并记录日志，主应用继续运行。

多网卡、VPN、虚拟网桥或容器环境中，自动探测可能选中电视不可达的网卡，表现为“能发现但打不开”或“完全发现不了”。此时在配置中显式填写电视所在网段的宿主机 LAN IP，例如：

```yaml
dlna:
  enabled: true
  advertise_ip: 192.168.1.20
```

设备描述、控制 URL、媒体 URL 与 SSDP 宣告的 LOCATION 都会使用该地址。修改 `advertise_ip` 会重启 DLNA 服务；保存后让电视重新扫描即可。

---

## 无鉴权与局域网边界

- DLNA/UPnP 协议本身没有账号、密码或访问令牌；本实现不提供用户鉴权、访问令牌、容器级访问控制或用户隔离；
- 任何能访问 `dlna.port` 的局域网客户端都可以列出容器，并获取所有满足 `down_flag=True` 且评级在有效集合内的图片；媒体路由只做下载状态与评级校验，不校验图片是否属于当前可见容器；
- `rating_mode` 只是内容过滤，不是用户级访问控制；仅允许 Safe 时，评级为 q/e 的媒体与缩略图请求返回 404；若 `rating_mode` 允许 q/e，任何能访问 `dlna.port` 的局域网客户端都可以获取这些媒体；
- 因此：`dlna.enabled` 默认关闭，默认只允许 Safe，且**只建议在可信局域网内使用**；
- 不要将 `dlna.port` 直接映射/端口转发到公网；如确需跨网访问，请在前面加带鉴权的反向代理或 VPN，并在防火墙层限制来源网段；
- 关闭 DLNA 后服务停止监听并发送 `ssdp:byebye`；但已下载到客户端本地缓存的图片不受影响。

---

## 故障排查

| 现象 | 可能原因与排查 |
|---|---|
| 电视/客户端找不到服务器 | `dlna.enabled` 未开启或保存失败；Docker 未使用 `network_mode: host`；Windows 未放行 UDP 1900；设备不在同一子网或开启了 AP 隔离；`advertise_ip` 选错网卡；端口被占用（看日志 `Failed to build DLNA server` / `Failed to start DLNA server`） |
| 能发现但打开失败 / 超时 | TCP `dlna.port` 被防火墙拦截；`advertise_ip` 指向电视不可达的网卡；客户端拿到的是旧 LOCATION（重新扫描） |
| 根目录为空或缺少某个容器 | 对应 `favorites.*` 开关关闭；收藏夹关闭时「最近下载」会强制出现；确认保存后重新 Browse（开关实时读取） |
| 容器为空 | 只返回已下载图片（`down_flag=True`）；评级不在 `rating_mode` 有效集合；收藏夹标签未命中本地已下载图片 |
| 图片返回 404 | 图片未下载、评级不允许、原图文件缺失；预览生成失败（日志有 `DLNA preview generation failed for image <id>`）；请求的扩展名与 `media_source` 选择的变体不一致 |
| 缩略图缺失但能看大图 | 预览生成失败且原图不是 JPEG，缩略图路由返回 404；检查磁盘权限、Pillow 与 `downloads/previews` |
| 首次浏览/翻页较慢 | 非 JPEG 原图或 `preview` 模式首次访问时按需生成预览，并发生成上限为 2；生成后共享缓存 |
| 保存配置报错 `CONFIG_UPDATE_ERROR` | DLNA 启动失败（端口占用、无可用非回环 IPv4、`advertise_ip` 非法）；配置已保留，修正端口/填写 `advertise_ip` 后重试；主应用不受影响 |
| 改了设备名但电视仍显示旧名 | `device_name` 变化会重启服务但保留 UDN，客户端可能缓存名称；在电视上重新扫描/刷新设备 |
| 列表不刷新 | `SystemUpdateID` 是基于可见容器、收藏夹更新时间、收藏/下载最大时间、有效评级与随机 seed 的轻量指纹；客户端可轮询或重新进入目录；翻页期间数据变化可能造成 offset 偏移 |
| Samsung/Xbox 兼容问题 | 服务已声明 X_MS 与 `albumArtURI`，DIDL 转义避免 `&quot;`/`&#34;`；若仍异常，记录客户端型号与现象作为后续修复输入（见人工验收清单） |

---

## 限制说明（MVP 范围外）

- 仅 IPv4、单实例；不支持 IPv6 SSDP、多用户、多个 DLNA 实例；
- 无鉴权、无访问令牌、无容器级访问控制；默认关闭且默认 Safe，仅建议局域网使用；
- 只提供图片，不支持视频/音频、转码、字幕或投屏渲染器（MediaRenderer）；
- 不实现 GENA 事件订阅（仅 `SystemUpdateID` 轮询）；不实现 `ContainerUpdateIDs`；
- 不实现真正的 DLNA `Search` 表达式解析，`Search` 映射到 `BrowseDirectChildren`；忽略 `SortCriteria`，容器顺序固定；
- `max_items_per_container` 是单次响应上限（默认 200，可调 1-1000），不是容器总数上限；所有容器返回真实 `TotalMatches` 并支持分页；
- `auto` 模式下非 JPEG 原图只输出 600×600 预览，不提供全尺寸 PNG/WebP 转换缓存；
- 不预生成全部预览，只在媒体/缩略图请求时按需补齐；不按容器复制媒体或预览；
- 随机浏览 seed 在 DLNA 服务启动（catalog 构建）时生成并保持到该次服务停止；DLNA 服务重启（包括开关/端口/广播地址/设备名变更或应用重启）后随机顺序会变化；
- 随机/最近下载基于 offset 分页，翻页期间数据变化可能造成偏移；
- Docker 默认未持久化 `/app/dlna`，容器重建会生成新 UDN；
- Windows 安装器不会自动创建防火墙规则，需要手动放行 UDP 1900 与 TCP `dlna.port`；
- 桌面端主应用与 DLNA 端口不能冲突；修改 `port` / `advertise_ip` / `device_name` / `enabled` 需要重启 DLNA 服务（由配置保存自动完成）。

---

## 人工验收清单（PoC）

以下项目不能只靠单元测试判断，需在目标客户端与真实网络环境人工验证：

- [ ] 开启 DLNA 后端口可达：TCP `dlna.port` 能访问 `/device.xml`，SSDP UDP 1900 能收到 `ssdp:alive`；
- [ ] 目标电视/VLC 能发现设备；
- [ ] 根目录显示四个容器（我的最爱 / 随机浏览 / 最近下载 / 收藏夹），顺序正确；
- [ ] 每个容器 Browse 正常，图片加载正常，分页（`StartingIndex` / `RequestedCount`）与 200 上限行为正确；
- [ ] 收藏夹关闭时「最近下载」兜底出现（即使 `enable_recent_downloads=false`）；
- [ ] `rating_mode=[]` 时只展示 Safe；
- [ ] 无预览图片首次请求时按需生成预览，并发生成不重复、失败时降级符合预期；
- [ ] Samsung / Xbox / Windows Media Player 类客户端对 DIDL 转义、`albumArtURI`、`X_MS_MediaReceiverRegistrar` 兼容；
- [ ] Docker `network_mode: host` 下发现与媒体加载正常；
- [ ] Windows 放行 UDP 1900 / TCP `dlna.port` 后可发现；
- [ ] 多网卡场景设置 `advertise_ip` 后可发现并可加载媒体；
- [ ] 停止服务发送 `ssdp:byebye`，重启后 UDN 不变；
- [ ] 记录未通过的客户端型号与现象，作为后续修复输入。

---

## 相关源码

| 模块 | 路径 |
|---|---|
| 配置模型 | `backend/src/common/settings.py`（`DlnaConfig`、`Config.dlna`） |
| 配置 API | `backend/src/api/v1/config.py`（`/config/dlna`、reset `section=dlna`） |
| 配置服务 | `backend/src/services/config.py` |
| 生命周期 | `backend/src/lifecycle/dlna.py`（`DlnaLifecycle`） |
| 目录业务 | `backend/src/services/dlna.py`（`DlnaCatalogService`） |
| 协议层 | `backend/src/infrastructure/dlna/`（`server.py`、`device.py`、`didl.py`、`media.py`） |
| 前端配置分区 | `frontend/src/views/config/DlnaConfigSection.vue`、`frontend/src/views/Config.vue` |
| 设计文档 | `docs/superpowers/specs/2027-01-02-dlna-favorites-mvp-design.md` |
| 实施计划 | `docs/superpowers/plans/2027-01-02-dlna-favorites-mvp.md` |

## 相关文档

- [代理配置说明](proxy-config.md)
- [项目结构](structure.md)
- [版本与发布流程](release.md)
