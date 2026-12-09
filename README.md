# 奏准 · 管风琴排练条款循证续问

虚构的松湾室内乐周筹备组轮用一座管风琴。演出领队、技术管理员、见习访客对其排练时段和控制台借用条件看到不同的纸本附条。口头转述常混入理事会未公开许可，也常沿用上周版。奏准接收每份文档和经过核读的段落，交付带来源版本与页签的逐问续问。

查询围绕管风琴排练的教堂授权条款与对话上下文，交付注明有效条款修订和页号的续问答复。更换告示、收窄权限或撤回分段会使存储的旧引用失效。

## 启动和复盘

需要 Python 3.11.2。以下命令在仓库根目录运行。

```sh
python3 -m app seed
python3 -m app demo
python3 -m app call notice-status --role viewer --body '{"code":"NO-26","at":1200}'
python3 -m unittest
docker compose up -d --build --wait
curl http://127.0.0.1:19814/health
```

服务 HTTP 的 `POST /session` 接受 `role` 和 `password` 并发放短期令牌。以 `Authorization: Bearer` 提交到 `POST /commands/<命令>`。`GET /commands` 列出当前权限范围。演示账号为 `admin`、`operator`、`viewer`，默认密码分别为 `admin-demo`、`operator-demo`、`viewer-demo`。

## 业务命令

| 模块 | 命令 | 用途 |
|---|---|---|
| 排练通知簿 | `notice-status` | 核验标题、当前时刻和发布角色，权限判断先于原文返回。 |
| 临时查阅范围 | `permission-at-minute` | 独立核验通知阅读范围；失效、角色不符或窗重叠时使用最窄授权。 |
| 分段证据索引 | `find-rehearsal-clause` | 只检索仍符合授权和文档修订的分段，返回带页号的原文证据。 |
| 排练短会话 | `follow-rehearsal-question` | 带上本会话的房间和主题，超过上下文时限便请求重新指明。 |
| 排练答复引用卡 | `revalidate-quote-card` | 以前置授权和四个版本比较重新解释已签的引用，屏蔽旧答案原文。 |

在线算法采用标题和条款词元加权、角色许可前置与引用指纹重验。有效记录、修订证据和操作回执经 SQLite WAL 持久化；命令执行和审计提交在同一事务。接口可用相应 `get-*`、`browse-*` 和 `revisions-*` 命令复核旧值与修订来源。

`fixtures/day.json` 包含虚构业务样例、操作和预期响应。第二次运行 `seed` 保留在线修订。`demo` 使用独立临时数据库并逐步输出 JSON。

容器包含 API、HTTP 网关、后台检查、SQLite 一致性备份与审计处理。默认数据库为 `data/service.sqlite3`。本地操作与容器的配置方法见 [运行手册](docs/operating.md)。项目采用 [MIT License](LICENSE)。
