# 会员空间平台 · 渠道方登记、资质审核与合作协议管理（S6-REF-002）

FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL 16 实现的渠道方全生命周期接口，覆盖自助申请、
资质审核、状态机（暂停 / 恢复 / 终止）、合作协议有效期、协议到期提醒与到期自动暂停，
以及供报备接口调用的 `can_submit_report`。所有测试数据均为虚构。

## 1. 能力范围

| 能力 | 位置 |
| --- | --- |
| 渠道方自助申请（USCC 18 位与校验位） | `POST /api/ref/channels/apply` 与 `app/api/ref_channels.py` |
| 管理端筛选列表 | `GET /api/admin/ref/channels` |
| 资质审核（approve / reject） | `POST /api/admin/ref/channels/{id}/review` |
| 暂停 / 恢复 / 终止 | `POST .../suspend`、`/resume`、`/terminate` |
| 合作协议上传与有效期 | `PUT /api/admin/ref/channels/{id}/agreement` |
| USCC 校验（GB 32100-2016） | `app/uscc.py` |
| 签名鉴权与服务端角色查表 | `app/security.py` 与 `ref_actor` 表 |
| 状态机与审计日志 | `app/services/channels.py`、`app/services/audit.py` |
| 到期提醒 + 到期当天自动暂停 | `app/services/expiry.py`、`app/tasks/expiry_worker.py` |
| 报备准入判断 | `app/services/reports.py` 的 `can_submit_report` |

## 2. 目录结构

```
app/api/ref_channels.py     自助申请、报备准入查询
app/api/admin_channels.py   管理端列表、审核、状态变更、协议
app/services/channels.py    状态机、申请、审核、协议
app/services/expiry.py      协议到期扫描（提醒 + 条件更新暂停）
app/services/reports.py     can_submit_report
app/services/audit.py       审计日志写入
app/models.py               6 张表（含 ref_actor）
app/schemas.py              Pydantic 入参/出参（USCC 校验失败返回 422）
app/security.py             HMAC 签名校验、服务端角色查表
app/tasks/expiry_worker.py  可调度任务入口
migrations/versions/0001_channel_registry.py
migrations/versions/0002_actor_account.py
tests/                      61 条用例（含 3 正例 / 3 反例 USCC）
scripts/gen_uscc_cases.py   固定种子随机生成并复核 6 个编码与 200 样本分布
scripts/ac1_http_cases.py   把 6 个编码逐个 POST，落 HTTP 状态码证据
scripts/http_smoke.py       运行中实例的冒烟校验（带签名头）
evidence/                   实测日志与机器可读 AC 结果
```
## 3. 依赖与环境

Python 3.11+、PostgreSQL 16（本模块不写向量列，pgvector 可留空）。依赖见 `requirements.txt`。
配置与密钥只从环境变量读取：

| 变量 | 说明 |
| --- | --- |
| `DATABASE_URL` | 服务连接串；缺省为本地 SQLite 文件，仅便于离线开发 |
| `TEST_DATABASE_URL` | 测试用连接串；设置后要求该 schema 已由迁移建表 |
| `REF_ORG_ID` / `REF_SITE_ID` | 缺省组织与站点 UUID |
| `REMINDER_WINDOW_DAYS` | 到期提醒窗口，缺省 30 |
| `APP_BASE`、`SMOKE_ACTOR_ID`、`SMOKE_ACTOR_SECRET` | 冒烟脚本使用的服务根地址与签名主体 |

安装与启动：

```
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt
set DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:PORT/DBNAME
python -m alembic upgrade head
python -m uvicorn app.main:app --host BIND --port PORT
```

预期输出：uvicorn 打印 Application startup complete.；健康检查返回 status 为 ok 的 JSON。

## 4. 测试

SQLite 内存库（默认，无需外部服务，61 条）：

```
python -m pytest tests -q
```

PostgreSQL 16（迁移建表后跑同一套用例）：

```
set DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:PORT/DBNAME
python -m alembic upgrade head
set TEST_DATABASE_URL=%DATABASE_URL%
python -m pytest tests -q
```

`pytest.ini` 已关闭缓存目录，仓库不留 `__pycache__` 与 `.pytest_cache`。
## 5. 接口与状态机

