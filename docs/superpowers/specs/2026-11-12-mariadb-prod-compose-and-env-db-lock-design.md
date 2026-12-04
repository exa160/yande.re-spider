# 生产编排（MariaDB）+ 环境变量托管数据库配置 设计文档

- 日期：2026-11-12
- 分支基线：`next` (v1.3.1)
- 状态：**设计已确认，待实现**（本轮不动代码）

## 1. 目标

1. 新增 `docker-compose.prod.yml`：应用 + MariaDB 一键起生产环境（密码走 `.env`）。
2. 数据库配置支持**环境变量托管**：设置 `YANDE_DB_*` 后，数据库配置由环境变量决定，
   config.yaml 中的 `database` 段被忽略且**不会被写回**（防止 env 密码落盘违反密钥红线）。
3. 被 env 托管时，前端数据库配置区块**整体置灰**，后端**强制拒绝**修改请求（不能只做前端置灰）。

## 2. 已确认的决策

| 决策点 | 结论 |
|---|---|
| 锁定粒度 | **全量接管**：任一 `YANDE_DB_*` 存在 → 整段 database 由 env 决定并锁定 |
| 锁定状态传递 | `GET /config` 响应**顶层**加 `database_locked` / `database_lock_reason` |
| 密码传递 | `.env` 文件 + compose 变量引用（`.env` 已在 `.gitignore`） |
| 本轮范围 | 先出实现计划，确认后开工 |

## 3. 现状调研结论

| 位置 | 现状 | 是否需改 |
|---|---|---|
| `docker-compose.yml` | 仅 `picture-manager`，用 `exa160/picture-manager:latest` | 不改 |
| `docker-compose.override.yml` | dev 自动加载（本地 build） | 不改（prod 用 `-f` 显式指定时不合并 override） |
| `Dockerfile` | 已装 `libmariadb3` / `libmariadb-dev`；依赖含 `mariadb` | **不改** |
| `backend/src/common/settings.py` | `DatabaseConfig(enable/host/port/user/password/schema_name)`；`config` 为模块级单例；**无 env 入口** | 改 |
| `backend/src/dao/database.py:51` | `config.database.enable and config.database.host` → `mariadb+mariadbconnector`，否则 SQLite | 不改（env 覆盖后自然生效） |
| `backend/src/services/config.py:103` | `update_database_config` 直接写 yaml + `engine_change_handler()` | 改（加锁定拦截） |
| `backend/src/api/v1/config.py` | PUT `/database`、POST `/reset`、POST `/test-connection` | 改 |
| `frontend/src/views/Config.vue:117-157` | 数据库区块表单 + 保存/测试连接/重置 | 改（置灰） |

补充确认：
- `BaseResponse` 是 pydantic 泛型模型，子类可加字段 → `ConfigResponse` 扩字段无副作用。
- `services/` 层已有直接 `raise APIException(...)` 的先例（`services/gallery.py`、`services/favorites.py`）→ service 层可直接抛。
- 前端 axios 拦截器返回 `response.data`（整个 JSON），因此顶层新字段读作 `response.database_locked`，
  而 `response.data` 仍是 `Config` 本体，现有 `loadConfig` 读法不变。
- 模型列类型（Integer/Boolean/Text/DateTime/String/JSON/Enum-as-str）对 MariaDB 均可移植；
  `String(512)` utf8mb4 索引长度 2048B < InnoDB 3072B 上限，无风险。

## 4. 环境变量契约

```
YANDE_DB_ENABLE=true        # 显式可选；被托管时缺省视为 true
YANDE_DB_HOST=mariadb
YANDE_DB_PORT=3306
YANDE_DB_USER=yande
YANDE_DB_PASSWORD=********
YANDE_DB_SCHEMA=Pictures
```

规则：
- **只要存在任意一个 `YANDE_DB_*`，database 段即被 env 全量接管并锁定**。
- 未设置 `YANDE_DB_ENABLE` 时接管态默认 `enable=true`。
- `YANDE_DB_PORT` 非法（非整数）→ 忽略该变量并 warning，不崩溃。
- 不提供 "env 只作默认值" 的模式：env 存在即托管，避免"UI 改了却不生效"的迷惑。
- 逃生方式：删除 compose 中的 `YANDE_DB_*` 即回到 UI 可改（不做运行时解锁开关）。

## 5. 后端实现

### 5.1 新增 `backend/src/common/db_env.py`

