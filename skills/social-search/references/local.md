# 共用的本地记忆

默认使用 ~/.local/share/social-search/memory.sqlite3。所有 Agent 用相同主题名。需隔离时给单个进程传绝对路径 SOCIAL_SEARCH_DB。不要把临时目录或仓库目录当作长期存储。

## 继续调研

```sh
social-search topics
social-search memory --topic cua checkpoint
social-search memory --topic cua changes --after 0
social-search memory --topic cua flags
```

changes 按 seq 顺序列出证据。用上次报告给出的 checkpoint 替换 0，只看之后的变化。若跨会话没有旧序号，从最近的 summary 和其后记录恢复。checkpoint 是该主题最后一条证据的序号，状态标记单独查询。运行前拿当前序号，完成后可再次读取该序号之后的变化写入报告。

## 整理候选

```sh
social-search pool --topic cua --top top.json --latest latest.json --limit 8 --recent 3 --compact
social-search pool --topic cua --top cards.json --save
```

输入可来自 x-search 的 JSON 列表、redbook 的 items 或整理后的 JSON 卡片数组。每张卡片使用 url、summary 和可选 revision。默认预览未变以外的记录，--all 也看旧记录。--compact 仅返回短名单和计数，省略其余候选。--save 会标记整批卡片为“已见”，包括未展示在短名单上的条目。没有正文阅读证据不要标成已读。先预览再保存。原始 JSON 可能含临时访问参数，放在私有临时目录，用后按任务要求处理。

## 写入可复核的证据

```sh
social-search memory --topic cua ingest reviewed.jsonl
social-search memory --topic cua flag author ExampleAuthor watch
social-search memory --topic cua flag job https://example.org/jobs/42 interested
```

每行一个 JSON 对象，使用 ingest - 可从标准输入读取。只保存已审查的公开摘要，不保存未审查的整页 HTML、用户私信、Cookie 或授权 URL。示意格式如下，勿当作真实发现。

```json
{"url":"https://example.org/post/42","channel":"image","locator":"图2","summary":"证据概述","project":"Example","revision":"v1"}
{"url":"https://example.org/post/42","channel":"summary","summary":"当次结论和仍需核实的内容","source":"https://example.org/paper/42"}
```

channel 可选 card、detail、paper、image、demo、comment、project、summary、unavailable。图片、评论、视频需要稳定 locator，例如页码、评论 ID 或时间段。重复使用稳定摘要和版本。不同的摘要也会被当成新版本。规范化 URL 会去掉参数和片段，若原文靠参数区分对象，请另附非敏感的 locator。对多来源结论分别保留证据记录。作者标记 watch、unwatch 和岗位标记 seen、interested、applied、closed 仅用于本地记录，不会对外操作。
