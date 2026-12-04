# 收藏夹配置「脏标记 + 延迟提交」设计

> 日期：2026-11-26
> 范围：`frontend/src/views/Config.vue`、`frontend/src/composables/useFavoritesConfig.js`
> 相关：后端 `PUT /config/favorites`（`backend/src/api/v1/config.py`、`backend/src/services/config.py`）

## 1. 背景与问题

收藏夹配置页（Config.vue「收藏夹配置」分页）原先只有「保存收藏夹配置」按钮，用户改完必须点按钮才落盘。
中途有一版改成「选择即保存」（每个 radio `@change` 立刻 PUT），带来三个问题：

1. **连点即连写**：每次拨动开关都触发一次全量 `PUT /config/favorites`，后端每次都会整对象重写
   `config.yaml`（`Config.update_config` → `save_config`）。
2. **并发倒灌**：多个 PUT 并发时，后到的旧快照会覆盖新值。
3. **回灌与回滚失真**：
   - 服务端 GET 迟到时，反向同步会把用户刚拨动的开关改回去；
   - 失败回滚的基准是「setup 期的 localStorage 兜底值」而非服务端真实值，回滚后下一次保存会把
     服务端的真实配置悄悄改回去。

## 2. 交互契约（本次确定）

| 动作 | 行为 |
|------|------|
| radio 切换 | 只标 dirty（记录改动字段），**不发请求** |
| 点「保存收藏夹配置」 | 立即提交一份全量快照 |
| 切走收藏夹分页 | 兜底提交一次（仅当有改动） |
| 关闭配置弹窗（组件卸载） | 兜底提交一次（仅当有改动）；请求在组件销毁后仍会发出并落盘 |

「保存收藏夹配置」按钮**保留**：它是显式入口，与延迟提交并存不冲突（两者走同一条串行队列）。

## 3. 并发模型

串行队列放在 **composable 模块级**（`useFavoritesConfig.submitFavoritesConfig`），不在组件实例里：

- 配置页既可能是路由页，也可能是 Gallery 的 `el-dialog`（`destroy-on-close`，关闭即销毁 → 重开是**新实例**）。
  若队列挂在实例上，「旧实例卸载时的兜底提交」与「新实例的提交」会各走各的队列并发 PUT，
  后到的旧快照会把新实例保存的新值盖回去。
- 模块级单链 → 跨实例严格串行。

队列语义（`submitFavoritesConfig`）：

- **合并**：payload 是全量快照，后到的 payload 天然包含前一次的所有改动 → 只保留最后一份；
  真正发请求时读的就是最新快照，不会「先旧后新」倒灌。
- **串行**：同一时刻最多一个 PUT 在飞。
- **失败不卡死**：链本身吞掉错误（`chain = run.catch(() => {})`），但本次调用的 `run` 仍会把错误抛给
  调用方（用于回滚 + 提示）；失败时不清空 pending，期间排队的新意图交给下一个链节处理。

## 4. 三个关键点

### 4.1 脏字段保护（防服务端 GET 回灌）

反向同步（composable → 表单）**不得覆盖用户动过的字段**：

- `favoritesDirtyFields`：本次会话改动过的字段集合；
- `syncFavoriteField(field, value)`：脏字段直接跳过；
- 保存成功后清除「落盘时没有再被改动」的字段。

否则「GET 迟到」会把用户刚做的改动悄悄改回去，且下一次保存会把这个改动撤销。

### 4.2 回滚基准 = 服务端已确认值

`favoritesSynced` 是「服务端已确认的那份状态」，保存失败时回滚到这里。

- 初值只是 localStorage 兜底，**必须**在服务端配置到达后刷新（`syncFavoritesBaseline()`，
  于 `onMounted` 里 `await whenFavoritesConfigReady()` + `nextTick` 之后调用）。
- 失败回滚只回滚「本次请求发出后没有再被改动」的字段：用户的新操作不能被冲掉。

### 4.3 后端是整对象替换 → payload 必须字段齐全

`PUT /config/favorites` 的后端实现是 `config.update_config(FavoritesConfig.model_validate(...))`
—— **整体替换**，Pydantic 对缺失字段取默认值。

因此 payload 必须包含 `FavoritesConfig` 的全部字段，包括 UI 上没有开关的
`enable_favorite_folder`：不带它 → 每次保存都把它重置为默认 `True`（旧实现确实漏了）。

## 5. 测试

`frontend/src/views/Config.spec.js`：

- radio 切换不发请求；
- 点保存 → 一次全量提交（断言 9 个 snake_case 字段齐全）；
- 切走分页 → 兜底提交；关闭弹窗（卸载）→ 兜底提交仍然落盘；
- 无改动时不发请求；
- 连拨多个开关 → 只提交一次且 payload 含全部改动；
- PUT 失败 → 回滚到**服务端已确认值**（不是 localStorage 陈旧值）；
- 服务端 GET 迟到 → 不回灌用户刚拨动的字段。

`frontend/src/composables/useFavoritesConfig.spec.js`：

- 并发提交 → 串行执行，同时最多一个 PUT 在飞；
- 同批多次提交 → 合并成最后一次（不发中间态）；
- 提交失败 → reject 给调用方，且不卡死后续提交。

> 测试隔离注意：`useFavoritesConfig` 是模块级 singleton，`vi.resetModules()` 之后**静态 import** 的
> `Config.vue` 仍持有第一次的实例（`state.loaded=true` → 不再发 GET，且用例间互相污染）。
> 需要干净状态的用例用 `await import('./Config.vue')` 动态导入（api mock 仍是同一对象）。

## 6. 后续可做

- 「随机浏览 / 最近下载」等虚拟磁贴的角标在开关打开后需要拉取计数，已由
  `saveFavoritesConfig` 内部处理；后续可观察是否需要显式刷新 UI。
- 若以后要加「撤销」，需记录提交前的快照，当前未实现。