```python
DB_ENV_KEYS = {
    "enable": "YANDE_DB_ENABLE",
    "host": "YANDE_DB_HOST",
    "port": "YANDE_DB_PORT",
    "user": "YANDE_DB_USER",
    "password": "YANDE_DB_PASSWORD",
    "schema_name": "YANDE_DB_SCHEMA",
}

@dataclass(frozen=True)
class DbEnvState:
    managed: bool             # 是否被 env 接管
    source_keys: tuple[str]   # 实际生效的 env 变量名（用于前端提示/日志）
    values: dict              # 覆盖值

def read_db_env() -> DbEnvState: ...
def apply_db_env(cfg: Config) -> DbEnvState: ...   # 就地覆盖 cfg.database 并返回 state
def is_managed() -> bool: ...
def lock_reason() -> str: ...                        # 人类可读原因，喂给前端
```

### 5.2 `backend/src/common/settings.py`

- 模块级 `_file_database_section: dict`：load 时记录 yaml 中的原始 `database` 段。
- `load_config()`：yaml → `Config.model_validate` → 记录 `_file_database_section` → `apply_db_env(cfg)`。
- `save_config()`：`model_dump` 后，若被托管 → `dump["database"] = _file_database_section`
  （**保留文件原值，env 密码绝不写入 yaml**）。
- `Config.update_config()`：若传入 `DatabaseConfig` 且被托管 → 拒绝写盘并 logger.warning（兜底防护）。

### 5.3 `backend/src/common/constant.py`

```python
DATABASE_CONFIG_LOCKED = (
    "1003",
    "Database configuration is managed by environment variables (YANDE_DB_*) and cannot be modified.",
    HTTPStatus.CONFLICT,
)
```

### 5.4 `backend/src/services/config.py`

- 新增 `ConfigService.is_database_locked() -> bool`。
- `update_database_config()`：被托管 → `raise APIException(ErrMsg.DATABASE_CONFIG_LOCKED)`。
- `reset_config("database")`：被托管 → 同样拒绝。
- `test_database_connection()`：被托管 → **忽略请求体**，用生效配置（env 优先）测试。

### 5.5 `backend/src/models/response/config.py`

```python
class ConfigResponse(BaseResponse[Config]):
    database_locked: bool = False
    database_lock_reason: str = ""
```

### 5.6 `backend/src/api/v1/config.py`

- `GET ""` → 填充 `database_locked` / `database_lock_reason`。
- `PUT /database`、`POST /reset?section=database` → 托管态返回 409 + `code=1003`。
- `POST /test-connection` → 托管态走生效配置。

### 5.7 后端单测 `backend/unit_test/common/test_db_env_override.py`

1. 设置 `YANDE_DB_*` → `config.database` 取 env 值，`is_managed()` 为 True。
2. 托管态 `update_database_config()` → 抛 `APIException`，且 yaml 未被改写。
3. 托管态 `save_config()` → yaml 中 `database` 段仍是文件原值（**不含 env 密码**）。
4. 未设 env → 行为与现在完全一致（不锁定、可写）。

## 6. 前端实现（`frontend/src/views/Config.vue`）

- 新增 `databaseLocked` / `databaseLockReason` 两个 ref。
- `loadConfig()`：`databaseLocked.value = !!response.database_locked`；
  `databaseLockReason.value = response.database_lock_reason || ''`。
- 数据库区块：
  - `el-switch`（启用数据库）、`el-input`（主机/用户名/密码/库名）、`el-input-number`（端口）
    统一加 `:disabled="databaseLocked"`；
  - 「保存」「重置」按钮 `:disabled="databaseLocked"`；
  - 「测试连接」**保持可用**（用生效配置）；
  - 顶部新增 `el-alert type="info"`：`数据库配置由环境变量（YANDE_DB_*）托管，已锁定。如需修改请调整 compose 环境变量后重启容器。`
- `saveDatabaseConfig()` 开头加 `if (databaseLocked.value) return`（双保险）。
- `frontend/src/views/Config.spec.js` 新增用例：mock `/config` 返回 `database_locked: true` →
  断言保存按钮 `disabled`、输入框 `disabled`。

## 7. 生产编排 `docker-compose.prod.yml`

