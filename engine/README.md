# skysheep-engine

SkySheep 的 Python 引擎内核：Agent 循环、多协议模型接入、内置工具、权限门控、会话持久化。

## 模块地图

| 模块 | 职责 |
|---|---|
| `skysheep.messages` | 跨 Provider 归一化的消息/内容块模型 |
| `skysheep.events` | Agent 运行过程的统一事件流 |
| `skysheep.core` | Agent 核心循环（流式、工具调用、权限交互协议）、上下文压缩与原文 Spill、检查点、子代理（含 worktree 隔离）、Hooks、耗时预估（`estimate.py`）、思考强度估档（`effort.py`）、协作模板与共享运行时（`collab_templates.py` / `collab_common.py` / `member_runtime.py`）、自动化巡检/验收（`review.py` / `runs.py` / `run_ledger.py` / `watchspec.py`） |
| `skysheep.core.team` | 团队多模型协作（一至四期均已落地：用户总管 / AI 总管闭环 / 团队模板 / `team_messages` 全量落库回放 / 常驻团队 `team_resident.py` / 定时团队 / 协作页签 / worktree 隔离 `TeamIsolatedGate`）：TeamChannel 频道 / TeamTask+TeamBoard 工单板 / TeamOrchestrator 编排循环；「小会」复用 `run_roundtable`，防失控上限与权限门零放松 |
| `skysheep.core.adversarial` | 对抗：多模型对抗性审查（docs/对抗模式设计.md）——四角色流水线：发现者穷举问题（宁滥勿缺）→ 调查者逐条对抗验证（confirmed/refuted/partial）→ 建议者给修复方案 → 裁判（当前主模型）流式终审报告；不对称激励 + 阶段间上下文隔离让误报被流水线物理过滤；纯文本协作（不传工具表、不经权限门），单阶段失败隔离降级（调查失败标待定/建议失败留空/裁判失败拼兜底报告），取消保留已产出内容，角色可由同一模型承担 |
| `skysheep.models` | 模型适配层：OpenAI 兼容 / Anthropic 原生 / 能力探测 |
| `skysheep.integrations` | 与 Agent 循环解耦的外部服务薄客户端（`weather.py` 现实天气等） |
| `skysheep.retrieval` / `skysheep.docindex` / `skysheep.sources` | BM25 与混合打分；项目内文档索引（分块 + 增量失效 + 关键词/向量混合检索）；轮内来源登记簿（`[来源 N]` → assistant 消息的 `sources` 字段） |
| `skysheep.tools` | 内置工具（`tools/__init__.py` 的 `_TOOL_SPECS` 单一清单 + 装配点注入工具：文件读写/移动删除、搜索、命令、文档与文档索引检索、图片、联网、电脑与浏览器控制）+ Schema 导出；grep 按探测编码匹配（GB18030 也能搜到），`run_command` 子进程剥密钥类环境变量，画图与联网同一套 SSRF 防护（公网校验 + 连接固定 + 流式限长）|
| `skysheep.security` | Permission Gate（`gate.py` / `decision.py` / `command_rules.py` / `preview.py` / `leases.py` / `egress.py` / `trust.py` / `sandbox_win.py`）：统一纯同步 `decide()`、工具分级、白名单、确认协议（决策值过白名单，认不出来按拒绝）；命令拼接检测按实际 shell 取（Windows 的 `cmd.exe` 单引号不是引号、`%VAR%` 会展开）；工作区信任 `refresh(touched=...)` 只延续用户本次操作涉及的来源 |
| `skysheep.session` | SQLite 持久化（`store.py` 协调 + `_store_*.py` 按域拆分）：项目 / 会话 / 消息 / 白名单规则 / 演化摘要（`map_digests`）/ 团队频道消息（`team_messages`，按 `team_id` 全量回放）/ 接力 / 自动化账本，含 `messages_fts` 全文索引（索引写失败会留痕并在下次启动查漏补齐）|
| `skysheep.obs` | 结构化日志：既有文本行格式不变，尾部追加 JSON，供按会话检索轮次/工具/权限耗时 |
| `skysheep.textio` | 文本文件的编码（UTF-8 / GB18030 / BOM）与行尾符探测与安全写回；`write_text_atomic` / `write_bytes_atomic` 供引擎自有状态文件（config.toml、任务簿、mcp.json、ui.json、检查点）原子落盘 |
| `skysheep.channels` | 聊天机器人渠道：飞书 / 微信遥控端（默认关闭，允许名单为空即拒绝一切；无人值守时写与执行自动拒绝，预授权写/执行类工具会显式告警）|
| `skysheep.mcp` | MCP 客户端（stdio / Streamable HTTP，支持自定义鉴权请求头）。工具不固持会话，断线后有界自动重连（不重放失败的调用）；keeper 内握手与工具列表各带超时，导入 stdio 定义需显式确认 |
| `skysheep.skills` | SKILL.md 发现 / 开关 / 注入 / 安装 |
| `skysheep.config` | `~/.skysheep/config.toml` 配置与 Provider 预设 |
| `skysheep.cli` | 终端 REPL + `skysheep app` 桌面启动；渲染前剥终端控制序列 |
| `skysheep.server` | 桌面端服务层：FastAPI + 表驱动 WS 分发（`_dispatch_<域>.py`）+ `backend_parts/` 按域拆分 Mixin + 零构建静态前端（`static/app.js` + `app-*.js` 模块；Host 守卫防 DNS rebinding，安全响应头防点击劫持）|
| `skysheep.bgtasks` | `spawn_bg`：后台任务的强引用登记（asyncio 只持弱引用，不登记的任务可能被 GC 掉）|
| `skysheep.windowstate` | 窗口几何记忆：退出时保存大小/位置/最大化状态，启动恢复（显示器配置变化自动回退默认居中） |
| `skysheep.previewwindows` | 独立预览窗控制器：桌面壳注册窗口工厂，WS `preview.open_window` 经它开 WebView2 子窗口（浏览器模式 / 手机远端回退系统浏览器） |
| `desktop.py` | 无终端启动器（双击入口）：单实例、失败弹框、日志兜底 |