| 方法 | 路径 | 角色 | 说明 |
| --- | --- | --- | --- |
| POST | `/api/ref/channels/apply` | 任意已签名主体 | 申请；USCC 校验位错误返回 422 |
| GET | `/api/admin/ref/channels` | 任意已签名主体 | 按 status / partner_type / owner_staff_id / 协议到期区间筛选 |
| POST | `/api/admin/ref/channels/{id}/review` | channel_manager | approve 转 active，reject 转 rejected，写资质审核记录 |
| POST | `/api/admin/ref/channels/{id}/suspend` | channel_manager | active 转 suspended，必填原因 |
| POST | `/api/admin/ref/channels/{id}/resume` | channel_manager | suspended 转 active，必填原因 |
| POST | `/api/admin/ref/channels/{id}/terminate` | channel_manager | active 或 suspended 转 terminated，含 `settle_after_termination` |
| PUT | `/api/admin/ref/channels/{id}/agreement` | channel_manager | 上传协议文件 key 与有效期，单渠道单条 |
| GET | `/api/ref/channels/{id}/report-eligibility` | 任意已签名主体 | 返回 `can_submit_report` 结果 |

状态迁移（其余组合一律 409，code 为 invalid_transition）：

```
pending_review --approve--> active        pending_review --reject--> rejected
active --suspend--> suspended             suspended --resume--> active
active 或 suspended --terminate--> terminated（终态）
```

## 6. USCC 校验

`app/uscc.py` 按 GB 32100-2016：字符集 `0123456789ABCDEFGHJKLMNPQRTUWXY`（不含 I、O、S、V、Z），
17 位加权表 `1,3,9,27,19,26,16,17,20,29,25,13,8,24,10,30,28`，校验码为 31 减去加权和模 31 的余数再对 31 取模。
校验失败在 Pydantic 层抛 ValueError，FastAPI 返回 422，定位到 body.uscc。

固定种子随机生成 3 个正例与 3 个反例（种子 20260909，可复跑得到同一组码）：

```
python -m scripts.gen_uscc_cases --count 200
python scripts/ac1_http_cases.py
```

生成器先随机 18 位，再用真实校验函数判定，取前 3 个校验位正确与 3 个错误；
`--count` 另跑 200 个随机码统计分布，证明不是写死的常量。

## 7. 到期提醒与自动暂停

`app/services/expiry.py` 的 `scan_agreement_expiry(session, today=None, window_days=None)`：

- 协议到期前 30 天内，为 owner_staff_id 生成一条提醒记录（渠道、类型、到期日三者唯一，同日重跑不重复）；
- 协议到期当天（valid_to 等于 today）且渠道方为 active 时置为 suspended，并写审计日志；
- 状态写为条件更新：`WHERE id=? AND status='active' AND deleted_at IS NULL`，rowcount 必须为 1；
  并发下第二个写入者得到 rowcount 0，记 skipped 并继续，不会重复迁移或重复审计。

调度入口（每日一次即可，cron 示例）：

```
python -m app.tasks.expiry_worker --once
0 1 * * *  cd PROJECT_DIR && python -m app.tasks.expiry_worker --once
```

常驻模式不带 --once 时按 --interval（秒）轮询。测试直接调用扫描函数并断言状态迁移，不依赖真实时钟。
## 8. 鉴权与外部依赖

- 请求必须带 `X-Actor-Id`、`X-Actor-Timestamp`、`X-Actor-Signature` 三个头；签名覆盖
  `METHOD\nPATH\nSHA256(body)\nTIMESTAMP`，密钥按 actor_id 从 `ref_actor` 表查，时间戳允许 ±300 秒。
  缺头、未知 actor、签名不符、时间戳超窗返回 401。
- 角色只从 `ref_actor.role` 读取；若请求另带 `X-Actor-Role` 且与服务端记录不一致，返回 403。
  非 channel_manager 调用审核与状态变更接口返回 403。
- 测试夹具在 `ref_actor` 中造 channel_manager / staff / org_admin 三种角色与各自密钥；
  真实部署由 S2-IAM 发放密钥并写入该表，接口层的 current_actor 返回结构不变。
- 报备模块调用 `can_submit_report(session, channel_id)`，suspended 与 terminated 返回 False。
- 附件只存对象存储 key（license_file_key、file_key），本模块不落二进制。

## 9. 数据约定

业务表均含 id（UUID）、org_id、site_id、created_at、created_by、updated_at、deleted_at（软删除）；
本期没有金额列；配置与密钥只从环境变量读取；不引入任何向境外发送数据的第三方 SDK。

## 10. 实测

evidence 目录下为真实运行日志：

- pytest-sqlite.log：61 passed（SQLite 内存库）
- ac1-apply.log：6 个随机种子的 USCC 码逐个 POST 的真实状态码（3×201、3×422）
- uscc-cases.log、uscc-cases.json：种子、生成总数、6 个码与 200 样本分布
- alembic-sqlite.log：迁移 0001 与 0002
- pytest-pg16.log、alembic-pg16.log、pg16-tables.log：PostgreSQL 16.16 上迁移并跑同一套用例
- http-smoke.log：运行中实例的健康检查、201 与 422
- ac-states.log：逐条 AC 的期望值与实测值（制表符分隔）