```yaml
services:
  picture-manager:
    image: exa160/picture-manager:${IMAGE_TAG:-latest}   # 生产用预构建镜像，不本地 build
    container_name: picture-manager
    restart: unless-stopped
    depends_on:
      mariadb:
        condition: service_healthy
    ports:
      - "${APP_PORT:-8000}:8000"
    volumes:
      - ./config:/app/config
      - ./data:/app/data
      - ./downloads:/app/downloads
      - ./logs:/app/logs
      - /etc/localtime:/etc/localtime:ro
    environment:
      - YANDE_USER_CONFIG_DIR=/app
      - YANDE_DB_ENABLE=true
      - YANDE_DB_HOST=mariadb
      - YANDE_DB_PORT=3306
      - YANDE_DB_USER=${DB_USER:-yande}
      - YANDE_DB_PASSWORD=${DB_PASSWORD:?请在 .env 中设置 DB_PASSWORD}
      - YANDE_DB_SCHEMA=${DB_SCHEMA:-Pictures}
    logging:
      driver: "json-file"
      options: { max-size: "10m", max-file: "3" }
    cpus: 2
    mem_limit: 1024m

  mariadb:
    image: mariadb:11.4
    container_name: picture-manager-mariadb
    restart: unless-stopped
    command:
      - --character-set-server=utf8mb4
      - --collation-server=utf8mb4_unicode_ci
    environment:
      - MARIADB_ROOT_PASSWORD=${DB_ROOT_PASSWORD:?请在 .env 中设置 DB_ROOT_PASSWORD}
      - MARIADB_DATABASE=${DB_SCHEMA:-Pictures}
      - MARIADB_USER=${DB_USER:-yande}
      - MARIADB_PASSWORD=${DB_PASSWORD:?请在 .env 中设置 DB_PASSWORD}
    volumes:
      - mariadb_data:/var/lib/mysql
    healthcheck:
      test: ["CMD", "healthcheck.sh", "--connect", "--innodb_initialized"]
      interval: 10s
      timeout: 5s
      retries: 12
      start_period: 30s
    # 如需宿主机直连排查问题，可开：
    # ports: ["127.0.0.1:3307:3306"]

volumes:
  mariadb_data:
```

配套：
- `.env.example`（入库，仅占位符）：`DB_USER` / `DB_PASSWORD` / `DB_ROOT_PASSWORD` / `DB_SCHEMA` / `APP_PORT` / `IMAGE_TAG`
- `.env` 已被 `.gitignore` 覆盖（第 126/171 行），无需改动。
- 启动：`docker compose -f docker-compose.prod.yml up -d`
  （显式 `-f` 时 compose **不会**自动合并 `docker-compose.override.yml`，符合"生产用预构建镜像"的预期）
- 数据持久化：`mariadb_data` 命名卷；备份用 `docker exec ... mariadb-dump`。

## 8. 文档改动

| 文件 | 内容 |
|---|---|
| `docs/deploy-mariadb.md`（新增） | 生产部署全流程：`.env` 准备、启动、验证、备份恢复、常见问题 |
| `README.md` | 「生产部署（MariaDB）」小节 + 环境变量表 |
| `AGENTS.md` | 「部署模式与配置路径」增「环境变量托管数据库配置」小节；密钥红线补充「env 密码不得写入 config.yaml」 |

## 9. 风险与边界

| 风险 | 处理 |
|---|---|
| 现有用户（config.yaml 已配库、未设 env） | 完全不受影响，不锁定、可写 |
| env 密码被写进 yaml | save_config 覆盖为文件原值；单测断言 |
| MariaDB 首次启动慢 → 应用早于库启动 | `depends_on: condition: service_healthy` |
| schema 未创建 | `MARIADB_DATABASE` 首启自动建库；表由 `Base.metadata.create_all` 自动建 |
| 字符集问题 | compose 指定 utf8mb4 / utf8mb4_unicode_ci |
| 旧版 `docker-compose.yml` 用户想升级 | 保留原文件不动，新文件独立，README 说明差异 |

## 10. 工作量预估

| 部分 | 预估 |
|---|---|
| 后端（db_env + settings + service + api + response + ErrMsg） | ~1.5h |
| 后端单测 | ~0.5h |
| 前端（Config.vue + spec） | ~1h |
| `docker-compose.prod.yml` + `.env.example` + 真机验证 | ~0.5h |
| 文档（deploy-mariadb.md / README / AGENTS.md） | ~0.5h |
| **合计** | **~4h** |

## 11. 待确认

1. MariaDB 版本：草案用 `mariadb:11.4`，是否固定小版本（建议固定，避免自动升级破坏兼容性）。
2. 是否需要暴露 mariadb 端口到宿主机（草案默认只开 `127.0.0.1:3307`，注释掉）。
3. `mariadb_data` 卷是否需要纳入备份脚本（当前项目无备份脚本，草案只在文档中说明命令）。
