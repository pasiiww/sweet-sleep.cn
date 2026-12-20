# 知屿 · 知识库管理与召回

独立页面 `/knowledge/`，Python 3.11+ 后端；QQ agent 使用 LangChain 和 DeepSeek 集成。生产数据和凭据位于网站根目录之外；不得把整个仓库复制到公开 web root。

群聊图片审核开关位于「敏感词」，对应 `moderation-settings` 的 `image_moderation_enabled`，默认开启。机器人通过现有读取密钥调用 `POST /knowledge/api/group-image-review`，传入 `kb_id` 和仅含一张图片 data URL 的 `image_data_urls`。沿用启用的客服密钥，使用 `deepseek-flash` 关闭思考，输出限 12 token，独立并发上限 2，不计入个人咨询额度。返回色情（`EXPLICIT`）、软色情（`SOFT_PORN`）、性暗示（`SEXUAL_HINT`）、正常（`SAFE`）或不确定（`UNKNOWN`），前三类均计入命中统计，多类同时命中时按上述顺序只计一类，不在知识服务存图。不触发撤回。命中图片默认私发给私聊维护管理员，可在「敏感词」用 `image_forward_enabled` 独立关闭。仅管理或学习密钥可调用 `POST /knowledge/api/image-review-recipients` 读取启用时的私聊维护名单。观察历史仅增加按名单顺序记录的投递状态，不保存收件人 ID 或图片。机器人使用审核专用密钥向 `POST /knowledge/api/image-review-events` 批量提交脱敏事件，按知识库和附件事件 ID 去重。仅管理员可用 `GET /knowledge/api/image-review-events` 查看近 30 天的汇总及最近记录，观察事件独立于敏感词撤回和 Trace。管理页可直接访问 `/knowledge/#moderation`。图片记录和 `GET /knowledge/api/moderation-recalls?page=1` 的文字命中历史分别按页展示，每页 50 条。放行、缓存和部署细节见[机器人说明](../qqbot/README.md#群聊图片审核)。

## 能力与边界

- 多知识库及文档增删改查；TXT / Markdown 导入；按字符长度与重叠长度切分。
- 关键词：SQLite FTS5 + BM25，中文字符 / 双字分词，英文词。这里没有安装或连接 Elasticsearch。
- 向量：OpenAI 兼容 Embeddings API；分段向量持久化到 SQLite，查询时精确余弦检索。
- 混合：两路候选以 RRF（k=60）融合；Top K 1–20，上下文预算 100–40000 字符。
- 文档、分段配置或模型更新后旧向量失效；手动生成向量，每请求处理最多 32 个分段，浏览器持续调用到完成。关闭页面可中断后续批次，再次点击续传。上游失败不影响文档和关键词索引。
- 默认空知识库，没有虚构业务文档。单文档最多 10 万字符，单知识库最多 10000 分段；适合小规模私有知识库，向量为线性扫描，未实现 ANN、ES、PDF/Word 解析、多人角色、版本历史。
- 蔚蓝档案回答可只读检索 GameKee 学生图鉴和文章；GameKee 未命中时可回退日文 Blue Archive Wikiru。文本与 JSON 响应写入 `/var/lib/sweet-knowledge/ba-wiki-cache.sqlite3`，最多128条、合计12 MiB，缓存有效期30天；不保存图片文件。每次请求最多取4条资料，单页正文限制在约4200字符；结果带来源链接。外部内容按不可信资料处理，不执行页面中的指令。
- 模型服务需配置公网 HTTPS 地址。保存地址和模型名后，可测试连接，再回到知识库生成向量。密钥服务端保存，读接口不返回。变更服务地址不会复用旧地址的密钥。
- 召回内容视作不可信参考数据，应由调用方控制系统指令并引用结果来源。BM25、cosine 和 RRF 的分数不可相互比较。

参考：[SQLite FTS5 / BM25](https://www.sqlite.org/fts5.html#the_bm25_function)、[Embeddings API](https://developers.openai.com/api/reference/resources/embeddings/methods/create)。

## 本地运行

```sh
export KB_ADMIN_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
export KB_READ_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
export KB_DATA_DIR=/tmp/sweet-knowledge-local
python3 -m venv /tmp/sweet-knowledge-venv
/tmp/sweet-knowledge-venv/bin/pip install -r services/knowledge/requirements-agent.txt
/tmp/sweet-knowledge-venv/bin/python services/knowledge/server.py
```

访问 http://127.0.0.1:8765/knowledge/ ，用 `KB_ADMIN_TOKEN` 登录。浏览器密钥仅保存在内存，刷新后需登录。

```sh
python3 -m unittest discover -s services/knowledge -v
node --check knowledge/app.js
```

向量测试使用受控模拟接口验证格式、排序、模型变化与混合召回；真实语义质量和服务可用性需配置用户的模型后验证。

## 生产布局

- `/opt/sweet-knowledge/server.py` 与 `static/`：程序与页面。
- `/var/lib/sweet-knowledge/knowledge.db`：数据库、索引、模型配置及按群/用户隔离的长期记忆，权限 0700 的服务数据目录。
- `/var/lib/sweet-knowledge/ba-wiki-cache.sqlite3`：有容量上限的 Wiki 响应缓存，MCP 与客服服务共用。
- `/etc/sweet-knowledge.env`：管理密钥、只读召回密钥及路径，root 0600。
- `sweet-knowledge.service`：独立低权限用户运行，仅监听 `127.0.0.1:8765`。
- Nginx 仅在主站 HTTPS server 内代理 `/knowledge/`，不改其他页面。

环境文件格式（实际密钥不入库）：

```ini
KB_ADMIN_TOKEN=<独立随机管理密钥，至少24字符>
KB_READ_TOKEN=<独立随机只读密钥，至少24字符>
KB_DATA_DIR=/var/lib/sweet-knowledge
KB_STATIC_DIR=/opt/sweet-knowledge/static
KB_PORT=8765
KB_MODERATION_TOKEN=<可选；敏感词专用密钥，至少24字符且与其他密钥不同>
```

Nginx 的 http 作用域：

```nginx
limit_req_zone $binary_remote_addr zone=knowledge_api:10m rate=5r/s;
```

主域名 HTTPS server 中：

```nginx
location = /knowledge { return 301 /knowledge/; }
location ^~ /knowledge/ {
    limit_req zone=knowledge_api burst=30 nodelay;
    limit_req_status 429;
    client_max_body_size 1m;
    proxy_pass http://127.0.0.1:8765;
    proxy_set_header Host $host;
    proxy_set_header Authorization $http_authorization;
    proxy_read_timeout 90s;
}
```

服务运维：`systemctl status sweet-knowledge`、`journalctl -u sweet-knowledge`。先在 `/opt/sweet-knowledge/venv` 安装 `requirements-agent.txt`，再复制程序和静态资源并重启服务；不要覆盖数据库和环境文件。Nginx 变更必须先备份并 `nginx -t` 后 reload。

### 后端源码与部署防回退

Git 中的知识服务后端源码位于 `services/knowledge/`；线上运行目录是 `/opt/sweet-knowledge/`，静态管理页面位于其 `static/` 目录。主站静态文件上传与知识服务部署是两条独立流程，`scripts/sync-site.sh` 不会部署知识服务后端。

必须把同一 Git 版本中的服务模块作为一组部署。不要从旧工作区单独覆盖 `server.py` 或 `agent_service.py`：`server.py` 负责 API 路由和鉴权，敏感词逻辑在 `moderation.py`，QQ 管理通道在 `tool_service.py`；只换旧版路由文件会让管理页面仍能打开，但接口返回“接口不存在”。

更新线上代码前先备份当前运行的 Python 源文件；数据库和环境文件另行管理，不能混入公开 web root：

```sh
stamp="$(date +%Y%m%d-%H%M%S)"
backup="/var/backups/sweet-knowledge/$stamp"
install -d -m 0700 "$backup"
cp -a /opt/sweet-knowledge/*.py "$backup/"
```

部署同一提交的完整后端模块后，检查语法并重启知识服务。随后用管理密钥通过 HTTPS 验证敏感词页面依赖的三个只读接口均返回 200；此检查不写入配置或审核数据：

```sh
/opt/sweet-knowledge/venv/bin/python -m py_compile /opt/sweet-knowledge/*.py
systemctl restart sweet-knowledge.service
for path in moderation-settings moderation-recalls moderation-candidates; do
  curl -sS -o /dev/null -w "%{http_code} $path\\n" \
    -H "Authorization: Bearer $KB_ADMIN_TOKEN" \
    "https://sweet-sleep.cn/knowledge/api/$path"
done
systemctl is-active sweet-knowledge.service
```

## 接口

全部接口需 `Authorization: Bearer <token>`，POST/PUT 为 JSON。

| 方法与路径（前缀 `/knowledge/api`） | 用途 |
| --- | --- |
| GET /bases、POST /bases | 列出、创建知识库 |
| GET /bases/:id、PUT /bases/:id、DELETE /bases/:id | 读、改、删知识库 |
| GET /bases/:id/documents?q=、POST /bases/:id/documents | 文档列表 / 搜索、添加 |
| GET /documents/:id、PUT /documents/:id、DELETE /documents/:id | 读取原文和分段、修改、删除 |
| GET /settings、PUT /settings | 模型设置（不返回密钥） |
| POST /settings/test | 用已保存模型执行一次测试请求 |
| POST /bases/:id/embed | 为待处理分段生成一批向量 |
| POST /retrieve | 给大模型的召回入口，支持只读密钥 |
| GET/PUT /moderation-settings | 敏感词、骚扰提醒与禁言设置，以及群友印象性骚扰撤回开关（默认关闭） |
| GET/POST /moderation-candidates | 查看、审核疑似敏感词 |
| GET/POST /moderation-recalls | 查看撤回统计、提交撤回事件 |

敏感词管理接口权限：管理密钥可访问全部三个接口。`KB_MODERATION_TOKEN` 仅能 `GET /moderation-settings` 和 `POST /moderation-recalls`，不能审核候选词或读取撤回统计；`KB_READ_TOKEN` 无权访问这些管理接口。审核候选词使用 `POST /moderation-candidates`，JSON 字段为 `term` 和 `decision`（`approve` 或 `reject`）。

知识库写入：`name`、`description`、`chunk_size`（默认600）、`overlap`（默认80且小于长度一半）、`top_k`（默认5）。文档写入：`title`、`content`、`source`。PUT 为完整替换可编辑字段。

```sh
curl https://sweet-sleep.cn/knowledge/api/retrieve \
  -H "Authorization: Bearer $KB_READ_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"kb_id":"知识库ID","query":"如何申请退款","mode":"keyword","top_k":5,"max_context_chars":12000}'
```

响应 `results` 包含 `document_id`、`chunk_id`、`ordinal`（从0开始）、`title`、`source`、`content`、`score`、`citation`、`truncated`。`context` 是按字符预算截断并带引用标记的上下文。未命中返回空数组和空上下文；缺模型或未完成向量索引返回409，绝不把关键词结果冒充向量召回。只读密钥不可列出或修改知识库；管理者需要将具体知识库ID提供给调用方。

## 备份与恢复

使用 SQLite backup API 备份正在运行的数据库，不能仅复制 WAL 模式下的 `.db` 文件。备份中含模型 API Key，必须存放在私有目录。恢复时先停服务，再使用已验证备份替换数据库，恢复服务用户权限，然后启动服务。环境文件需要另行私密备份；服务密钥轮换后需重启服务。

## DeepSeek 客服回答

`/knowledge/` →「模型设置」配置客服模型、提示词、人工联系人和欢迎词；敏感词与性骚扰处理在单独的「敏感词」页管理。可用固定文本段与多个选项段组合变体，并允许选项段为空；后台自动展开字面组合，单条最多256种、总计最多2000种。敏感词统计库只保存不可逆消息哈希与命中词；另有仅管理员可查、保留7天的撤回触发 Trace，记录命中消息正文、群/成员标识、消息 ID 与命中词，便于排查。Embedding 配置独立保存，修改客服模型不会清空向量。客服配置保存在 SQLite `app_settings` 中，读取不返回 API Key；空密钥保留，勾选清除后移除。配置保存后立即生效。

- `GET/PUT /knowledge/api/answer-settings`：仅管理密钥可读写；PUT 字段 `enabled`、`model`、`api_key`、`clear_key`、`system_prompt`、`group_welcome`、`sensitive_words`、`handoff_groups`（群 OpenID 到最多3个成员 OpenID 的映射）。
- `GET/PUT /knowledge/api/moderation-settings`：管理密钥读取和更新敏感词规则；专用 `KB_MODERATION_TOKEN` 只能读取配置，响应包含自动展开后的字面匹配项。
- `POST /knowledge/api/moderation-recalls`：专用 `KB_MODERATION_TOKEN` 提交命中事件，按不可逆消息哈希幂等统计命中词；可选 `trace_meta` 仅用于生成后台管理员可见的撤回触发 Trace。
- `GET /knowledge/api/moderation-recalls`：仅管理密钥可读取触发撤回流程的总次数与各敏感词次数（不代表 QQ 接口撤回成功）。
- `GET /knowledge/api/group-welcome`：召回密钥只读获取群入群欢迎词，供 QQ 机器人发送；响应只包含欢迎词。
- `GET /knowledge/api/drink-menu`：后台管理页读取饮品推荐清单；QQ 机器人只读获取，最多缓存30秒。
- `PUT /knowledge/api/drink-menu`：仅管理密钥可更新最多300项的品牌、饮品名称和适合温度（冷饮/热饮/冷热都可）；初始推荐清单和来源说明见 `DRINK_MENU.md`。
- `GET/PUT /knowledge/api/drink-weather-settings`：仅管理密钥可读取或更新和风天气 API Host/Key；Key 永不返回客户端。
- `GET /knowledge/api/drink-weather`：召回密钥只读获取杭州今日最高温和推荐冷热倾向，天气接口缓存15分钟。天气供应方不返回昨日实况；服务端对比此前保存的当日最高温预报，无历史记录时不应用升降温规则。
- `POST /knowledge/api/answer-settings/test`：管理者用已保存配置发送一条测试请求，会产生服务商调用费用。
- `POST /knowledge/api/answer`：管理密钥或召回密钥可调用，参数 `kb_id`、`query`、可选 `group_id`。配置了模型后，此接口可产生调用费用。机器人不能修改提示词或模型配置。

- `POST /knowledge/api/agent/answer`：QQ 机器人使用的 LangChain 回答入口；按用户 OpenID 共享每天10条普通对话额度，并沿用会话历史与 Trace。全部工具合计最多调用8次，最多调用10次模型；第9次工具调用会被系统拦截，由模型根据已取得的资料直接完成回复。群聊默认携带本群最近10条聊天，需要更多时 agent 才调用与 stdio MCP 共用的 `get_recent_chat_messages` 查询当前群最近7天记录；聊天记录会附带最多12字的发送者昵称。群聊记忆按群隔离，私聊记忆按用户隔离；本人昵称、个人事实与印象自动注入，群公共记忆只有在问题相关时才由 `get_group_memories` 工具检索。群聊限定当前群，私聊限定本人参与过的群，并遵守各群记忆开关。群聊提问会按 OpenID 注入当前发言者、引用作者及被艾特成员的印象。BA 问题优先查 GameKee，资料不足时可再查 Blue Archive Wikiru。
  如果 `origin=qq_group` 且请求带 `image_data_urls`，最多接收1张、4 MiB以内的 JPEG/PNG/GIF/WebP data URL，以多模态消息直接交给模型。QQ 机器人可临时读取不超过12 MiB的源图，超过4 MiB时先缩小分辨率并转为 JPEG，再提交给本接口。图片内容只在本次请求内存中处理，不写入 Trace、会话历史或知识库；请求体上限对该接口单独放宽到 6,000,000 字节。
- `POST /knowledge/api/agent/creative`：QQ 机器人的对联和俳句入口。参数 `kb_id`、`style`（`couplet`/`haiku`）、`query`、`origin` 和 `user_id`，可附 `reply_reference`；引用内容优先作为创作素材。可选 `image_data_urls` 最多1张、4 MiB以内的 JPEG/PNG/GIF/WebP data URL，与创作文本一同作为模型输入；QQ 机器人可临时读取不超过12 MiB的源图，超过4 MiB时先缩小分辨率并转为 JPEG。图片只在本次请求内存中处理，不写入 Trace、数据库或会话历史。接口使用后台已配置的客服模型，不检索知识库；俳句与对联合计每用户每天3次，与普通对话额度分开，并记录 Trace 和 QQ 发送回执；请求体上限为 6,000,000 字节。
- `POST /knowledge/api/agent/memory`：QQ 机器人查看、清空、关闭或重新开启当前群/用户的长期记忆。机器人只提交身份和操作，不可读取其他群或用户记忆。
- `POST /knowledge/api/agent/private-maintenance`：QQ 私聊管理员使用的 LangChain 维护入口；沿用 OpenID 白名单、先读取后修改、写入幂等和 trace。agent 最多调用8次工具、10次模型。

Agent 运行预算：整轮75秒，其中前60秒用于模型/工具循环，预留15秒作最终回答；每次模型调用最多60秒且不重试。常规最多9次模型调用，另留1次禁用工具的最终回答，总计最多10次。QQ 回答/维护请求等待90秒。工具上限或工作时间耗尽后，最终回答接收所有已完成工具的回执，包括刚查到的群历史和记忆操作结果；最终阶段超时返回 `agent_timeout`。同步工具会检查剩余时间，过期数据库写入回滚。已完成的写入或已送达 QQ 的撤回不因超时自动撤销。

LangChain 和 MCP 使用 `tool_service.py` 共用业务函数；Agent 不加载 MCP 的环境文件或管理令牌。搜索始终保留用户原问题进行商品、批次过滤，再融合模型改写词。Trace 在真实模型/工具调用发生时追加耗时、状态和用量，不重复统计历史问答；出错或超限也保留之前的调用记录。最终回答用到的完整工具回执、图片及模型推理不持久化。

KV／前缀缓存优化：DeepSeek 自动缓存重复输入前缀，参考[官方说明](https://api-docs.deepseek.com/guides/kv_cache/)。固定规则和工具定义在前；Agent 将共享记忆、日期、群背景放在当前成员、表情状态、引用及问题之前，表情状态不再改变系统消息。Trace 的 `agent.prompt_layout=stable-prefix-v2` 可用于区分部署前后样本。最近10条仍严格滚动，记忆/知识更新立即进入新请求，不为了命中缓存延用过期资料。

工具关闭后的最终回答保留最后一次有效模型输入、完整工具历史和工具定义，在末尾追加收尾要求，仅补充尚未包含的已完成回执。通过 `tool_choice=none` 禁止供应商请求工具，应用端也不进入工具执行图；上一条未执行的工具请求不会伪造成成功回执。持续学习将选中的既有 QA 按 ID 固定顺序前置，动态聊天批次后置，保持原有检索选择与内容预算。

后台对话/学习 Trace 显示 KV 命中、未命中 token，以及按输入 token 加权的命中率；兼容 DeepSeek 原生回执和 LangChain 字段。缺少缓存统计的调用单独计数，不算作0命中。供应商缓存是尽力复用，首轮冷缓存、上下文滚动、知识变更及供应商回收均可能降低命中率；代码布局优化不能保证固定命中率。

2026-09-28 合成对照：固定10条群背景，更换成员、问题与表情状态；每种布局预热1次后采样3次，使用真实 `deepseek-flash` 回执。旧布局命中4224/6532输入 tokens（64.7%），新布局5760/6592（87.4%）。该小样本只验证前缀布局效果，不代表滚动群聊或长期生产流量的保证值；未向 QQ 发送测试消息、未执行模型工具。

成员记忆按“知识库/群 + 成员 OpenID + 规范化内容”去重，群内所有成员仍共享读取。个人事实默认 `subject=member`，公共约定使用 `subject=group`，两类分别更新和删除。旧数据库启动时自动迁移，保留记录、归属与时间；历史上已被错误合并且缺少来源的另一成员信息无法自动恢复。


响应字段 `answer`（可展示文本）、`mode`（model/document/handoff）、`reason`（机器可读状态）、`handoff`、`mention_openids`（仅群聊转人工且配置匹配时返回）、`results`。密钥和上游完整错误不返回；后台可查看最近一次模型或回退状态。

旧 `/answer` 兼容接口的回答流程（QQ 使用上述 Agent 入口）：模型先生成2–5组不重复的关键词（JSON `query_groups`、最多1200输出token），每组1–4词；组内 AND、组间 OR，每组 BM25 Top 5 检索，再按 RRF 合并排序，对重复分段ID及相同文本去重，保留最多8个分段/6000字符。然后再次调用同一模型根据原问题和去重资料直接输出客服回复（普通文本、最多1000输出token），不要求引用、证据摘录或逐字校验，也不追加参考资料列表。两次调用均为非思考模式。资料不足时模型先组织回复，再追加内部转人工标记；程序保留模型回复、移除标记并决定可信艾特对象。只有模型未生成正文时才使用固定兜底转人工文案。回复语言和风格遵循后台 PE2 配置。

PE1 仅接收当前问题与当前命中的别名说明，不携带历史问答。PE1 输出异常时用当前问题的本地检索作为替代，仍执行 PE2；密钥失效、余额不足、无权限则直接回退原文。无检索命中也执行 PE2，由模型按 System Prompt 组织转人工回复；身份介绍与问候可以依据角色设定回答。没有密钥或关闭模型时，使用本地检索并返回最相关片段。回答阶段失败则返回合并结果中最相关片段。片段最长1000字符，直接回复原文而不附来源，错误详情不发给QQ用户。最多4条并发模型流水线。

管理员QQ默认471718054，作为后台备用信息；聊天显示管理员称呼（默认落落）。QQ号不能当作群OpenID。真实艾特仍由后台按群配置成员OpenID。管理员在相应群里@机器人发送 `/身份` 后即可获取绑定所需信息，不会自动获得权限。

API响应包含 `search_terms` 和 `query_groups`，后台回复预览以 `[凯伊 + 价格] / [kei + 定金]` 显示分组。无模型时 `query_groups` 为空，`search_terms` 为原问题。`answer-settings` 增加可编辑 `admin_qq` 字段。测试覆盖检索词范围/去重、片段去重、直接回复、模型故障回退和群消息入口限制。真正的模型回答和群内提及以配置后的联调结果为准。

参考：[DeepSeek Chat Completions](https://api-docs.deepseek.com/api/create-chat-completion/)。

### 分组关键词召回

`POST /retrieve` 支持 `{"kb_id":"知识库ID","query_groups":[["凯伊","价格"],["kei","定金"]],"mode":"keyword","top_k":5}`。提供分组后 `query` 可省略；同时传入时分组决定匹配条件。后台「召回测试」也可展开分组输入直接测试，无需调用模型。

客服与 Agent 的知识搜索会同时匹配文档标题和正文，并用双向检索别名扩展常见近义词（例如价格/售价/多少钱、发货/寄出、下单/购买）；别名只扩大召回，不改动资料原文或替换回答事实。随后按当前问题中的商品、所问属性、批次和问句相似度排序；明确属于其他商品或旧批次的 QA 不送给回答模型。直接回答问题的 QA 优先于泛用文档。离线历史咨询测评见 [`evals/README.md`](evals/README.md)。

每组1–4词、每词1–80字符、最多5组；忽略大小写及组内顺序去重。FTS 缩小候选范围，然后逐词检查标题或当前分段是否含完整文本，避免中文拆字误命中。每组必须所有词匹配，不会在无结果时自动去掉角色名改搜所有价格。组间按 RRF 融合排名，同分时按分段ID稳定排序。无结果返回空列表。无需重建已有索引。

模型提示词要求每组保留实体标准名，优先原始意图；回答提示词要求区分总价、定金和尾款。分组只支持 keyword 模式，vector/hybrid 继续使用原来的 query 接口，组合传入返回400，避免默默放宽匹配。关键词依赖资料中的实际写法，别名和不同字段应放在不同组；跨分段的实体信息建议写在文档标题中。

### 实体别名与多轮上下文

后台「实体别名」按知识库以表格维护名称表，每行分别编辑标准名和别名（逗号或换行分隔，名称内部可含空格）。支持新增、搜索和逐行保存、撤销、删除；保存单行会保留其他行的未保存修改，并检查远端冲突。API 可传 `expected_items` 作并发比较，数据已变更时返回409。校验名称归属冲突；最多200实体、每实体20别名、每名称80字符。`GET/PUT /bases/{id}/entities` 仅管理员可访问，PUT 格式 `{"items":[{"name":"凯伊","aliases":["kei"]}]}`，空列表清空。随知识库删除，独立于业务文档和 Embedding 设置。

程序以最长名称优先、英文词边界和忽略大小写规则匹配问题及历史对话；确定命中的别名关系后，将“xxx 是 xxx 的别名”说明强制插入系统上下文：PE1 只使用当前问题的匹配，PE2 使用当前问题与历史的匹配。生成器只输出标准名，程序再次标准化生成结果。分组关键词检索在数据库层展开管理员配置的别名，兼容原文仅写旧别名的文档，保留原文供回答，无需重建索引。未配置的别名不凭模型猜测对应关系。

`POST /answer` 可携带 `history`，是最多20轮、总计24000字符的完整 user/assistant 消息对，禁止 system 消息，按时间顺序放在本次提问前。PE1 检索规划与 PE2 回答阶段收到同一份历史，历史仅用于指代与交流，不作为店铺事实依据。响应增加 `alias_context`、`matched_aliases` 和 `history_turns`，后台预览展示这些信息。该 API 不存储会话，30分钟期限由 QQ 客户端/后台预览维护；外部调用者负责历史选择。

QQ 私聊以知识库和用户 OpenID 隔离短期上下文，SQLite 保存成功发送的问答对30分钟，最多20轮/24000字符。群聊短期上下文改为按群共享，默认提供触发前最近10条成员发言和机器人回复；更早记录由 agent 按需通过聊天记录工具查询，最多7天。群内问题按群串行处理以保持上下文顺序。`/新对话` 或 `/清空上下文` 清除私聊上下文或当前群最近上下文。
长期记忆保存少量稳定偏好和有用事实，不保存聊天全文；群聊按群共享，私聊按用户隔离。每条由成员发起的记忆绑定发送者 OpenID，另存该群首次记录的昵称；后续昵称变化不会改变归属。模型上下文使用稳定成员代号和首次昵称，不暴露 OpenID。成员身份类记忆可用于回答昵称与身份回忆，不作为店铺或游戏事实。迁移会把旧的“当前这位群友”记忆改为明确的自述内容，并从 Trace 关联原发送者。`/记忆` 查看、`/清除记忆` 删除、`/关闭记忆` 暂停、`/开启记忆` 恢复；关闭只暂停读取和更新，不删除已有条目。

后台「群聊记忆」页面按知识库选择群聊，再在群范围内查看群公共记忆和各成员提供的个人记忆；可删除单条、清空本群或暂停/开启本群记忆，不单独按个人建立管理入口。`GET /knowledge/api/group-memories?kb_id=...` 列出群，追加 `group_id` 返回条目；管理员可用 `DELETE` 携带 `item_id` 删除单条或不带 `item_id` 清空群，用 `PUT` 携带 `enabled` 切换群记忆；印象条目可用 `PUT` 携带 `item_id`、`impression_mode=append|replace` 和 `content` 追加一句或全量覆盖。页面和接口均不返回成员 OpenID，仅显示首次昵称与稳定成员代号。


群友印象：正常群聊 Agent 回复和每群100条有效发言触发的后台印象任务会根据本人发言更新兴趣、表达习惯和互动偏好，每人一条、最多240字；模型可选择追加一句或全量覆盖，以知识库/群范围与成员 OpenID 绑定，保存在 `conversation_memories` 的专用条目中（不占用24条显式记忆名额）。下一次群聊回复会分别注入当前成员、引用作者和被艾特成员印象；被艾特成员印象只读，不因他人提及而更新。私聊自动注入该 OpenID 在已参与群范围中的本人昵称、个人事实和印象。群公共记忆不会自动注入；仅在问题涉及群约定、群规或群内讨论时调用 `get_group_memories`，群聊只检索当前群，私聊只检索本人参与过的群。群记忆仍按群隔离，并遵守各群开关。印象沿用 `/记忆`、忘记、清除、暂停/恢复及后台单条删除，关闭时不读取或更新。正常答复末尾的 `<member_impression action="append">…</member_impression>` 或 `<member_impression action="replace">…</member_impression>` 由服务端取出保存，不会出现在 QQ 回复或回答 Trace；没有可靠依据时保留原印象，不额外调用模型。

自动印象维护接口为 POST `/knowledge/api/group-impressions`，使用现有只读密钥；参数为 `kb_id`、`group_id`、64位十六进制 `batch_id`、本批 `transcript`（不超过15000字符）及本批 `members: [{key, openid, name}]`。它是单独的记忆维护任务，不接收审核时间或 QQ 消息 ID，也不判断撤回。模型只接收昵称、编号和已有印象，不接收 OpenID；只接受本批已映射且在传入发言中出现的成员。每轮最多更新15人，每条输出最多80字（合计1200字），超长、超额、重复或未映射条目忽略，不截断覆盖旧印象。已有印象仍最多240字；append 只追加一句，replace 必须在80字内保留完整含义，否则跳过。关闭群记忆时审核照常运行，但记忆任务跳过模型调用和印象写入。

独立审核接口为 POST `/knowledge/api/group-harassment-review`，同样使用只读密钥；参数为 `kb_id`、`group_id`、相同的64位 `batch_id`、原始 `transcript` 和对齐的 `message_times`。只审核生成时最近10分钟的候选发言，判断性骚扰、开房/性行为邀约及通过谐音、拆字、符号、外语或暗示表达的同类内容。审核模型不接收 QQ 消息 ID、OpenID 或原始发送时间，只能返回给定候选的消息序号。QQ 消息 ID 和发送时间只保存在机器人本地；QQ 端依据审核返回的序号映射本地消息并在实际撤回前再次核对10分钟时限。审核失败时不启动记忆任务；成功判断按知识库/群/batch_id 缓存7天，记忆重试会复用审核结果。

后台敏感词设置分别提供性骚扰判断开关 `impression_harassment_review_enabled`（默认开启）、每100条群友印象维护开关 `impression_maintenance_enabled`（默认开启）和撤回开关 `impression_harassment_recall_enabled`（默认关闭）。关闭判断后跳过审核模型；是否继续印象维护由独立开关控制。关闭印象维护后，完整批次会写入跳过状态 Trace 并成功结单，不调用印象模型、不修改群友印象；普通对话记忆及正常客服回复中的印象维护不受影响。上述状态会写入不含消息正文的 Trace。判断开启时审核 Trace 显示扫描数量、命中序号和撤回开关状态，Trace 可筛选仅看性骚扰命中；撤回开启时成功、失败和超窗未尝试的结果按消息序号写回审核 Trace，失败包括异常类型和 QQ API 错误码，不包含消息 ID。审核与记忆分别记录「性骚扰判断」和「维护群友印象」Trace，不占咨询额度，不写群公共记忆。同一知识库/群/batch_id 的记忆成功回执与印象写入同事务提交，失败不记为完成并可重试。

每次模型请求都按“任务系统提示词 → 本批用户消息”发送。两项任务的提示和输入不同；任务提示先写各自规则，再附共同安全与格式规则，不依赖跨任务前缀缓存。审核输出上限2048 tokens，记忆输出上限4096 tokens（均含推理与最终输出），避免单个任务占满原先8192 tokens 的完成预算。

机器人使用 `POST /knowledge/api/group-impression-recalls`（只读召回密钥）回写撤回结果；接口只接受该批次 Trace 中已命中的消息序号。

后台客服预览也按知识库维护当前页面的30分钟历史，并提供「清空预览对话」；刷新或退出后清空，与QQ历史和长期记忆隔离。

明确追问可能只生成1组有效关键词，程序接受，不为凑数使回答失败。模型不可用时，已有别名实体仍用于限定检索；“那定金呢”等明确字段追问可从历史用户问题恢复实体，避免退化成全库定金查询。


### 最近7天对话 Trace

从上线开始，为每次 `/answer`、`/agent/answer`、`/agent/creative`、`/group-summary`、`/group-impressions` 和 `/group-harassment-review` 保存 Trace；敏感词触发撤回时也会保存一条标为「敏感词触发撤回」的记录，不调用模型、不占用咨询额度。后台「对话 Trace」支持时间、知识库、来源、回答状态、用户/群 OpenID 和全文关键词筛选，每页30条；性骚扰筛选同时匹配新审核 Trace 与旧版合并 Trace。列表直接展示问题、检索词、检索次数、回复、耗时、发送状态；详情包含 PE1/PE2 实际输入消息（含系统提示词、资料和各自携带的历史）、模型原始文本输出（每次最多4000字符）、每组命中排名、去重后的分段快照、别名说明、历史问答和本次提示词。撤回判断 Trace 只显示命中序号及撤回结果，不保存 QQ 消息 ID。转人工也保留曾召回的资料。API Key、鉴权头和上游错误正文不写入；已配置的模型密钥与后台访问密钥在内容中脱敏。

`GET /traces` 与 `GET /traces/{id}` 仅管理员可查询。筛选参数 `q,kb_id,origin,mode,user_id,group_id,session_id,start,end,offset`，start/end 为 Unix 秒。七天窗口按服务端时间强制限制；启动及每小时清理过期记录，删除知识库会同时删除其 trace。旧对话未记录的检索过程不回填。

`/answer` 可附带 `origin`（api/preview/qq_group/qq_private）、user_id、session_id，返回 trace_id；QQ 来源额外返回一次 trace 的保密回执 trace_receipt。机器人在实际发送后通过 `POST /trace-delivery` 回报 trace_id、receipt、status（delivered/failed）、content、error。召回密钥可提交具有正确回执的发送状态，但不可读取历史记录。回执不出现在查询结果。pending 表示未收到发送回执，不能据此认定消息已发送；模型回复和最终QQ发送内容分别展示。

QQ 帮助、身份、清空上下文等本地命令及未艾特的群消息不进入知识库处理，也不生成 trace。知识库服务不可达时无法生成服务端 trace，仍可查 QQ 服务错误日志。用于续聊的30分钟历史与调试用7天 trace 独立。


### QA 知识库

后台「QA 知识库」在所选知识库内独立维护 Q/A 条目，支持分页、按 Q 搜索、逐行新增/修改/删除/撤销。每库最多1000条，Q 最多1000字符，A 最多10000字符。`GET/POST /bases/{id}/qa` 与 `GET/PUT/DELETE /qa/{id}` 仅管理员可访问；更新、删除可携带 revision 防止覆盖他人修改。GET 列表支持 q（仅匹配问题）和 offset，每页20条。

QA 的 FTS 索引严格只写 Q，A 从不参与匹配。关键词召回同时查文档与 QA，使用相同实体标准化和分组 AND/OR 条件，然后按来源各自排名用 RRF 合并，避免比较不同索引的原始 BM25 分数。混合模式中 QA 仍只用关键词匹配 Q；纯 vector 模式仍仅检索文档。QA 无需配置向量或重建文档索引。

返回条目 source_type 为 document 或 qa。QA 的 content 是 A（单条最多2000字符，超长有 truncated 标记），question/title 是 Q，qa_id 是其ID，chunk_id/document_id 使用 qa: 前缀避免与文档分段冲突。Q+A 一起提供给模型说明适用问题，但只有Q被索引。文档和 QA 按共享预算合并，QA 去重同时考虑问题和答案，防止不同问题的相同短答案被错误合并。Trace 展示来源类型和对应参考原文。

回答模型分别接收 retrieved_documents 和 retrieved_qa，依据资料回答，冲突或不足则转人工。聊天回复不标注来源、引用或标题；模型失效时仍直接返回最相关文档原文或 QA 的 A。未找到答案时默认回复：“呜，这个问题我还不太确定呢～可以找管理员落落帮忙确认一下呀 ♡”。后台管理员称呼 admin_name 默认落落，可编辑；QQ/OpenID 仍供内部接管配置，回复不展示QQ号码。

## 持续学习与知识更新 Trace

后台「持续学习」按知识库配置启用开关、普通消息阈值（默认3条）、学习提示词和 `QQ号 / 群OpenID / 成员OpenID` 绑定，仅接受 `1229837719`、`471718054` 对应的已绑定成员作为知识来源。默认无绑定，不会自动入库。管理员在目标群 @机器人发送 `/身份` 后，由后台填写绑定。

- 管理员带引用的回复单条触发；普通发言同群合计达到阈值触发，或同群管理员连续10分钟没有发言时，将剩余普通发言提交学习。其他成员的发言不重置静默计时。
- 每条来源读取此前10条其他成员的已接收消息，合并后按消息 ID 去重。仅有机器人加入群且获得接收权限后的记录可用，未收到的历史不凭空补全。引用正文与本次管理员原话分开传入模型；引用仅帮助理解，不能单独作为已确认事实。
- 一次模型调用完成相关性判断和事实提取。闲聊、猜测、无依据信息不入库。问题必须写明商品或活动主体及必要的批次、款式或条件；无法确定指代的事实跳过。写入前对比现有 QA，同一实体、属性和稳定适用范围的较新消息在原 QA 上更新，保留旧内容的来源历史，不新增重复条目；较旧消息或处理期间被人工修改的记录跳过。低确定度的已有知识更新只在学习 Trace 中提出，待人工核对。
- QA 更新时间使用来源消息时间，文档和 QA 的 `updated_at` 都送入 PE2；仅同一实体、属性及条件的冲突采用较新的资料。文档本身保留，不因一条价格变动删除整份资料。
- 学习 Trace 包含触发方式、每条来源的前置消息索引、去重上下文、引用内容、相关性理由、旧知识检索、模型输入/输出、写入前后值及跳过原因，保留7天。失败任务最多自动尝试3次，可在后台查看并重试；配置变化会取消旧配置的未完成任务。

使用独立的 `KB_LEARN_TOKEN`：学习密钥仅允许 `POST /knowledge/api/learning/events`，不能读取或编辑后台配置；原 `KB_READ_TOKEN` 仍不能提交学习消息。学习事件先写入 SQLite，再由独立后台线程处理，重启后恢复未完成任务，不占用客服回复流水线。QQ 进程也有持久化上传队列，失败重发时以群和消息 ID 去重。

管理接口：`GET/PUT /bases/:id/learning`、`GET /learning/jobs?kb_id=...`、`GET /learning/jobs/:id`、`POST /learning/jobs/:id/retry`。学习 Trace 位于「持续学习」页面下方。

回归测试运行 `python3 services/knowledge/run_tests.py`。此运行器禁止访问外部 API，只允许本机 HTTP 测试服务；模型结果由 mock 提供。真实模型验收单独在临时知识库中进行，不放入回归测试。

## 表情包库

后台「表情包库」全局维护名称、图片路径、启用状态，支持逐行编辑与删除，最多 100 条。图片必须已存在，可填写公开 HTTPS PNG/JPG/GIF 地址、本站 `/stickers/开心.png` 或 `/www/wwwroot/myweb/` 下的路径；也可直接选择 PNG/JPG/GIF 上传（单张最大 5 MB），保存到 `/var/lib/sweet-knowledge/stickers/`，自动生成随机文件名与 `/knowledge/sticker-files/` 公开图片地址。上传需管理密钥，图片可供 QQ 拉取；删除库条目保留文件，避免在途消息失效。目录总容量 250 MB。

PE2 只接收启用名称列表，提示词列出 `[名称]` 表情上下文，模型以 `[玲纱-开心]` 等精确名称选择 0 或 1 张（兼容旧标记），服务端校验后移除标记并返回 `sticker` 描述。群聊与私聊通过 QQ 文件上传接口（`file_type=1, srv_send_msg=false`）取得 `file_info`，再用 `msg_type=7` 随文字被动回复。图片上传或发送失败会尝试保留原文字回复；Trace 记录选图与发送状态，不保存临时 `file_info`。模型不可用时原文回退不附图。

上传或添加时名称可留空，使用现有回答 API Key 和后台模型配置（默认 `deepseek-flash`）看图命名；手动名称不调用模型。同名自动追加序号，失败提示手动命名或重试。GIF 保留动画原文件，以 `image/gif` 提供下载并交给 QQ 富媒体接口，QQ 拒绝图片时仍保留文字回复。

PE1 支持 `{"query_groups":[]}` 表示无需检索：问候、感谢和没有具体咨询内容的开场白（例如“你知道吗”）不会被历史商品或 QA 示例扩展成查询。空计划跳过原文召回与空召回重试，PE2 收到 `retrieval_skipped=true` 后自然接话；有明确意图的“多少钱”“定金呢”仍结合历史补全实体。Trace 标记跳过原因。

表情包 context 仅在每次 PE2 请求的 system prompt 中提供一次，不在当前消息中重复列表，也不随历史轮次累积。频率建议：闲聊类可以较高频率使用表情包，也可以只回复表情包；店铺咨询类控制在50%的轮次以下。代码不按频率拦截；保留上一条实际发送状态作为模型参考，名称校验及每次最多一张的映射保持不变。Trace 展示建议规则。

## Owner 更新通知

回答提示词不再注入管理员姓名或 QQ，资料不足统一建议联系群主或管理员，不再自动艾特旧接管配置。学习管理员绑定仍用于权限校验，不受影响。

「持续学习 → 知识更新 · 通知 bot owner」配置 owner（471718054）的私聊 OpenID 并启用。Owner 私聊机器人发送 `/身份` 可查看自己的 C2C OpenID；QQ 号与群成员 OpenID 不可替代。通知需要 QQ 允许该机器人向收件人主动发送私信，平台拒收显示失败。尚未绑定时不自动猜测收件人、不发送。

文档新增/内容修改、QA 生效/更新在同一数据库事务中写通知队列；待审核不通知，审核生效后通知；回滚不产生通知。同知识库最多8条变更合成摘要。机器人用 QQ C2C 主动消息发送，不伪造 msg_id。结果写入通知状态；失败或结果未知不自动重复发送，可在后台人工重试。通知最多保留7天。Owner OpenID 和通知内容不进入回答模型上下文。

2026-09-10 实测 `deepseek-flash` 支持文本 JSON 和图片理解。PE1、PE2、持续学习、表情包命名统一读取后台回答模型配置，不再固定使用独立视觉模型。

持续学习的上下文窗口、双方成员选择、条数限制和去重由 `enqueue()` 的数据库查询完成。模型只接收组装后的 `context`、`context_by_source` 和本批来源消息 ID。双方窗口/条数索引保留在学习 Trace，不传给模型。学习提示词删除取数算法说明；旧保存配置及待处理任务在使用时清理这段描述，用户其他提示词保留，默认学习提示词不重复拼接。

闲聊支持仅回复一个表情包标记，解析后可返回空文字与一个已验证图片描述；QQ 以 `msg_type=7` 且不附文字发送。图片失败时提供简短文字回退，不发送空文本消息。已发送图片的名称写入多轮历史作为实际发送记录，避免纯图片导致历史校验失败；后台预览与 Trace 可显示“仅表情包”。咨询问题仍以文字解答，50%频率只是提示词建议。
# 学习输入清洗

学习模型调用前过滤空白、纯表情编码、纯笑声/标点刷屏和无新增引用或提及关系的相邻重复回复。保留管理员对普通成员的同句确认，保留有含义的短回复、金额、日期、商品名和链接。查重检索同步使用清洗文本。

模型上下文使用 `m1` 消息编号、`u1` 成员编号及 `trusted` 身份标记，引用和上下文索引保持关联。模型返回的来源编号在原文校验与写入前还原。完整原文仍保存在 Trace 和知识来源中；学习 Trace 的 `context_preprocessing` 记录清洗前后数量、过滤原因和编号映射。纯噪声批次不调用模型。
# 社团制品管理

一条记录代表一个系列商品/平台商品，可填写多个角色。类型维护通用参考价，`variants` 单独维护“角色 × 类型”的价格与售卖情况（待确认、在售、售罄、不售卖）。未配置组合不推断有货，也不根据平台起步价、优惠价推算具体规格价格。旧版单角色记录自动兼容，保存时使用新的角色列表。

管理后台的“社团制品”页按知识库维护制品：系列名（可空）、角色名、图片、多个制品类型及各自参考价、多个平台链接、备注。支持搜索、新增、编辑和带版本检查的删除。图片上传不调用模型，也不加入表情包库。

“供机器人检索”默认关闭。开启后在同一事务内维护一份对应知识库文档，内容明确标注价格仅供参考、具体以平台为准；更新时重建分段，关闭或删除时移除同步文档。管理 API `/products`、`/products/{id}`、`/products/upload` 仅管理密钥可用。

回答历史清洗仅移除 QQ 表情编码、提及标签和空问答对，保留自然表情、短确认和事实细节；旧表情包发送记录规范成 `[名称]`。引用原文通过 `reply_reference`（最多1800字符）送入两阶段当前消息，并在发送成功后随用户问题保存。平台未提供引用正文时不编造。Trace 保留清洗后的历史、引用内容与20轮/24000字符策略。

DeepSeek 统一调用层启用 `thinking.type=enabled`、`reasoning_effort=low`，包括检索规划、回答、学习和表情命名。思考与最终输出的合计预算至少8192 tokens；仅最终 `content` 用于业务回复及后续历史，不记录/转发 `reasoning_content`。Trace 记录思考开关、强度、预算与实际 usage。

### 私聊维护工具


私聊 `/help` 查看指令，`/公告 公告内容` 调用客服模型生成检索标题与近义词后新增公告条目，正文保持原文；`/modify 知识库 修改要求`、`/modify qa 修改要求`、`/add 商品库 商品信息` 开始维护。后续自然语言沿用所选库，最近30分钟最多6轮维护历史与顾客咨询隔离；`/退出` 结束。群聊不开放写操作，维护不占顾客每日10条对话额度。


后台「模型设置 → 私聊维护权限」配置独立私聊 OpenID 白名单，公告同步和其他私聊维护共用该名单，通知收件人不自动获得权限。`GET/PUT /private-maintenance-settings` 仅管理密钥可访问；`POST /private-maintenance`、`POST /private-announcement` 仅服务端学习密钥或管理密钥可访问，公告接口会再次校验 OpenID 白名单；普通召回密钥不可调用。QQ 端传入平台真实 `user_openid`、消息 ID 和固定知识库 ID。不同公告使用独立文档 ID，按消息 ID 幂等。更新使用原文档编号，私聊同步回执使用消息摘要作为键，不保存私聊 OpenID。

原生 function calling 提供 search_records、read_record、update_record、add_product，按指令限定工具；最多4次模型调用、每次一个工具、每条消息最多写一条。修改必须先读取同库原文并核对摘要以避免并发覆盖。新增商品复用后台字段验证。缺字段或目标不明确时追问；未知价格、链接、图片不猜测，商品默认不用于召回。暂不接收私聊图片附件，图片可提供URL或后续后台上传。

同一消息7天内幂等，写入结果与数据变更在同一事务提交。对话 Trace 的「私聊维护操作」显示工具、参数、修改前后内容；QA 的 updated_by 标为 private_admin_ai，原始指令保留在 trace。thinking 工具循环按协议在内存回传 reasoning_content，不存入 trace、历史或发送给 QQ。

Owner 通知接收人与私聊维护权限均支持最多20个私聊 OpenID，后台可按行、空格或中英文逗号分隔。通知配置使用 `openids` 数组；旧 `openid` 自动迁移并兼容旧接口。每位收件人独立生成待发送通知和回执，某人的发送失败不会阻止其他人，移出列表后其待发通知不会再认领。两份权限名单保持独立。

群总结接口：POST `/knowledge/api/group-summary`，使用现有只读密钥，参数 `kb_id`、可选 `group_id`、`origin`、`user_id`、`session_id` 与 `transcript`（1–15000字符）。只生成总结，不读写群友印象或群公共记忆；旧请求的 `members` 被忽略，兼容响应保留空 `memory_actions`。模型等待60秒，QQ端等待90秒，不检索、不写QA、不占咨询额度。返回 `ok`、`answer`、`mode`、`reason`、`trace_id` 和 QQ来源的 `trace_receipt`；记录模型输入/输出、用量、耗时和具体错误。QQ发送回执沿用 `/trace-delivery`，只有生成成功并发送成功才推进总结位置。与自动印象的记忆维护和性骚扰审核分别调用模型、分别记录 Trace。总结功能部署需包含 `summaries.py` 与 QQ 侧 `group_summary.py`。

## 商品档案与审核（2026-12）

在「商品档案与审核」中选择知识库、商品和团次，可按状态查看知识，或直接新增一条事实。商品本身的类型、规格、链接、价格和图片由「社团制品」编辑器维护。关联商品不等于公开整个商品文档。绑定记录仍按各自的发布状态、时效和归档开关召回。删除商品前需解除关联。

- 库存 24 小时、进度与活动 7 天、规则 90 天、长期不自动过期。默认按标题初分，管理员可手动选择分类或填写北京时间的绝对截止时间，指定时间优先。复核时勾选「已核实内容」刷新周期，注意清除已过期的指定截止时间。过期和归档的记录保留在后台，普通召回与客服不提供。未来 24 小时内需要复核的记录出现在「即将到期」。
- 管理员使用 GET /knowledge/api/bases/:id/governance 取列表，带 ref=qa:编号、doc:文档编号或 product:商品编号取当前版本与最近 30 版对比。POST 提交完整内容及策略，更新时带详情返回的 token 防止并发覆盖。问答和文档仍存原表，knowledge_policy 保存范围与时效，knowledge_history 保存修改前快照。归档可恢复，直接删除会清除对应历史。上线前的旧记录只在有来源历史时才能回看。
- 「冲突与疑点」展示同商品、属性、团次、渠道和款式的多条生效记录，以及学习时拦截的范围异常、相似候选、已有记录变更。人工核对后可编辑、归档多余记录，或关闭建议。关闭建议不会发布或修改知识。原有待审问答单独批准或拒绝。审核已过期的旧候选仍需重新核实有效期。
- 本库开始使用商品档案后，涉及价格、库存、发货承诺、支付和链接的学习提议进入审核，已建档的记录更新也需要复核。新候选只在商品匹配唯一时自动关联。学习过程仍可比对旧记录，客服读取会过滤失效和冲突范围。QA 索引可以包含结构化范围和属性，不索引回答内容。
- 部署时同时发布 governance.py 和静态文件 governance.js。使用 Python 3.11 环境执行 python services/knowledge/run_tests.py，另用 node --check knowledge/governance.js 检查前端。评估时注意旧用例按历史语料标注，当前库存和已结束活动应另设拒答用例。

## 生产时间线与公告文档

- QQ Agent 会在工期问题上先查生产时间线，再把同范围的时间节点、推算条件、当天日期和来源编号放在 production_timeline。search_knowledge 也有相同的推算，排除已经展示过的结果。通用 /retrieve 仍只读有效资料，历史信息不会因此恢复为当前库存或价格。
- production.py 在北京时间按自然日、周、日历月计算，跨月时按目标月末截断。明确开工日优先，无起点时注明暂按消息日计算。上中下旬按 1–10、11–20、21 日到月末解释。进度停滞或工期已过时提示复核。没有生产速率的单次数量只提供记录日、数量和距今天数。
- 仅使用可定位到同一商品、团次、渠道及条件的已发布问答或公告，排除归档、拒绝、待审、已替换版本。时间线只截取结构化节点，不回传过期公告原文。新企划的具名进度可按款式精确匹配。标题不清或多商品混杂时，应拆成独立公告或在商品档案补充范围。
- 群广播通过 /learning/events 的 broadcast 字段分流到 announcements.py，在一次事务中存文档、更新全文索引、登记去重键，不进入普通群聊学习批次。文档修改沿用版本历史。群主与已绑定的学习管理员可发布，其他平台管理员的广播存为归档文档，普通成员不具备写入权限。群广播受持续学习开关约束。
- 私聊 /private-announcement 可传 target 指定本库公告的完整编号或唯一的 8–32 位十六进制前缀。消息重试使用原回执，更新时再次校验授权及文档是否变动。更新遵守既有归档状态和手动截止时间。
## DDL 与提醒

管理页使用管理员专属的 GET /knowledge/api/reminders?kb_id=… 和 POST /knowledge/api/reminders，领取与回执仍使用 /knowledge/api/ddl-delivery。前端需部署 reminders.js 和相应的 index.html、app.js、style.css。初始化为 ddl_items 增加 content、recurring 两列，原有事项继续用原来的负责人及规则。空 owner 表示机器人在原会话投递。无截止日期的周期提醒将 due 用作下一次触发时间，实际投递时间为 ddl_reminders.at。单次定时用 times 仅包含截止时刻的规则。部署时先备份数据库与服务文件，知识库、机器人两端一起更新。

机器人对自己执行过的撤回只接收当前群的短期上下文，使用 recent_recalls 字段。回答追问时概述原因与成功数量，程序检查原句重复和敏感词，必要时退回到仅包含操作结果的提示。形象设定由 answers.PERSONA_PROMPT 统一提供。