## 快速开始

```bash
uv sync
uv run skysheep config init   # 生成 ~/.skysheep/config.toml，填入 API Key
uv run skysheep chat          # 在当前目录启动
uv run skysheep app           # 桌面窗口（--browser 改用系统浏览器）
uv run pytest                 # 测试
```

## 桌面启动与打包

双击启动走 `SkySheep.pyw`（由 `.venv\Scripts\pythonw.exe` 运行，不出控制台窗口），
实际逻辑在 `desktop.py`：

- **单实例**：命名互斥体，重复双击只把已有窗口唤到前台，不会开出第二个服务端口。
  窗口缩在托盘时再双击，也能把隐藏的窗口唤回来。
- **退出选择**：点窗口 × 会弹出三选——**是** 彻底退出、**否** 缩到系统托盘
  （托盘小羊常驻：双击/左键恢复窗口，右键菜单可打开或彻底退出）、**取消** 留在当前窗口。
- **窗口定位**：启动时按主屏逻辑尺寸夹住窗口大小（不许比屏幕大）并显式传 x/y 居中、
  纵向略偏上；不指定位置时 WinForms 的 CenterScreen 在 DPI 缩放下会把窗口推向右下，
  窗口比屏幕大时则四周溢出被裁。
- **失败可见**：无控制台时异常无处可看，所以启动失败先在窗口里画出失败页（原因+日志路径），
  关窗后再弹 Windows 消息框，完整堆栈写进 `~/.skysheep/logs/desktop.log`。
- **标准流兜底**：windowed 模式下 `sys.stdout` / `sys.stderr` 可能是 `None`，
  uvicorn 与 rich 一调 `isatty()` 就崩。这里把它们指向日志文件——必须用**真实文件对象**，
  换成自定义包装器会让 pywebview 窗口静默创建失败（踩过这个坑）。
- **启动动画**：主窗口第一页就是动画页（`skysheep/bootpages.py`，纯标准库构建），
  引擎在动画可见之后才导入（`server/__init__` 懒加载是前提），就绪后 `load_url` 原地切换。

### 双击会弹出黑框终端？跑一次修复工具

**`uv` 创建的 venv 里 `Scripts\pythonw.exe` 不是真正的无终端程序**：它与同目录的
`python.exe` 是同一个文件（SHA256 相同），PE 子系统是 CONSOLE，而且硬编码拉起基础
解释器的 `python.exe`。用它双击启动，Windows 必然分配一个控制台窗口——这就是"打开
还是先跳出终端"的原因。

修法是换成 CPython 自带的 GUI 版 venv 启动器（`<base>\Lib\venv\scripts\nt\pythonw.exe`，
PE 子系统为 GUI，会以基础解释器的 `pythonw.exe` 运行）：

```bash
.venv\Scripts\python.exe tools\fix_venv_pythonw.py           # 修复 + 启动自检
.venv\Scripts\python.exe tools\fix_venv_pythonw.py --check   # 只看现状，不改文件
```

工具会实测子进程是否拿到**可见的**控制台窗口来判定成败（不是只查文件大小）。
**删掉 `.venv` 重新 `uv sync` 之后要再跑一次**；`tools\install_shortcut.py` 建快捷方式时
也会自动调用它。

在桌面创建快捷方式（用 `SHGetFolderPathW` 取真实桌面，桌面可能被重定向到别的盘）：

```bash
.venv\Scripts\python.exe tools\install_shortcut.py           # 指向源码版
.venv\Scripts\python.exe tools\install_shortcut.py --exe     # 指向打包版
```

打包成不依赖 Python 环境的独立程序：

```bash
.venv\Scripts\pyinstaller.exe --noconfirm --clean SkySheep.spec   # PyInstaller 已随 uv sync 入册
```

产物 `dist/SkySheep/SkySheep.exe`（约 62 MB，onedir）。两个要点：入口用 `desktop.py`；
前端资源靠 `sys._MEIPASS` 定位（`server/app.py` 的 `_static_dir`）。

安装包用 `tools/installer.iss`（Inno Setup 7，`ISCC.exe tools\installer.iss`）。静默部署要点：
安装器默认要求管理员权限，无人值守场景加 `/CURRENTUSER`（落到用户目录），
例如 `SkySheep-<版本>-setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER /DIR="D:\SkySheep"`；
卸载（含静默）在应用运行中会被拒绝（退出码非零），请先退出应用。
