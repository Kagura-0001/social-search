# Social Search

让 Codex、Antigravity CLI（agy）和 Claude Code 共用一份 X / 小红书调研技能。模型自己决定查什么、读哪些细节、如何核实。Python 工具负责候选合并、增量判断、原文证据和跨会话记忆。没有常驻进程，不安装浏览器和大模型。

## 新电脑安装

支持 macOS、Linux 和 WSL 内的 Agent，需 Python 3.9+ 与符号链接。以下三种方式任选其一。公开仓库可直接用 Git 克隆，无需登录 GitHub。

**从 GitHub 安装**

```sh
git clone https://github.com/Kagura-0001/social-search.git "$HOME/Developer/social-search"
cd "$HOME/Developer/social-search"
python3 install.py
python3 install.py doctor
```

**离线 Git 包**

```sh
git clone "$HOME/Downloads/social-search.bundle" "$HOME/Developer/social-search"
cd "$HOME/Developer/social-search"
python3 install.py
python3 install.py doctor
```

**ZIP 包**

解压并把 social-search 文件夹放在长期保留的位置。进入该目录运行 `python3 install.py` 和 `python3 install.py doctor`。安装器建立符号链接，安装后不要删除源目录。ZIP 不含 Git 历史。

安装器会在写入前检查冲突。可用 `python3 install.py --dry-run` 预览，或 `python3 install.py --agents codex claude` 指定目标。若有同名技能，请先确认其来源和内容。安装器不会替换他人的文件。各工具使用默认的个人路径。

| 使用方 | 入口 | 新会话中的尝试方式 |
|---|---|---|
| [Codex](https://learn.chatgpt.com/docs/build-skills) | ~/.agents/skills/social-search | `$social-search 调研实时 CUA，只看新证据` |
| [Antigravity](https://antigravity.google/docs/skills/) | ~/.gemini/config/skills/social-search | 在 /skills 检查，或说“用 social-search 继续调研” |
| [Claude Code](https://code.claude.com/docs/en/skills) | ~/.claude/skills/social-search | `/social-search 继续上次的调研` |
| 命令行 | ~/.local/bin/social-search | `~/.local/bin/social-search topics` |

Codex 的共享目录也可能被 agy 读取。两个入口指向相同文件。若使用自定义技能目录或云端沙箱，需确保当前 Agent 实际可读到本地目录。安装后开启新会话。安装器不改 shell 配置，若 PATH 中没有 ~/.local/bin，使用上表的完整命令。

## 直接交给新电脑上的 Agent

> 请从 https://github.com/Kagura-0001/social-search 克隆并安装 social-search 到本机的 Codex、agy 和 Claude Code。先检查 install.py 再运行 python3 install.py 和 python3 install.py doctor。不要重写已有技能或上传数据库。随后只读检查 social-search topics，告诉我哪些搜索工具和浏览器能力当前可用。

第一次可以对 Codex 说“用 social-search 调研 CUA，把证据和总结存入主题 cua，告诉我最新 checkpoint”。接着对 Claude Code 或 agy 说“用 social-search 读取主题 cua，继续上次调研，只汇报新增与变化”。相同系统用户、相同主题和相同数据库路径即可跨工具接力。此前的普通聊天不会自动进入记忆库。

## 搜索工具和权限

本项目提供调研流程与本机整理工具。实时取数依赖当前 Agent 的浏览器或已有客户端。换机后分别在浏览器正常登录 X、小红书，按实际需要配置可用的浏览器连接。已有 [x-search](https://github.com/Kagura-0001/twscrape) 或 [redbook](https://github.com/Kagura-0001/redbook) 时可以直接复用，无需为使用本项目单独安装。cua-driver 也是可选项。Codex 原生 CUA 的能力与权限不会自动传给其他 Agent。

doctor 检查本地路径、链接和可选搜索客户端的帮助命令，不发起平台搜索，不验证在线登录。如果浏览器与 CLI 都不可用，仍能本地读写记录、整理用户给的材料。详细格式和示例见 [本地工具手册](skills/social-search/references/local.md)。

## agy 的可选本地工具

如果希望 agy 直接读写研究记忆，尤其是在无交互模式下，安装技能后可额外注册这个标准输入输出接口。先确认没有同名的其他服务。它和 CLI 使用同一个库，按 Agent 会话启动，无监听端口。仅对你愿意共享当前用户本地调研记录的客户端配置。

```sh
agy mcp add social_search "$HOME/.local/bin/social-search" mcp
```

新会话可调用 list_topics、read_changes 和 save_evidence。接口仅支持列主题、按主题分页读和新增单条证据，不能指定任意数据库路径、执行 shell 或访问网站。工具仍遵循客户端权限。无交互模式若需要放行，按实际任务选择本次会话所需的工具。不要全局关闭确认。移除此可选注册用 `agy mcp remove social_search`，请在卸载 CLI 前执行。

## 记忆迁移

默认数据库 `~/.local/share/social-search/memory.sqlite3` 在第一次写入时创建，位于仓库之外。自定义位置可设 SOCIAL_SEARCH_DB 为绝对路径。三种工具的环境变量需一致。大多数情况下保持默认即可。

旧电脑执行以下命令，然后通过私有方式传送快照。它是明文 SQLite 文件，可能含你的个人笔记。请勿提交到 Git 或复制浏览器配置、Cookie 和密钥。

```sh
~/.local/bin/social-search backup "$HOME/Downloads/social-memory.sqlite3"
```

新电脑完成安装后、首次写入前执行以下命令。

```sh
~/.local/bin/social-search restore "$HOME/Downloads/social-memory.sqlite3"
~/.local/bin/social-search topics
```

备份和恢复都会检查完整性并拒绝覆盖已有文件。若目标库已有内容，可用 `SOCIAL_SEARCH_DB="$HOME/.local/share/social-search/imported.sqlite3" ~/.local/bin/social-search restore "$HOME/Downloads/social-memory.sqlite3"` 导入独立新库再查看。没有自动合并和跨机实时同步。两台机器不要同时写同一块云盘中的活动数据库。

## 更新与卸载

在 GitHub 克隆目录内执行 `git pull --ff-only`，三个客户端的技能链接会指向更新后的同一份代码。如安装路径有变，在原目录执行 `python3 install.py uninstall` 再移动和重装。卸载只移除指向本仓库的链接，保留数据。只想检查离线功能可运行 `python3 -B -m unittest discover -s tests -v`。测试使用模拟主目录，不依赖社交平台账号。

## 共享记忆验收

让一个 Agent 在 `handoff-test` 主题写入一段新生成的公开测试文字，另外两个读取并复述，随后用原 Agent 检查新记录。不要将答案写在读取端的提示中。可通过 `~/.local/bin/social-search memory --topic handoff-test changes` 逐条核对。联通测试使用虚构数据即可，无需调用 X 或小红书账号。跨电脑转移只需要上面的记忆快照。

Agent 可以在各自权限内使用浏览器。若这台机器没有可用的站内访问方式，本项目仍然可以整理已有材料。安装不会改变系统代理、浏览器安全选项或授权。
