"""前端静态资源接线：评审修复（错误陷阱移除 / 流式贴底跟随 / 任务面板轮询快照 /
vendor 库失败可重试 / diff 与补零去重 / 流式增量渲染 / 历史窗口化）。

前端零构建、无 JS 运行时测试，沿用本套件既有惯例（test_settings_extras 等）：
锁「源码里接线存在、误回归的写法不存在」这一层。语法完整性由 node --check /
人工冒烟保证，这里不重复。
"""

from __future__ import annotations

from pathlib import Path

from conftest import read_app_bundle

# 用例可能从任意 cwd 启动（仓库根 / engine/），静态资源一律按本文件定位成
# 绝对路径；与 server/app.py:299 及 test_settings_extras.py 的写法同源。
ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "src" / "skysheep" / "server" / "static"


def read_static(name: str) -> str:
    return (STATIC_DIR / name).read_text(encoding="utf-8")


# ---------- 评审 F3：调试错误陷阱（__errdump 红屏浮层）不在线上代码里 ----------

def test_err_trap_removed():
    js = read_app_bundle()
    assert "__errdump" not in js, "调试红屏浮层（__errdump）又被加回来了"
    assert "ERR_TRAP" not in js


# ---------- 评审 F23：流式输出不再无条件拽底 + 「回到底部」浮标 ----------

def test_stream_scroll_follows_bottom_only():
    js = read_app_bundle()
    # scrollLog 尊重贴底跟随标记（上翻回看时不抢滚动位置）
    assert "function logNearBottom" in js
    assert "_followBottom === false" in js
    # 每条聊天流创建时挂默认跟随与 scroll 记账
    assert "logEl._followBottom = true" in js
    assert "logEl.addEventListener(\"scroll\"" in js
    # 用户主动发送强制回底；浮标在 index.html / app.css 成套出现
    assert "document.getElementById(\"jump-bottom\").onclick" in js
    # 浮标显隐必须同步切 .hidden 类：html 初始态带 class="hidden"（!important），
    # 光切 hidden 属性压不住它，浮标会永远显示不出来（死 UI）
    assert "classList.toggle(\"hidden\", !show)" in js
    html = read_static("index.html")
    assert 'id="jump-bottom"' in html
    css = read_static("app.css")
    assert "#jump-bottom" in css


# ---------- 评审 F24：任务面板 3s 轮询按快照跳过无变化重绘 ----------

def test_tasks_poll_snapshot_guard():
    js = read_app_bundle()
    assert "loadTasks._snap" in js, "任务面板轮询缺少序列化快照对比"
    # 失实的「关闭即停」注释不复存在（定时器常驻，靠可见性跳过 + 快照跳过重绘）
    assert "关闭即停" not in js
    # 切项目后快照失效，下一轮强制重绘
    i = js.index("function resetProjectPanels()")
    body = js[i:js.index("\n}\n", i)]
    assert "loadTasks._snap = null" in body


# ---------- 评审 F30：流式渲染增量化（定稿前缀只渲染一次） ----------

def test_stream_render_is_incremental():
    js = read_app_bundle()
    assert "function streamSealCut" in js, "缺少定稿切点计算（空行 + 围栏配对）"
    assert "function initStreamBody" in js
    assert "function renderStreamPart" in js
    # 旧的全量重渲 + 光标拼进 HTML 的写法不得回归（O(n²) 来源）
    assert 'renderMarkdown(t.streamingText) + "<p>▍</p>"' not in js
    # 定稿（finishAssistant）仍是整文精确渲染，光标随 innerHTML 一起移除
    assert "t._streamBody = null" in js
    # 思考块同模式
    assert "t._thinkBody" in js


# ---------- 评审 F42：vendor 库一次加载失败后仍可重试 ----------

def test_loadlib_failure_not_cached_forever():
    js = read_app_bundle()
    assert "delete _libLoads[name]" in js, \
        "loadLib 失败必须清缓存，否则 mermaid/高亮/终端/二维码 刷新前永久不可用"


# ---------- 评审 F43：diff 行分类与两位补零去重；三表单共用骨架 ----------

def test_diff_and_pad2_deduplicated():
    js = read_app_bundle()
    # 补零实现全局只有 pad2 一处；diff 行分类只有 renderDiffText 一处
    assert js.count("padStart(2") == 1
    assert js.count('startsWith("+++")') == 1
    assert "function pad2" in js
    tools = read_static("app-tools.js")
    assert "async function renderProviderCfg" in tools
    for fn in ("renderWebsearchCfg", "renderImagegenCfg", "renderSpeechCfg"):
        assert fn in tools
        # 三个表单都改为走共用骨架
        i = tools.index(f"async function {fn}")
        seg = tools[i:tools.index("\n}\n", i)]
        assert "renderProviderCfg({" in seg, f"{fn} 未复用 renderProviderCfg"
    # 顺带锁死抽取时修掉的潜伏 bug：表单里从不存在 [data-f="provider"] 控件，
    # 保存必须回传 get 到的当前 provider（后端收到空串会把档位重置回 auto）
    assert "querySelector('[data-f=\"provider\"]')" not in tools
    assert "provider: d.provider" in tools


# ---------- 评审 F49：历史窗口化（保留首段同步画） ----------

def test_history_windowing_keeps_first_sync_paint():
    js = read_app_bundle()
    # 服务端窗口化（2026-10）：切会话只收尾部窗口，「加载更早」经 WS
    # messages.earlier 翻页——窗口起点取服务端 messages_offset，不再本地推
    assert "HISTORY_SYNC_LIMIT" in js and "HISTORY_CHUNK" in js
    assert '"messages.earlier"' in js and "messages_offset" in js
    assert "加载更早的消息" in js and "function loadEarlierHistory" in js
    # 首段同步画约束：renderHistory 必须在返回前同步画出至少一个节点，
    # 切会话立刻有内容（不会先闪一帧空白）——这条约束不许被窗口化冲掉
    assert "先同步画头一段" in js
    assert "paintHistorySlice(tab, view, 0, first)" in js
    # 「加载更早」必须顶部插入：addUser/addAssistantDone 一律 appendChild 到流末尾，
    # 补画后要把新节点搬回按钮之后、原内容之前，否则更早的消息倒序画在新消息下面
    assert "const firstOld = moreBtn ? moreBtn.nextSibling : log.firstElementChild" in js
    assert "log.insertBefore(node, firstOld)" in js
    # 翻页防抖：在途请求复用同一个 Promise，重复点击不重复发
    assert "tab._historyLoading" in js and "tab._historyWait" in js
    css = read_static("app.css")
    assert ".history-more" in css


# ---------- 对抗审查 11：链接规则回溯护栏（廉价预检 + 长度界 + 超长降级） ----------

def test_markdown_link_rule_anti_backtracking():
    r"""旧写法 [^\]]+ 对大量未闭合 `[` 平方级回溯（Node 实测 200KB 病态文单次
    全量渲染 30 秒以上，流式期间每 80ms tick 重放一遍），必须加护栏。"""
    js = read_app_bundle()
    i = js.index("function renderMarkdown(")
    seg = js[i:i + 4600]
    # 旧的无界写法必须消失（平方级回溯的根源）
    assert r"\[([^\]]+)\]\((https?:[^)]+)\)" not in js
    # 长度界：链接文本 ≤500、URL ≤2000，单个候选位置的最坏回溯封顶（线性化）
    assert r"\[([^\]]{1,500})\]\((https?:[^)]{1,2000})\)" in seg
    # 廉价预检：文本里连 `](` 都没有时整条规则直接跳过（indexOf 线性）
    assert 'text.includes("](")' in seg
    # 超长降级：>MD_PLAIN_LIMIT 走「先 escapeHtml 再换行」的纯文本渲染
    assert "MD_PLAIN_LIMIT" in seg
    assert r'escapeHtml(src).replace(/\n/g, "<br>")' in seg
    # 转义顺序锚定（硬约束）：仍是先 escapeHtml 存进 text，之后才做结构替换；
    # 预检/替换都必须排在 escapeHtml 之后
    assert 'let text = escapeHtml(src || "")' in seg
    assert seg.index('let text = escapeHtml(src || "")') < seg.index('text.includes("](")')
    # 外链安全属性不得随护栏丢失
    assert 'rel="noopener noreferrer"' in seg and 'target="_blank"' in seg


# ---------- 对抗审查 12：MCP 导入确认框摆出 env（字段契约：env 键值字符串对象） ----------

def test_mcp_import_confirm_shows_env():
    r"""stdio 服务的环境变量可改变目标程序运行时行为（NODE_OPTIONS 等），
    确认框必须逐键可见；没有 env 时输出与原来完全一致。"""
    js = read_app_bundle()
    # 锚定到 MCP 导入确认块（app.js 里 needs_confirm 有多处，别抓错）
    i = js.rindex("if (r.needs_confirm)", 0, js.index("以下 MCP 服务会在连接时执行本机命令"))
    seg = js[i:i + 1800]
    # 字段契约：env 由后端 pending_stdio_commands 下发（键 → 字符串值的对象）
    assert "d.env" in seg
    assert "环境变量：" in seg
    # 值超长只截断「展示」，确认导入的仍是完整值
    assert "已截断" in seg
    # 命令与参数的原有拼装不得变（无 env 时界面不变）
    assert '[d.command, ...(d.args || [])].join(" ")' in seg


# ---------- 对抗审查 13：下载完成提示区分「已校验/未校验」（字段契约：verified） ----------

def test_install_update_notice_reports_sha_verification():
    """install_update 响应带 verified 布尔（是否成功核对 .sha256 附件），
    前端必须展示；只有明确 true 才算核对过——false 或旧后端缺字段一律按
    「未核对」处理。"""
    js = read_app_bundle()
    i = js.index('request("app.install_update")')
    seg = js[i:i + 1600]
    # 严格相等才放行「已核对」：undefined/false 都落到警告分支
    assert "r.verified === true" in seg
    assert "未能核对安装包校验值" in seg


# ---------- 下载进度：update_progress → 关于页状态行 ----------

def test_update_progress_event_wired_to_about_page():
    """后端推 update_progress（done/total/speed），handleEvent 必须转给关于页的
    进度渲染；没有这条接线，设置页只会一直显示「正在下载更新包…」，用户分不清
    是慢还是卡死。"""
    js = read_app_bundle()
    i = js.index('if (kind === "update_progress")')
    seg = js[i:i + 220]
    assert "updOnProgress" in seg
    # 进度渲染在 app-about.js：百分比 / 速率 / 预计剩余三件都要有
    j = js.index("function updOnProgress(ev)")
    prog = js[j:j + 900]
    assert "retentionBytes" in prog
    assert "/s" in prog
    assert "分钟" in prog


# ---------- 更新可信度：渠道切换接线 + 更新失败/成功现场展示 ----------

def test_update_channel_switch_wired_to_prefs():
    """关于页的渠道下拉必须落到 ui 偏好 update_channel（后端 STRING_PREFS 白名单），
    切换后立即重查一次（新渠道不等下次启动生效）。"""
    js = read_app_bundle()
    assert 'update_channel: updateChannelSel.value' in js
    i = js.index('const updateChannelSel = document.getElementById("update-channel")')
    seg = js[i:i + 900]
    assert 'saveUiPrefs({ update_channel: updateChannelSel.value })' in seg
    assert 'btn-check-update' in seg, "切渠道后要触发立即重查"


def test_update_failure_scene_rendered_with_dismiss():
    """boot 快照带 update_failure 时，关于页要亮出现场（目标版本 / 备份目录 /
    日志指引）并提供「知道了」确认（调 app.dismiss_update_failure）；
    update_success 则一次性展示「更新完成」。"""
    js = read_app_bundle()
    assert "snap.update_failure" in js
    assert "snap.update_success" in js
    i = js.index("function renderUpdatePanel(")
    seg = js[i:i + 3600]
    assert "上次更新未完成" in seg
    assert 'request("app.dismiss_update_failure")' in seg
    assert "logs/update-setup.log" in seg
    assert "上次更新完成" in seg


# ---------- 辅助对话模型面板：与主模型菜单同款的页签（默认/自定义）+ 管理入口 ----------

def test_aux_model_menu_tabbed_like_main_menu():
    """辅助对话的模型面板升级为主模型菜单同款：页签切换（默认/自定义）、
    自定义页签空态指引、「⚙ 管理模型服务…」底栏；旧的分组小标题写法下线。"""
    js = read_app_bundle()
    i = js.index("function buildAuxMenu(")
    seg = js[i:js.index("async function pickAuxModel")]
    # 页签状态与主菜单同口径的分段控件
    assert 'let auxMenuTab = "preset"' in js
    assert 'tab: "preset", label: "默认"' in seg
    assert 'tab: "custom", label: "自定义"' in seg
    assert "seg-row seg-mini mm-seg" in seg
    # 自定义页签空态指到管理入口；管理入口进 设置·模型服务
    assert "还没有自定义服务" in seg
    assert "管理模型服务" in seg
    assert 'openSettings("providers")' in seg
    # 旧的分组小标题（aux-mm-head）不再使用
    assert "aux-mm-head" not in js


# ---------- 模型菜单限高滚动：主菜单与辅助面板的行列表包进 .mm-list ----------

def test_model_menus_rows_scrollable():
    """模型菜单的行列表都包进固定高度滚动容器：辅助面板沿用 .mm-list；
    主菜单改为服务列（.mm-services）+ 模型弹层（.mm-models）各自滚动，
    底部的「管理模型服务」入口固定在两列之外、不随列表滚走。"""
    js = read_app_bundle()
    assert js.count('className = "mm-list"') == 1, "辅助面板仍用 .mm-list 滚动容器"
    assert 'className = "mm-services"' in js, "主菜单服务列要自成滚动容器"
    assert 'className = "mm-models"' in js, "主菜单模型弹层要自成滚动容器"
    css = read_static("app.css")
    i = css.index(".model-menu .mm-list")
    seg = css[i:i + 200]
    assert "height: min(" in seg and "overflow-y: auto" in seg
    svc_seg = css[css.index("#model-menu .mm-services"):][:260]
    assert "max-height: min(" in svc_seg and "overflow-y: auto" in svc_seg
    mdl_seg = css[css.index("#model-menu .mm-models {"):][:360]
    assert "max-height: min(" in mdl_seg and "overflow-y: auto" in mdl_seg


# ---------- 模型菜单行样式统一：logo + 名称 + 厂家徽章右贴 ----------

def test_model_menu_rows_logo_and_right_badge():
    """主菜单改为「服务列 + 模型弹层」两级：服务行带头像（providerAvatar(g.name)）
    与名字；厂家徽章随服务名上移到服务列，模型行不再重复；★ 新会话默认标记
    仍缀在模型行末尾。"""
    js = read_app_bundle()
    i = js.index("async function openModelMenu")
    seg = js[i:js.index("modelChip.style.cursor")]
    assert "providerAvatar(g.name)" in seg, "服务行应带服务头像"
    assert "mm-svc-name" in seg, "服务行要有名字列"
    assert "mm-def" in seg, "★ 新会话默认标记仍在模型行"
    assert "mm-prov" not in seg, "厂家徽章已上移到服务列，模型行不再重复"
    css = read_static("app.css")
    item_seg = css[css.index("#model-menu .mm-svc {"):]
    assert "width: 100%" in item_seg[:140], "服务行须占满菜单宽，名字才能撑满"


# ---------- 定时任务终态推送：cronModal 的「完成后推送到聊天渠道」开关接线 ----------

def test_cron_modal_channel_notify_toggle():
    """创建/编辑定时任务的弹窗要有推送开关：默认关（防打扰）、勾选值随
    cron.add / cron.update 的 params 回传（notify_channel）。"""
    js = read_app_bundle()
    assert 'id="cron-notify"' in js, "cronModal 缺少推送开关控件"
    assert "完成后推送到聊天渠道" in js, "开关文案缺失"
    # 默认对象显式 false：新建任务默认不推送（防打扰）
    assert "notify_channel: false" in js
    # 勾选态跟随已有任务：t.notify_channel 为真才 checked
    assert "t.notify_channel ? \" checked\"" in js
    # 保存回调把勾选值回传后端
    assert "notify_channel: box.querySelector(\"#cron-notify\").checked" in js
    css = read_static("app.css")
    assert ".cron-fields label.cron-notify" in css, "开关行样式缺失"


# ---------- 定时任务产线级模型：任务弹窗的「模型（可选）」选择 ----------

def test_cron_modal_line_model_selector():
    """定时任务可以单独指定模型服务 / 模型（默认跟随全局）。

    保存时两个字段始终回传（update 是全量覆盖语义）；团队任务的模型由
    团队模板决定，前端隐藏这一项、后端也会拒绝。
    """
    js = read_app_bundle()
    for needle in ('id="cron-model-wrap"', 'id="cron-provider"', 'id="cron-model"',
                   'request("config.providers")', "跟随全局", "服务默认（",
                   "syncModelOptions", "provider_name: \"\", model: \"\""):
        assert needle in js, f"模型选择缺少 {needle}"
    # 跟踪已有任务：选中的服务 / 模型随 t 回填；团队形态整块隐藏
    assert 't.provider_name === name ? " selected"' in js
    assert 'classList.toggle("hidden", mode === "team")' in js
    # 保存回传（团队任务强制空，后端同样拒绝非空）
    assert "params.provider_name = mode === \"team\" ? \"\" : (providerSel.value || \"\")" in js
    assert "团队任务的模型由团队模板决定" in js


def test_cron_modal_review_toggle():
    """验收工位：默认关、按线开启；团队形态隐藏，保存回传 review。"""
    js = read_app_bundle()
    for needle in ('id="cron-review-wrap"', 'id="cron-review"',
                   "跑完后让验收模型判一次", "params.review = mode === \"team\"",
                   "验收不联网、单轮完成"):
        assert needle in js, f"验收开关缺少 {needle}"
    assert "review: false" in js, "新建任务默认不做验收"
    assert "t.review ? \" checked\"" in js


# ---------- Mods：存草稿入口（「让 Agent 创建 Mod」闭环的前端半边） ----------

def test_mod_save_draft_entry_wired():
    """Mods 设置页要有「存为草稿」入口：按钮接线 mods.save_draft（Agent 没有这个
    工具面，粘贴保存由人完成）；提示语不得再引导「让它保存为草稿」。"""
    js = read_app_bundle()
    assert 'getElementById("btn-mod-save-draft").onclick' in js, "缺「存为草稿」按钮接线"
    assert 'request("mods.save_draft"' in js, "存草稿弹窗必须走 mods.save_draft"
    html = read_static("index.html")
    assert 'id="btn-mod-save-draft"' in html, "设置页缺「存为草稿」按钮"
    # 误导性口径（Agent 能自己存草稿）不许回归
    assert "让它保存为草稿" not in js
    assert "Agent 保存为草稿后" not in html


def test_mods_status_bar_not_cleared_by_render():
    """Mods 确认条不许被 renderModsCfg 收尾清空（源码契约）。

    本页操作（行内启停/删除/一键安装/总开关/确认安装）都是「先 modsStatus(提示)
    再 renderModsCfg()」：渲染尾部一旦 modsStatus("") 清状态条，刚显示的
    成功/失败提示就被压成两次本地往返的残影——autoHideStatus 的 6 秒驻留与
    「错误保留到下一次操作」全被架空（截图验收实测确认条不可见）。此后若要在
    渲染路径清状态条，必须先解决与操作提示的覆盖关系，不许直接加回。
    """
    js = read_app_bundle()
    assert 'modsStatus("")' not in js, "renderModsCfg 尾部清状态条会冲掉操作确认提示"


# ---------- 跨文件顶层声明重名扫描（普通 script 共享全局词法作用域） ----------

# 手写前端拆为多个普通 script 后，跨文件顶层名必须全局唯一：
#   - 同名 let/const 在拼接后直接 SyntaxError（node --check 整包可抓，
#     但 pytest 里没有 node，所以这里一并扫描）；
#   - 同名 function 是**后加载者静默覆盖**（拼接级无错）——loadRunCenter 曾在
#     app-schedule.js（自动化页「今日运行」卡片版）与 app.js（设置·运行中心页版）
#     各有一份，app.js 后加载把卡片版顶掉，「今日运行」卡片从此不渲染。
# 扫描只认第 0 列开始的声明行：模板串内部与块注释里的伪声明必然带缩进，天然排除。
# 本清单以 index.html 的 script 标签为单一事实来源，新增分区文件自动并入。

def _bundle_js_files() -> list[str]:
    import re
    html = read_static("index.html")
    return re.findall(r'src="/static/(app[^"]*\.js)"', html)


def _top_level_decls(src: str) -> list[str]:
    import re
    decl = re.compile(
        r'^(?:async\s+)?function\s+([\w$]+)|^(?:let|const|var)\s+([\w$]+)|^class\s+([\w$]+)')
    out: list[str] = []
    for line in src.splitlines():
        m = decl.match(line)
        if m:
            out.append(m.group(1) or m.group(2) or m.group(3))
    return out


def test_no_cross_file_top_level_name_collisions():
    """手写前端各文件（app.js + app-*.js）的顶层声明不得跨文件重名。

    重名 function 会被后加载文件静默覆盖，本用例就是为它兜底（见上方注释的
    loadRunCenter 实例）。发现重名时不要再加一份——把其中一个改名或合并。
    """
    seen: dict[str, str] = {}
    dups: list[str] = []
    for name in _bundle_js_files():
        path = STATIC_DIR / name
        if not path.is_file():
            continue
        for decl_name in _top_level_decls(path.read_text(encoding="utf-8")):
            prev = seen.get(decl_name)
            if prev is not None and prev != name:
                dups.append(f"{decl_name}（{prev} 与 {name}）")
            else:
                seen[decl_name] = name
    assert not dups, (
        "跨文件顶层重名（后加载者会静默覆盖前者，且让行内跳转/调试指错文件）：\n  "
        + "\n  ".join(sorted(dups)))


# ---------- 协作卡片拆分（路线图第 2 批）：app-cards.js 搬家名单 + app.js 顶层干净 ----------

# 第 2 批搬家名单（2026-11-22 区域扫描机械产出，逐字抄入）：圆桌 rt* 簇 13 +
# 对抗 adv* 簇 26 + 团队 tc* 簇 53 = 92 个顶层符号，自 app.js 卡片区段保序迁入
# app-cards.js。共享助手 fmtTokens 例外留驻 app.js（任务页签与工厂视图共用）；
# 另有 1 条 window resize 接线语句随簇迁移——它是语句不是符号，不入本清单。
# 第 3 批协作发起区（setWorkMode/showCoopMenu/build*SettingsInto…）续搬后在本清单增补。
APP_CARDS_MOVERS = (
    # 圆桌卡簇（rt）
    "addRtBadge", "quoteRoundtableDraft", "buildRtCardShell", "buildRtMemberCard",
    "RT_DRAFT_CLAMP_PX", "rtSyncClamp", "rtToggleDraft", "rtClampResizeTimer",
    "beginRoundtable", "setMemberRound", "rtMemberDelta", "rtMemberFinished",
    "buildRtReplayCard",
    # 对抗卡簇（adv）
    "ADV_PHASES", "ADV_SEVERITY_LABEL", "ADV_VERDICT_LABEL", "ADV_VERDICT_FILTERS",
    "ADV_SEVERITY_FILTERS", "advRoleLabel", "advRolesTitle", "advFindingRow",
    "advBuildFlow", "advBuildToolbar", "advRowCounts", "advUpdateStats", "advApplyFilter",
    "advToggleFold", "beginAdversarial", "advSetPhase", "advAddFinding", "advApplyVerdict",
    "advExportActions", "advRenderCompare", "rtToTeamActions", "advAttachTransfer",
    "advTransferActions", "advFinished", "buildAdvReplayCard", "addAdvBadge",
    # 团队卡簇（tc）
    "tcAvatar", "tcEl", "TEAM_TASK_COLUMNS", "tcColumnKey", "tcCanTransition",
    "tcBuildKanban", "tcBuildViewTabs", "tcSetView", "tcMarkChannelNew",
    "tcSyncChannelCount", "tcSyncBoardCounts", "tcSyncAttendance", "buildTeamCard",
    "buildTaskForm", "TEAM_TASK_OPS", "buildTaskRow", "tcTaskTransition",
    "tcTaskUpdateRequest", "tcUpsertTask", "tcRenderTasks", "tcMemberTokens",
    "tcUpdateRoster", "tcSyncTakeover", "tcSaveTemplateModal", "tcContinueTeam",
    "tcSetSub", "tcSetStatus", "tcClearIdle", "tcProbeResidentClear", "tcFinish",
    "buildMsgRow", "tcIsHuddleNote", "tcUpsertMsg", "tcOpenStreamRow", "updateTeamCard",
    "lastTeamCard", "teamCardFor", "beginTeam", "tcDirectorOfEvent", "teamMemberDelta",
    "teamMsgFinal", "teamTaskUpdated", "teamFinished", "refreshTeamState",
    "applyTeamSnapshot", "applyTeamMeta", "buildTeamReplayCard", "tcDirectorOfSnapshot",
    "teamLogCache", "TEAM_LOG_CACHE_MAX", "tcFetchFullLog", "tcApplyLogRows", "addTeamBadge",
)
assert len(APP_CARDS_MOVERS) == len(set(APP_CARDS_MOVERS)) == 92


def test_app_cards_movers_and_appjs_top_level_clean():
    """协作卡片拆分（路线图第 2 批）的三条常驻不变量。

    ① 搬家名单落位：APP_CARDS_MOVERS 每个符号在拼接 bundle 里恰好声明一次、
       且声明文件是 app-cards.js——「搬丢」（调用点 ReferenceError 白屏）与
       「搬错文件 / 抄写夹带」（重名静默覆盖）从此是常驻红灯；
    ② 共享助手 fmtTokens 仍声明在 app.js：它被任务页签 loadTasks / openTaskDetail
       与 app-factory*.js 共用，被「顺手整理」搬走即埋事件期 ReferenceError；
    ③ app.js 顶层语句块（含回调体）零 APP_CARDS_MOVERS 引用：卡片函数对 app.js
       只有事件期引用（typeof 守卫抽检的机械化）。谁想在 app.js 顶层引用卡片
       函数，必须把接线挪进 app-cards.js，或经评审有意识地改本断言——不开静默豁免。
    """
    decls_by_file = {}
    for name in _bundle_js_files():
        path = STATIC_DIR / name
        if path.is_file():
            decls_by_file[name] = _top_level_decls(path.read_text(encoding="utf-8"))
    problems = []
    for sym in APP_CARDS_MOVERS:
        where = [f for f, decls in decls_by_file.items() if sym in decls]
        if not where:
            problems.append(f"{sym}：bundle 里找不到声明（搬家时丢符号）")
        elif where != ["app-cards.js"]:
            problems.append(f"{sym}：声明在 {where}，应恰好在 app-cards.js 一次")
    assert not problems, "app-cards.js 搬家名单落位不符：\n  " + "\n  ".join(problems)
    assert "fmtTokens" in decls_by_file.get("app.js", []), (
        "共享助手 fmtTokens 必须留在 app.js（任务页签与 app-factory*.js 也用），不许搬走")

    # ③ col-0 顶层语句块扫描：块 = col-0 起始行到下一个 col-0 行；跳过声明块、
    #    纯 `}` 收尾块与注释块（// 与 /* */），其余为顶层语句块（含回调体）
    import re

    lines = read_static("app.js").splitlines()
    blocks: list[list[str]] = []
    cur: list[str] = []
    for line in lines:
        if line[:1] not in ("", " ", "\t"):  # col-0 起始 → 开新块
            if cur:
                blocks.append(cur)
            cur = [line]
        else:
            cur.append(line)
    if cur:
        blocks.append(cur)
    decl_re = re.compile(r"^(?:async\s+)?function\b|^(?:let|const|var|class)\b")
    offenders = []
    for block in blocks:
        first = block[0]
        if not first.strip() or decl_re.match(first):
            continue
        if all((not ln.strip()) or ln.lstrip().startswith(("//", "/*", "*"))
               for ln in block):
            continue  # 注释块
        text = "\n".join(block)
        for sym in APP_CARDS_MOVERS:
            if re.search(r"\b" + re.escape(sym) + r"\b", text):
                offenders.append(f"引用 {sym}：{first.strip()[:60]}")
    assert not offenders, (
        "app.js 顶层语句块引用了已拆至 app-cards.js 的符号"
        "（加载期 ReferenceError 白屏；把接线挪进 app-cards.js，"
        "或经评审后改本断言）：\n  " + "\n  ".join(offenders))


# ---------- 聊天渲染拆分（路线图第 3 批）：app-chat.js 搬家名单 + 顶层自包含 ----------

# 第 3 批搬家名单（2026-11-22 区域扫描机械产出，逐字抄入）：聊天渲染板 34 个 +
# 流式渲染板 8 个 = 42 个顶层符号，自 app.js 两区段保序迁入 app-chat.js。
# app-chat.js 先于 app.js 加载（before_app，见 test_frontend_modules_keep_required_load_order）：
# app.js 顶层值引用 chatBox（scroll 监听接线）、并经启动调用 updateCoopHint 读
# activeTab——let/const 的 TDZ 让 typeof 守卫无效，先载是唯一干净解。
# globalProviderName 一行另有 globalModelName / globalSupportsVision 两个同句名字
# （_top_level_decls 只捕行首名），整行由下方用例的行级断言钉住；
# 侧栏批（app-sidebar.js）续搬后在旁新增平行名单。
APP_CHAT_MOVERS = (
    # 聊天渲染板（会话标签/贴底跟随/minimap 挂点/输入区会话记忆/标签激活）
    "chatBox", "chatTabs", "activeTab", "routeTab", "sessionMeta", "newTabObj",
    "tabFor", "curTab", "curLog", "dropEmptyHint", "FOLLOW_BOTTOM_SLOP",
    "JUMP_BOTTOM_GAP", "logNearBottom", "logDistanceFromBottom", "curLogEl",
    "updateJumpBottom", "scrollLog", "followLogBottom", "withTab", "renderTabs",
    "persistSessionTabs", "mainMinimap", "attachTabLog", "composerBySid",
    "globalProviderName", "composerState", "saveComposerState",
    "restoreComposerState", "migrateComposerSid", "refreshActiveSessionBadges",
    "activateTab", "openTabForSession", "isBlankTab", "loadTabHistory",
    # 流式渲染板（用户气泡/流式气泡/定稿切块/字符渐显/轮末定格）
    "addUser", "beginAssistant", "streamSealCut", "animateStreamChars",
    "renderStreamPart", "initStreamBody", "appendStream", "finishAssistant",
)
assert len(APP_CHAT_MOVERS) == len(set(APP_CHAT_MOVERS)) == 42


def test_app_chat_movers_and_appchat_toplevel_clean():
    """聊天渲染拆分（路线图第 3 批）的两条常驻不变量（镜像第 2 批 ①③）。

    ① 搬家名单落位：APP_CHAT_MOVERS 每个符号在拼接 bundle 里恰好声明一次、
       且声明文件是 app-chat.js——「搬丢 / 搬错文件 / 抄写夹带」常驻红灯；
    ② app-chat.js 顶层语句块只能引用「本文件声明 ∪ 加载顺序在本文件之前的
       文件声明」（2026-11-22 复核建议，替换首版「零 app.js 独有」的弱口径）：
       本文件先于 app.js 加载，顶层引用任何后载文件的绑定 = 必炸
       （TDZ / ReferenceError 白屏）——后载符号（app.js / app-cards.js /
       app-teamroom.js / …）一并拦下，同时盖住 app-minimap.js 相对顺序与
       后载文件两个盲区。谁要在 app-chat.js 顶层引用后载符号，必须经评审
       有意识地改本断言——不开静默豁免。
    """
    import re

    decls_by_file = {}
    for name in _bundle_js_files():
        path = STATIC_DIR / name
        if path.is_file():
            decls_by_file[name] = _top_level_decls(path.read_text(encoding="utf-8"))
    problems = []
    for sym in APP_CHAT_MOVERS:
        where = [f for f, decls in decls_by_file.items() if sym in decls]
        if not where:
            problems.append(f"{sym}：bundle 里找不到声明（搬家时丢符号）")
        elif where != ["app-chat.js"]:
            problems.append(f"{sym}：声明在 {where}，应恰好在 app-chat.js 一次")
    assert not problems, "app-chat.js 搬家名单落位不符：\n  " + "\n  ".join(problems)

    # 多名 let 行只被 _top_level_decls 捕获行首名，整行单独钉住（防「顺手整理」搬走）
    chat_src = (STATIC_DIR / "app-chat.js").read_text(encoding="utf-8")
    assert re.search(
        r'^let globalProviderName = "", globalModelName = "", globalSupportsVision = true;$',
        chat_src, re.M), (
        "globalProviderName 一行三名（全局生效模型镜像）必须整体留在 app-chat.js")

    # ② col-0 顶层语句块扫描（第 2 批 ③ 同款算法，另加一条：首行即注释开头的
    #    整块跳过——JSDoc 续行可无 * 前缀，如 restoreComposerState 的文档）
    order = list(_bundle_js_files())
    allowed: set[str] = set()
    seen_chat = False
    for name in order:
        allowed |= set(decls_by_file.get(name, []))
        if name == "app-chat.js":
            seen_chat = True
            break
    assert seen_chat, "加载顺序里找不到 app-chat.js（index.html 派生清单变了？）"
    all_decls: set[str] = set()
    for decls in decls_by_file.values():
        all_decls |= set(decls)
    banned = all_decls - allowed
    lines = chat_src.splitlines()
    blocks: list[list[str]] = []
    cur: list[str] = []
    for line in lines:
        if line[:1] not in ("", " ", "\t"):  # col-0 起始 → 开新块
            if cur:
                blocks.append(cur)
            cur = [line]
        else:
            cur.append(line)
    if cur:
        blocks.append(cur)
    decl_re = re.compile(r"^(?:async\s+)?function\b|^(?:let|const|var|class)\b")
    offenders = []
    for block in blocks:
        first = block[0]
        if first.lstrip().startswith(("//", "/*")):
            continue  # 注释块（整块；块内其余行必为缩进续行/注释，不含顶层代码）
        if not first.strip() or decl_re.match(first):
            continue
        if all((not ln.strip()) or ln.lstrip().startswith(("//", "/*", "*"))
               for ln in block):
            continue  # 注释块
        text = "\n".join(block)
        hit = sorted(banned & set(re.findall(r"[A-Za-z_$][\w$]*", text)))
        if hit:
            offenders.append(f"引用后载符号 {','.join(hit)}：{first.strip()[:60]}")
    assert not offenders, (
        "app-chat.js 顶层语句块引用了后载文件的顶层声明"
        "（本文件先于它们加载，加载期命中 TDZ / ReferenceError 白屏；把引用挪进函数体，"
        "或经评审后改本断言）：\n  " + "\n  ".join(offenders))


# ---------- 侧栏拆分（路线图第 3b 批）：app-sidebar.js 搬家名单 + 顶层自包含 ----------

# 第 3b 批搬家名单（2026-11-22 区域扫描机械产出，逐字抄入）：侧栏板 66 个顶层符号
# （经典视图渲染 / 折叠窄栏 rail / 无障碍键盘 / 分组视图 / 拖动排序状态机 /
# 会话搜索与消息跳转 / 会话操作菜单），自 app.js 侧栏分区整板保序迁入
# app-sidebar.js，随板 6 条顶层接线语句（view-toggle / fold-all / search input /
# 菜单收起 ×2 / wireListDrag.active 初始化——是语句不是符号，不入本清单）。
# 加载顺序 after_app：app.js 对这批符号零加载期引用，互调全在事件回调
# （运行时解析），零 typeof 守卫；弹层四件套 / 标签命名 / 下载助手 /
# setModelChip 留驻 app.js（tail 裁决，见下方用例 ③）。
APP_SIDEBAR_MOVERS = (
    # ① 侧栏状态与经典视图渲染
    "sessionSearchActive", "activeSessionSid", "classicViewGk", "classicQuickAvailable",
    "refreshSessions", "renderPlainList", "renderSessionExtras",
    # ② 折叠窄栏（mini rail）+ 无障碍
    "activeTagFilter", "RAIL_SESSION_MAX", "railInitial", "renderRailSessions",
    "wireRowKeyboard", "renderSessionItem",
    # ③ 分组视图状态
    "sidebarView", "groupSeq", "projGroupState", "lastGroupedCurrentKey",
    "groupedClickGk", "lastGroupedHighlightKey", "sessionOrderPrefs", "tabOrderPrefs",
    "quickPosPref", "quickAnchor", "lastGroupedListByGroup", "GROUP_PREVIEW", "SUB_MARK",
    "SUB_MARKS", "subParentTitleOf", "findParentInGroup", "orderedSessionList",
    "groupState",
    # ④ 视图切换 + 分组渲染
    "applySidebarView", "groupHeads", "syncFoldAllBtn", "foldAllBtn",
    "refreshSessionsGrouped", "renderProjectGroup",
    # ⑤ 拖动排序状态机
    "wireListDrag", "dragHalfPos", "switchToGroupProject", "wireGroupDrag",
    "clearDragVisual", "commitProjectOrder", "wireSessionDrag", "wirePlainListDrag",
    "clearSessionDragVisual", "commitSessionOrder",
    # ⑥ 引用与归档
    "addSessionRef", "quoteThisSession", "archiveSession", "openArchiveModal",
    # ⑦ 会话搜索与消息跳转
    "searchEl", "searchTimer", "highlightSnippet", "renderSessionList",
    "revealSidebarListHead", "MESSAGE_JUMP_WAIT_MS", "MESSAGE_JUMP_FLASH_MS",
    "MESSAGE_JUMP_MAX_PRELOAD_ROUNDS", "jumpToMessageSeq", "paintJumpTarget",
    "showSearchHitInMessage",
    # ⑧ 会话操作菜单
    "menuEl", "placeMenuAt", "svgIcon", "showSessionMenu",
)
assert len(APP_SIDEBAR_MOVERS) == len(set(APP_SIDEBAR_MOVERS)) == 66


def test_app_sidebar_movers_and_toplevel_clean():
    """侧栏拆分（路线图第 3b 批）的三条常驻不变量（镜像第 3 批用例的最强形态）。

    ① 搬家名单落位：APP_SIDEBAR_MOVERS 每个符号在拼接 bundle 里恰好声明一次、
       且声明文件是 app-sidebar.js——「搬丢 / 搬错文件 / 抄写夹带」常驻红灯；
    ② app-sidebar.js 顶层作用域自包含（第 3 批用例 ② 同款 union 口径）：顶层
       语句块只准引用「本文件声明 ∪ 加载顺序在本文件之前的文件声明
       （app-events…app.js）」，后载符号（app-cards / app-collab / app-teamroom /
       app-factory* / app-tools / app-macros）一律拦下——本文件后于 app.js 加载、
       先于它们加载，顶层引用后载绑定 = 必炸（TDZ / ReferenceError 白屏）。
       今日 6 条接线语句只引用自身符号与 DOM；将来谁在 app-sidebar.js 顶层
       引用后载符号，必须经评审有意识地改本断言——不开静默豁免；
    ③ 弹层四件套仍声明在 app.js：app.js 顶层有 `modal-cancel.onclick = hideModal`
       的加载期取值引用，被「顺手整理」搬进 after_app 模块即白屏——把「tail
       裁决不搬弹层」从一次性结论升级为常驻不变量。
    """
    import re

    decls_by_file = {}
    for name in _bundle_js_files():
        path = STATIC_DIR / name
        if path.is_file():
            decls_by_file[name] = _top_level_decls(path.read_text(encoding="utf-8"))
    problems = []
    for sym in APP_SIDEBAR_MOVERS:
        where = [f for f, decls in decls_by_file.items() if sym in decls]
        if not where:
            problems.append(f"{sym}：bundle 里找不到声明（搬家时丢符号）")
        elif where != ["app-sidebar.js"]:
            problems.append(f"{sym}：声明在 {where}，应恰好在 app-sidebar.js 一次")
    assert not problems, "app-sidebar.js 搬家名单落位不符：\n  " + "\n  ".join(problems)

    # ② col-0 顶层语句块扫描（第 3 批用例 ② 同款算法 + union 口径）
    order = list(_bundle_js_files())
    allowed: set[str] = set()
    seen_sidebar = False
    for name in order:
        allowed |= set(decls_by_file.get(name, []))
        if name == "app-sidebar.js":
            seen_sidebar = True
            break
    assert seen_sidebar, "加载顺序里找不到 app-sidebar.js（index.html 派生清单变了？）"
    all_decls: set[str] = set()
    for decls in decls_by_file.values():
        all_decls |= set(decls)
    banned = all_decls - allowed
    sidebar_src = (STATIC_DIR / "app-sidebar.js").read_text(encoding="utf-8")
    lines = sidebar_src.splitlines()
    blocks: list[list[str]] = []
    cur: list[str] = []
    for line in lines:
        if line[:1] not in ("", " ", "\t"):  # col-0 起始 → 开新块
            if cur:
                blocks.append(cur)
            cur = [line]
        else:
            cur.append(line)
    if cur:
        blocks.append(cur)
    decl_re = re.compile(r"^(?:async\s+)?function\b|^(?:let|const|var|class)\b")
    offenders = []
    for block in blocks:
        first = block[0]
        if first.lstrip().startswith(("//", "/*")):
            continue  # 注释块（整块；块内其余行必为缩进续行/注释，不含顶层代码）
        if not first.strip() or decl_re.match(first):
            continue
        if all((not ln.strip()) or ln.lstrip().startswith(("//", "/*", "*"))
               for ln in block):
            continue  # 注释块
        text = "\n".join(block)
        hit = sorted(banned & set(re.findall(r"[A-Za-z_$][\w$]*", text)))
        if hit:
            offenders.append(f"引用后载符号 {','.join(hit)}：{first.strip()[:60]}")
    assert not offenders, (
        "app-sidebar.js 顶层语句块引用了后载文件的顶层声明"
        "（本文件先于它们加载，加载期命中 TDZ / ReferenceError 白屏；把引用挪进函数体，"
        "或经评审后改本断言）：\n  " + "\n  ".join(offenders))

    # ③ 弹层四件套留驻 app.js（tail 裁决的常驻版）
    app_decls = set(decls_by_file.get("app.js", []))
    for sym in ("showModal", "hideModal", "modalFocusables", "modalTriggerEl"):
        assert sym in app_decls, (
            f"弹层四件套 {sym} 必须留在 app.js（app.js 顶层加载期取值引用 hideModal，"
            "搬进 after_app 模块即白屏）")


def test_run_center_names_stay_distinct():
    """运行中心两处入口的名字护栏（2026-10-10 修复的重名事故回归）。

    - 自动化页「今日运行」卡片：app-schedule.js 的 loadRunCenter（index.html
      注释与 test_run_center 均锚定此名）；
    - 设置·运行中心页：app.js 的 loadRunsPage（刻意与卡片版错开）。
    二者若再被改成同名，上面的通用扫描也会先拦下；本用例把意图写死，
    防止未来有人「顺手统一命名」把事故带回来。
    """
    sched = read_static("app-schedule.js")
    appjs = read_static("app.js")
    runs_js = read_static("app-runs.js")
    assert "async function loadRunCenter()" in sched, "卡片版定义名不许改"
    assert 'request("automation.run_center_summary", {})' in sched
    assert "function loadRunCenter" not in appjs, (
        "app.js 不许再定义 loadRunCenter（会覆盖 app-schedule.js 的卡片版）——运行中心页请用 loadRunsPage")
    assert "function loadRunCenter" not in runs_js, (
        "app-runs.js 不许定义 loadRunCenter（会覆盖 app-schedule.js 的卡片版）——运行中心页请用 loadRunsPage")
    assert "function loadRunsPage()" in runs_js, "设置·运行中心页的加载函数名应为 loadRunsPage"


# ---------- 长会话性能：搜索跳转 / 查找覆盖备注 / 设置搜索缓存（2026-10-11） ----------

def test_search_hit_jump_wiring():
    """搜索命中跳转到具体消息的接线护栏：拿到 seq → 打开会话 → 定位 + 闪高亮。"""
    js = read_app_bundle()
    # 点击搜索结果时带上命中 seq；只对「消息命中」（有 seq）启用跳转
    assert "jumpToMessageSeq(t, hitSeq, { query })" in js
    assert "const hitSeq = s.seq != null ? Number(s.seq) : null" in js
    # 目标消息闪高亮 + 命中词标注
    assert "msg-hit-flash" in js and "search-hit-mark" in js
    # 窗口外命中自动补画（每批 100 条、上限 60 批）
    assert "MESSAGE_JUMP_MAX_PRELOAD_ROUNDS" in js
    assert "loadEarlierHistory(tab)" in js
    # 「加载更早」后查找自动纳入新内容
    assert "findCoverageNote" in js
    css = read_static("app.css")
    assert "@keyframes msgHitFlash" in css
    assert "mark.search-hit-mark" in css


def test_settings_search_cache_wiring():
    """设置内搜索：索引缓存 + 失效 + 防抖三件套（防回退成每键全量扫描）。"""
    js = read_app_bundle()
    assert "_settingsCardIndexCache" in js
    assert "function invalidateSettingsCardIndex" in js
    # renderSettings 刷新后主动失效（app-whitelist.js）
    wl = read_static("app-whitelist.js")
    assert "invalidateSettingsCardIndex" in wl
    # 输入防抖
    assert "settingsSearchTimer" in js


def test_split_pane_close_releases_memory():
    """分屏列关闭时的资源释放（观察器断开 / 大字段清空 / 录音收尾）。"""
    js = read_app_bundle()
    i = js.index("function closeSplitPane(")
    seg = js[i:i + 3200]
    assert "pane._cpRO.disconnect()" in seg
    assert "pane._historyAll = null" in seg
    assert "pane._jumpSeqGen" in seg
    assert "if (voiceFace === pane) voiceReset()" in seg
    assert "routeTab = null" in seg


# ---------- 确认弹窗统一走应用内主题化弹层，不再用原生 confirm() ----------

def test_no_native_confirm_in_frontend():
    """前端不得再出现原生 confirm()：它不受主题变量控制、不跟随深浅色，
    在桌面壳里看起来是外来的系统弹窗（与其余界面不搭）。统一走 confirmModal()。"""
    import re

    for name in ("app.js", "app-about.js", "app-schedule.js", "app-skills.js",
                 "app-whitelist.js", "app-advanced.js", "app-mods.js",
                 "app-memmap.js", "app-projects.js", "app-providers.js",
                 "app-tools.js"):
        path = STATIC_DIR / name
        if not path.is_file():
            continue
        src = path.read_text(encoding="utf-8")
        # 排除注释行里的 confirm 提及，只查真实调用
        hits = [
            (i, line) for i, line in enumerate(src.split("\n"), 1)
            if re.search(r"(?<![A-Za-z_.])confirm\s*\(", line)
            and not line.lstrip().startswith("//")
            and not line.lstrip().startswith("*")   # 块注释行
            and "confirmModal" not in line
        ]
        assert not hits, f"{name} 仍有原生 confirm() 调用：{hits}"


def test_confirm_modal_definition_is_single_and_themed():
    """confirmModal 只有一个定义（重复定义会互相覆盖），且走 .overlay/.modal-box。"""
    js = read_app_bundle()
    assert js.count("function confirmModal(") == 1, "confirmModal 出现了重复定义"
    i = js.index("function confirmModal(")
    body = js[i:i + 2600]
    assert "showModal(" in body, "确认弹窗必须复用主题化弹层"
    assert "btn-danger" in body, "破坏性确认需支持危险色按钮"
    # 两种调用形式都要支持：HTML 正文与纯文本 + opts
    assert "optsStyle" in body


def test_danger_button_style_exists():
    css = read_static("app.css")
    assert ".btn-danger" in css and "var(--reg)" in css, "危险按钮样式缺失"
    assert ".confirm-text" in css, "确认弹窗正文样式缺失"


# ---------- 技能导入确认弹窗：模板串插值变量必须在本函数内有定义 ----------

def test_import_skill_modal_interpolations_are_defined():
    """importSkillModal 确认弹窗模板串里的「裸标识符」插值 ${ident} 必须在
    函数体内声明过（成员访问 / 表达式 / 调用不在本护栏范围）。

    回归：d5a5cf5 下线场景模板时删掉了 officialNote 的定义行、漏删模板串里的
    ${officialNote} 引用，弹窗一求值就抛 ReferenceError——文件夹 / .zip / 网址
    三种装法共用的两段式确认（供应链防线）整体报废，skills.install 在该流程
    不可达。前端零构建无 JS 运行时测试，按本套件惯例锁源码层。"""
    import re

    js = read_static("app-skills.js")
    assert "officialNote" not in js, "officialNote 已随场景模板下线移除，不许残留引用"
    i = js.index("function importSkillModal(")
    nxt = re.search(r"^(?:async )?function [A-Za-z_$][\w$]*\(", js[i + 1:], re.M)
    end = i + 1 + nxt.start() if nxt else len(js)
    body = js[i:end]
    # 声明集：const/let/var（含 for (const x of …) 头部）+ 顶层函数参数
    declared = set(re.findall(r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)", body))
    sig = re.search(r"function importSkillModal\(([^()]*)\)", js)
    if sig:
        declared |= {p.split("=")[0].strip() for p in sig.group(1).split(",") if p.strip()}
    bad = [
        ident for ident in re.findall(r"\$\{([A-Za-z_$][\w$]*)\}", body)
        if ident not in declared
    ]
    assert not bad, (
        f"importSkillModal 模板串引用了未定义的变量：{bad}——"
        "删功能时只删定义、漏删模板串引用，确认弹窗会当场抛 ReferenceError"
    )


# ---------- 团队空闲原因 / 继续推进 / 用量快照 ----------


def test_team_idle_resume_and_usage_wiring():
    js = read_app_bundle()
    # 「继续推进」不存在的 sendMessage 已移除；走捕获标签的定向 chat.send
    assert "sendMessage(" not in js
    assert "function tcContinueTeam(card)" in js
    assert "session_id: t.sid" in js
    assert "t.readonly" in js, "只读分屏列不能继续推进团队"
    # 空闲原因与继续按钮：仅 AI 总管、活动态、未终态时显示
    assert "team.idle_reason" in js
    assert "resumeBtn.hidden = !idle || card._finished || !active" in js
    assert "tc-resume" in js
    # 成员/总管 token 快照徽标
    assert "function tcMemberTokens" in js
    assert "tc-m-tokens" in js and ".director || {}" in js
    # 终态/中断卡只读：交付/收队/接管/继续与工单按钮全部收起
    i = js.index("function tcFinish(card, status, summary)")
    body = js[i:js.index("\n}\n", i)]
    assert "ui.deliverBtn" in body and "ui.stopBtn" in body
    assert "ui.takeoverBtn" in body and "ui.resumeBtn" in body
    assert "ui.taskForm.hidden = true" in body
    assert 'card.querySelectorAll(".tt-op")' in body
    # 终态不再保留活动期空闲副标题：直接收口与快照刷新两条路径都要清
    assert "function tcClearIdle(card)" in js
    assert "tcClearIdle(card);" in body
    assert "const idle = active ? (team.idle_reason" in js


def test_team_resident_toggle_wiring():
    """常驻开关（T3.2）：团队卡上的按钮、set/clear 两向请求与快照对齐、
    终态收口一起隐藏——切换态只在活动快照对齐路径上刷，避免把用户刚点的
    开关被 meta 回放刷灭。"""
    js = read_app_bundle()
    assert 'tcEl("button", "tc-resident", "常驻")' in js
    assert '"team.resident_set"' in js and '"team.resident_clear"' in js
    # 快照对齐：resident 键存在且活动态才动开关（meta 回放无键不刷灭）
    assert "team.resident !== undefined" in js
    assert "residentBtn.classList.toggle" in js
    # 建队即亮出按钮；终态收口把按钮一起收起
    assert "card._ui.residentBtn.hidden = false" in js
    i = js.index("function tcFinish(card, status, summary)")
    body = js[i:js.index("\n}\n", i)]
    assert "ui.residentBtn" in body
    # 建队来源模板接进登记链路（评审①）：从模板创建随建队轮带 team_template、
    # 快照落 card._template、登记请求自含 template——UI 登记的常驻条目绑得回模板。
    # applyTeamTemplate 内部读写的 menu 是它自己的形参（setter 合法）；调用面在
    # buildTeamSettingsInto(box) 里——自由引用 menu 的两处旧账（29f81fd 拆分漏改
    # 的调用、评审①曾写出的 menu._tplName 回读）都会让选模板/点确定当场
    # ReferenceError（浮层关不掉、teamTplName 落不了 localStorage、chat.send 永远
    # 不带 team_template），锚定调用点与读取点的正确标识符，回归即红
    assert "applyTeamTemplate(box, tpl)" in js
    assert "teamTplName = box._tplName || null;" in js
    assert "team_template: teamThisTurn && teamTplName" in js
    assert "template: on ? undefined : (card._template || undefined)" in js
    assert "card._template = String(team.template" in js
    # 终态保留解除入口（评审③）：在册队伍终态后按 team_id 探询/解除，
    # 收口与回放卡两条路径都挂探询，按钮点击走按 id 解除
    assert "async function tcProbeResidentClear(card)" in js
    assert '"team.resident_get"' in js
    i = js.index("function tcFinish(card, status, summary)")
    body = js[i:js.index("\n}\n", i)]
    assert "tcProbeResidentClear(card)" in body
    assert 'request("team.resident_clear", { team_id: card._teamId })' in js
    replay_i = js.index("function buildTeamReplayCard(meta, tab)")
    replay_body = js[replay_i:js.index("\n}\n", replay_i)]
    assert "tcProbeResidentClear(card)" in replay_body


# ---------- 对抗发现转团队工单：显式选择 / 来源锚点 / 只读保护 ----------


def test_adversarial_to_team_transfer_wiring():
    js = read_app_bundle()
    assert "function advAttachTransfer(tab, meta, seq)" in js
    assert "function advTransferActions(meta, seq, tab)" in js
    # 真实消息序号在落库后随 chat.send 响应回来
    assert "r.adversarial_seq" in js
    assert "advAttachTransfer(tab, r.adversarial, r.adversarial_seq)" in js
    # 新一轮对抗清掉旧元数据/旧 seq，避免按钮指向上一份报告
    i = js.index("function beginAdversarial(roles)")
    body = js[i:js.index("\n}\n", i)]
    assert "t.advMeta = null" in body and "t.advSeq = 0" in body
    # advFinished 不提前挂按钮（事件里没有 seq）；只在拿到 seq 后挂一次
    i = js.index("function advFinished(data)")
    body = js[i:js.index("\n}\n", i)]
    assert "advTransferActions" not in body and "advMeta" not in body
    # 逐条勾选、默认不选；空选拒绝；只读标签不挂入口
    i = js.index("function advTransferActions(meta, seq, tab)")
    body = js[i:js.index("\n}\n\nfunction advFinished", i)]
    assert 'cb.type = "checkbox"' in body
    assert "cb.checked = true" not in body
    assert "请至少勾选一条成立或部分成立的发现" in body
    assert "if (!tab || tab.readonly" in body
    assert "adversarial.to_team_tasks" in body


# ---------- 中断团队只读回放：roster 形状 / 同 team 匹配 / team.log 会话锚点 ----------


def test_interrupted_team_replay_wiring():
    js = read_app_bundle()
    assert "function teamCardFor(t, teamId)" in js
    # 中断记录里的 roster 是字符串数组，必须补成对象再建卡
    assert 'typeof m === "object"' in js
    assert 'team_id: teamId, session_id: t.sid' in js
    # team.log 按当前标签的会话请求（后台/分屏标签不会被后端按活动会话误判）
    assert 'session_id: (team && team.session_id) || (tab && tab.sid)' in js
    # 同一 team 的卡只标一次中断，不重复建卡
    assert "const card = teamCardFor(t, teamId);" in js
    assert "if (t._teamInterruptedNoticed) return;" in js


# ---------- 三种协作模式可视化：圆桌对照卡 / 团队看板 / 对抗流程条 ----------


def test_roundtable_viewpoint_cards_wiring():
    """圆桌升级为观点对照卡：最多三列、长文折叠可展开、窄屏单列堆叠；
    现有协议没有结构化的共识/分歧数据，界面只并列展示，不凭空推断。"""
    js = read_app_bundle()
    # 列数上限三列；4 个及以上用 2 列（2×N），避免 3+1 孤行
    assert 'grid.style.setProperty("--rt-cols", members.length >= 4 ? 2' in js
    # 长草稿折叠/展开（阈值与 CSS max-height 240px 对齐）
    assert "const RT_DRAFT_CLAMP_PX = 240" in js
    assert "function rtSyncClamp(m)" in js
    assert "function rtToggleDraft(m)" in js
    assert "展开全文" in js and "aria-expanded" in js
    assert "m.card.classList.remove(\"streaming\")" in js
    # 阈值跟随 CSS 的 max-height（窄屏 200px 时不会漏掉「展开全文」）
    assert "parseFloat(getComputedStyle(body).maxHeight)" in js
    # 对照说明只陈述事实，不生成共识/分歧区块
    assert "对照各方观点，展开全文查看完整回答" in js
    assert "buildRtCardShell(members, subText, noteText)" in js
    # 历史回放展开时重算折叠入口（折叠网格量不出高度）
    assert "card._rtMembers" in js
    assert "if (!folded && card._rtMembers) card._rtMembers.forEach(rtSyncClamp)" in js
    css = read_static("app.css")
    assert ".rt-member .rt-m-more" in css
    assert ".rt-member.expanded .rt-m-body" in css
    assert ".rt-member.streaming .rt-m-body" in css
    assert ".roundtable .rt-note" in css
    assert ".roundtable.folded .rt-note { display: none; }" in css


def test_team_kanban_board_wiring():
    """团队工单列表升级为待办/进行中/待验收看板：完成与失败折叠、
    工单/频道视图切换，且既有派工/验收/打回/流式/回放接线全部保留。"""
    js = read_app_bundle()
    assert "const TEAM_TASK_COLUMNS = [" in js
    for label in ("待办", "进行中", "待验收"):
        assert f'label: "{label}"' in js
    assert "function tcColumnKey(status)" in js
    assert "function tcBuildKanban(card)" in js
    assert "function tcRenderTasks(card, tasks)" in js
    assert "function tcSyncBoardCounts(card)" in js
    # 完成/失败进原生 details 折叠区；快照重画只清行，保留展开状态
    assert '"tc-closed"' in js and '"tc-closed-list"' in js
    assert "card._ui.closedList.innerHTML = \"\"" in js
    assert "ui.closed.hidden = done + err === 0" in js
    # 工单 / 频道两视图常驻，只切显隐；键盘方向键可切页签
    assert "function tcBuildViewTabs(card)" in js
    assert "function tcSetView(card, view)" in js
    assert 'card.classList.toggle("view-channel", v === "channel")' in js
    assert "e.key !== \"ArrowLeft\" && e.key !== \"ArrowRight\"" in js
    assert "tcMarkChannelNew(card)" in js
    # 既有操作/流式/历史回放不能因看板改造丢失
    assert "const TEAM_TASK_OPS = {" in js
    assert "function tcOpenStreamRow(card, data)" in js
    assert "function tcFetchFullLog(tab, card, team)" in js
    assert "tcSyncBoardCounts(card);" in js  # 单行增量更新后同步列计数
    # 终态/中断回放卡只读：重画时也不再挂派工按钮
    i = js.index("function buildTeamReplayCard(meta, tab)")
    body = js[i:js.index("\n}\n", i)]
    assert "card._finished = true" in body
    css = read_static("app.css")
    assert ".teamcard .tc-kanban" in css
    assert ".teamcard .tc-view-tab.is-active" in css
    assert ".teamcard.view-channel .tc-channel { display: flex; }" in css
    # 互斥只对页签卡成立：团队室卡不参与（:not 排除，见 test_team_room_tab_wiring）
    assert ".teamcard.view-channel:not(.teamroom-card) .tc-board { display: none; }" in css
    assert ".teamcard .tc-closed-summary" in css


# ---------- 团队室（独立页签）：三分区容器 / 聚合探针 / 入口与事件同源 ----------


def test_team_room_tab_wiring():
    """团队室页签（团队模式设计 §15）：右面板新页签三分区同屏，渲染复用
    团队卡 tc* 系（不造第二份渲染逻辑）；装载走 team.room 聚合探针；入口
    跟团队走（团队卡头部 + 协作菜单），不进「＋」菜单常驻；空态降级照
    §15.4；三分区样式只引用主题变量，六套主题无写死色。"""
    import re

    js = read_app_bundle()
    html = read_static("index.html")
    css = read_static("app.css")

    # 页签注册（app.js 页签机制内加）+ 页签体与加载顺序（index.html）
    assert 'teamroom: { title: "协作", sub: "频道  工单  成员" }' in js
    assert "teamroom: (force) => loadTeamRoom(force)" in js
    assert 'id="rp-page-teamroom"' in html and 'id="teamroom-root"' in html
    # 三链顺序（路线图第 2 批）：app.js → app-cards.js（团队室复用的 tc* 渲染系所在）
    # → app-teamroom.js；团队室复用 app-cards.js 的 tc* 系，加载顺序不得颠倒
    i_app = html.index('<script src="/static/app.js">')
    i_cards = html.index('<script src="/static/app-cards.js">')
    i_room = html.index('<script src="/static/app-teamroom.js">')
    assert i_app < i_cards < i_room, "团队室复用 app-cards.js 的 tc* 系，加载顺序不得颠倒"

    # 三分区容器：buildTeamCard 整卡重排，_ui 同形，频道主区 + 工单板右栏
    assert "function buildTeamRoomCard(roster, directorMode, director)" in js
    assert "const card = buildTeamCard(roster, directorMode, director);" in js
    assert 'card.classList.add("teamroom-card", "view-channel")' in js
    assert "grid.append(card._ui.channelEl, card._ui.boardList)" in js
    # 工单板在团队室常显：页签卡的 view-channel 互斥对团队室卡 :not 排除，
    # 板面显隐由团队室节自己的规则决定。回归形态：互斥规则（0,3,0）压过
    # .teamroom-card .tc-board（0,2,0），板面 display:none 而右栏 220px 空列
    # 照留、频道被挤窄（2026-10-29 真实浏览器视觉验收）
    assert ".teamcard.view-channel:not(.teamroom-card) .tc-board { display: none; }" in css
    assert ".teamroom-card .tc-board { display: block;" in css

    # 装载：team.room 聚合探针 + team.log 全量回放复用（两级容错照旧）
    assert 'request("team.room"' in js
    assert "tcFetchFullLog({ sid }, card" in js

    # 五团队事件同源喂团队室（app.js 分发分支喂卡的同时喂这里）
    assert "function trRoomFeed(name, data)" in js
    for feeder in ("trOnStarted", "trOnDelta", "trOnMsg", "trOnTask", "trOnFinish"):
        assert f'trRoomFeed("{feeder}", data)' in js

    # 入口：侧栏常驻项（§15.3.5，常驻团队落地后增设）+ 团队卡「在团队室打开」
    # + 协作菜单；不进「＋」菜单常驻（空态率太高，§15.1——侧栏项是后评的例外）
    assert "在协作中打开" in js and "tc-open-room" in js
    assert '<span class="coop-mode-label">协作</span>' in js
    # 不进「＋」菜单常驻（§15.1：空态率太高）——「＋」菜单跳过团队室的锚定
    assert 'if (id === "teamroom") return;' in js
    assert "入口跟团队走（侧栏/团队卡/协作菜单），不进「＋」菜单常驻" in js

    # 空态与降级（§15.4）：空态两动作、中断只读回放、页签内错误行 + 重试
    assert "本会话没有进行中的协作" in js
    assert "trRenderQuickStart" in js and "trRenderRecentRuns" in js
    assert "快速开始" in js and "tr-tpl-card" in js
    assert "管理模板" in js and "回到对话" in js
    assert "trCollabRuns" in js and "tr-recent-row" in js
    assert "只读回放频道" in js and "tcFinish(card, \"interrupted\", \"\")" in js
    assert "协作加载失败" in js and "loadTeamRoom(true)" in js
    # 空态动作行必须真的挂进容器（此前只 append 到局部变量，按钮从不上屏）
    assert "box.appendChild(actions);" in js
    # 空态不再跳回对话执行建队（模板卡片直接选模板）；旧代码里调
    # paletteBaseItems 局部函数 backToChatFirst 的死引用不得回归
    tr_js = read_static("app-teamroom.js")
    assert "backToChatFirst" not in tr_js

    # 终态只读：trMountSnapshot 与回放卡同口径（_finished 先于重画工单行）
    i = js.index("function trMountSnapshot")
    body = js[i:js.index("\n}\n", i)]
    assert "card._finished = true" in body
    assert 'card.classList.add("ended")' in body

    # 未读 badge 照 §15.4：badge = latest_seq − last_seen_seq——last_seen 按
    # team_id 随 saveUiPrefs 落 ui.json（原子写在后端），team.room 专门带回的
    # latest_seq 是权威水位（刷新/断线重连空档的消息由它兜住，不靠内存计数），
    # 进页签即清零 = 把 last_seen 推到服务端 latest
    assert "function trTabBadge()" in js
    assert "trLatestSeq - trSeenFor(trTeamId)" in js
    assert "saveUiPrefs({ team_last_seen:" in js
    assert "prefs.team_last_seen" in js  # 镜像从 ui.get 回包取回
    assert "function trTrackRoom(teamId, latestSeq, sid)" in js
    assert "trTrackRoom(r.team.team_id, r.latest_seq, sid)" in js
    assert "rp-tab-badge" in css and "rp-tab-badge" in js
    # 内存计数制的旧写法不许回来：刷新/重连即清零、计数不落盘
    assert "trUnread" not in js
    assert "trBumpUnread" not in js

    # 三分区样式全走主题变量：团队室 CSS 块无写死色值（hex / rgb 函数）
    i = css.index("团队室（独立页签）")
    seg = css[i:css.index("---------- 对抗卡", i)]
    assert "var(--" in seg
    assert not re.search(r"#[0-9a-fA-F]{3,8}", seg)
    assert not re.search(r"rgba?\(", seg)


def test_team_room_narrow_panel_wiring():
    """团队室窄面板 CSS（真实浏览器视觉验收扫尾，2026-10-29）：
    ① ~400px 窄右面板下页签头部 .tc-sub 被按钮行挤成逐字竖条——副标题
    基础规则 flex:1 假想尺寸 0 抢不到折行，团队室侧给 200px flex-basis
    参与折行（塞不下整条独占一行），头部按钮禁文字内折；
    ② 同一面板下右栏 220px 里工单板三列各 ~68px、「转待验收」竖排折行——
    工单板自身设命名容器，板面摆不开三列（<260px）时看板退单列堆叠，
    列高约束同步放开（与 ≤860px 视口单列档同款处理）。"""
    css = read_static("app.css")

    # ① 头部：副标题 flex-basis 折行 + 按钮不竖排（按钮文字内折是竖排窄条的
    #    另一半成因；视口 ≤860px 的 .teamcard .tc-sub 整行档在其后声明不受影响）
    assert ".teamroom-card .tc-sub { flex: 1 1 200px; }" in css
    assert ".teamroom-card .tc-head button { white-space: nowrap; }" in css

    # ② 板面是命名容器（宽度只随右栏轨道走），窄板面看板退单列
    assert (".teamroom-card .tc-board { display: block; padding: 0 2px 2px; "
            "min-height: 0; overflow-y: auto; container: trboard / inline-size; }") in css
    i = css.index("@container trboard (max-width: 260px)")
    seg = css[i:i + 300]
    assert ".teamroom-card .tc-kanban { grid-template-columns: 1fr; }" in seg
    assert ".teamroom-card .tc-col { min-height: 0; }" in seg


def test_team_room_badge_backlog_wiring():
    """团队室未读 badge 三处补线（第五批评审，§15.4 的回归与死角）：
    ① 后台定稿按 team_id+seq 直接对水位记账、不依赖挂卡（空态/错误态/后台
    起队无容器也要计数，否则进页签即整表清零、未读整体丢失）；
    ② 起队即探针校准 trTeamId/trLatestSeq（眼前看过的消息即时推已见水位，
    切走后第一条后台定稿不再按 seq−0 整表重计）；
    ③ 已见水位合并落盘（落盘前重读服务端现值只并本队键，--browser 多页签
    并存不互相回退条目）。"""
    tr_js = read_static("app-teamroom.js")

    # ① 后台记账：trOnMsg 后台分支的门槛是会话匹配（trBgRoomMatches），
    #    不过 trRoomMatches 的挂卡前提；眼前分支仍要求挂卡（要动手画卡）
    assert "function trBgRoomMatches(data)" in tr_js
    assert "if (trBgRoomMatches(data)) trTrackEventSeq(data && data.seq);" in tr_js
    assert "if (!trRoomMatches(data)) return;" in tr_js
    # trRoomMatches 本体 = 挂卡前提 + 同一套会话匹配（判定不分叉）
    i = tr_js.index("function trRoomMatches(data)")
    body = tr_js[i:tr_js.index("\n}\n", i)]
    assert "trCard.isConnected" in body
    assert "return trBgRoomMatches(data);" in body

    # ② 起动校准：trOnStarted 起队即打 team.room 探针；回包带代次守卫
    #    （期间又起队/权威校准接手则迟到回包作废）与水位只进不退（探针在途
    #    时定稿事件可能已把 seq 抬得更高），回包当下把已见水位推到 latest
    assert "function trCalibrateStarted(sid)" in tr_js
    assert "trCalibrateStarted(sid);" in tr_js
    i = tr_js.index("function trCalibrateStarted(sid)")
    body = tr_js[i:tr_js.index("\n}\n", i)]
    assert "gen !== trCalGen || trTeamId" in body
    assert "if (latest > trLatestSeq) trLatestSeq = latest;" in body
    assert "trMarkSeen(trTeamId, trLatestSeq);" in body
    # 权威校准（trTrackRoom）作废在途起动探针
    i = tr_js.index("function trTrackRoom(teamId, latestSeq, sid)")
    body = tr_js[i:tr_js.index("\n}\n", i)]
    assert "trCalGen++;" in body

    # ③ 合并落盘：写前重读 ui.get 现值，读-改-写只并本队键（别队条目原样
    #    保留、本队别人已推得更远就不动盘）；链上串行防同页并发读改写互踩；
    #    旧写法（整表替换、要求镜像齐全才发）不许回来
    assert "trSeenFlushChain" in tr_js
    i = tr_js.index("async function trSeenFlush(teamId)")
    body = tr_js[i:tr_js.index("\n}\n", i)]
    assert 'request("ui.get")' in body
    assert "Object.assign({}, raw)" in body
    assert "(Number(merged[teamId]) || 0) >= seq" in body
    assert "merged[teamId] = seq;" in body
    assert "saveUiPrefs({ team_last_seen: merged" in tr_js
    assert "saveUiPrefs({ team_last_seen: Object.assign({}, trSeenMap)" not in tr_js
    # 镜像未拉到也照推（合并写不依赖整表；旧实现才要求镜像齐全）
    i = tr_js.index("function trMarkSeen(teamId, seq)")
    body = tr_js[i:tr_js.index("\n}\n", i)]
    assert "trSeenMap) return" not in body
    assert "trSeenMap[teamId] = seq;" in body
    # 镜像页签每次装载都重拉：别的页签可能推进过水位，旧一次性缓存只会把
    # 别人已见的算成本页未读
    i = tr_js.index("async function trSeenLoad()")
    body = tr_js[i:tr_js.index("\n}\n", i)]
    assert "if (trSeenMap) return trSeenMap;" not in body
    assert "trSeenMap = raw;" in body


def test_team_sidebar_entry_wiring():
    """侧栏「团队」常驻入口（团队模式设计 §15.3.5，常驻团队 T3.2 落地后增设）：
    侧栏项开团队室页签 + 活动团队数角标。数据面纯前端、零新后端方法——当前
    会话进行中的团队复用 team.get / team.room 既有权威回包对齐；跨会话锚是
    常驻登记册的 team_id 集合，前端以权威信号（快照 resident 标志 /
    resident_get 探询 / set·clear 回包）维护镜像，正负都收、少计不虚计。"""
    import re

    js = read_app_bundle()
    html = read_static("index.html")
    css = read_static("app.css")
    tr_js = read_static("app-teamroom.js")

    # 侧栏项：展开态 .nav-item 与折叠栏 .rail-btn 两处一起（顺序一致性由
    # test_ui_prefs.test_side_nav_order_matches_rail 机械校验），各带一颗角标
    assert 'class="nav-item" data-act="teamroom"' in html
    assert 'id="nav-team-badge"' in html
    assert 'data-rail-act="teamroom"' in html
    assert 'id="rail-team-badge"' in html
    # 折叠栏按钮必须在导航组里（第一条分隔线之前），不落主操作区
    rail_strip = html[html.index('id="sb-rail"'):html.index('<div class="rail-sep"')]
    assert 'data-rail-act="teamroom"' in rail_strip
    # 动作分发：侧栏项与导航项同一处收（开右面板团队室页签）
    assert 'if (act === "teamroom") return openRightTab("teamroom");' in js

    # 角标计数（app-teamroom.js）：常驻镜像 ∪ 当前会话进行中的团队（去重）
    i = tr_js.index("function trSideBadgeCount()")
    body = tr_js[i:tr_js.index("\n}\n", i)]
    assert "ids.size" in body
    assert "!ids.has(trSideTeamId)" in body
    # 镜像持久化（localStorage，沿 skysheep.team.members 先例）+ 懒加载
    assert 'TR_SIDE_LS_KEY = "skysheep.team.resident_ids"' in tr_js
    i = tr_js.index("function trSideLoad()")
    body = tr_js[i:tr_js.index("\n}\n", i)]
    assert "localStorage.getItem" in body
    assert "if (trResidentIds) return trResidentIds;" in body
    # 权威真值并入：正负都收（登记收进、解除剔除），无变化不落盘
    i = tr_js.index("function trSideNote(teamId, resident)")
    body = tr_js[i:tr_js.index("\n}\n", i)]
    assert "ids.add(teamId)" in body and "ids.delete(teamId)" in body
    assert "无变化不落盘" in body
    # 两处入口一起画：展开态条目 + 折叠栏图标
    i = tr_js.index("function trSyncSideBadge()")
    body = tr_js[i:tr_js.index("\n}\n", i)]
    assert '"nav-team-badge"' in body and '"rail-team-badge"' in body

    # 权威信号喂入（app.js，typeof 守卫——app-teamroom.js 在其后加载）：
    # ① 切会话 team.get 回包对齐活动团队（只认仍是当前页签的回包）
    assert "typeof trSideAlign === \"function\"" in js
    i = js.index("async function refreshTeamState(tab)")
    body = js[i:js.index("\n}\n", i)]
    assert "trSideAlign(r && r.active ? r.team : null, tab.sid)" in body
    assert "(now && now.sid) === tab.sid" in body
    # ② resident_get 探询两向都是真值（终态/回放卡翻旧会话即给镜像补账）
    i = js.index("async function tcProbeResidentClear(card)")
    body = js[i:js.index("\n}\n", i)]
    assert "trSideNote(String(card._teamId || \"\"), !!(r && r.resident))" in body
    # ③ 常驻开关 set/clear 回包即时并入（等不到下一次快照刷新）
    assert 'trSideNote(String((r && r.team_id) || card._teamId || ""), now);' in js
    assert 'trSideNote(String(card._teamId || ""), false);' in js

    # 事件同源喂角标：trRoomFeed 入口转发，起队即时 +1（pending）、终态清位
    i = tr_js.index("function trRoomFeed(name, data)")
    body = tr_js[i:tr_js.index("\n}\n", i)]
    assert "trSideFeed(name, data);" in body
    i = tr_js.index("function trSideFeed(name, data)")
    body = tr_js[i:tr_js.index("\n}\n", i)]
    assert "if (sid && trSideSid && sid !== trSideSid) return;" in body
    assert "trSidePending = true;" in body
    assert "trSideEpoch++;" in body
    # 装载对齐（页签激活/切会话）：活动分支对齐、非活动分支清位（中断不算在场）
    assert "trSideAlign(r.team, sid); // 侧栏角标" in tr_js
    assert "trSideAlign(null, sid);" in tr_js
    # 起队校准顺路对齐（页签没开也计数）；终态先行时迟到回包不作数
    i = tr_js.index("function trCalibrateStarted(sid)")
    body = tr_js[i:tr_js.index("\n}\n", i)]
    assert "const sideEpoch = trSideEpoch;" in body
    assert "if (sideEpoch !== trSideEpoch) return;" in body
    assert "trSideAlign(r.team, sid || \"\");" in body
    # 模块装载即画一次：重启后角标凭镜像立刻在场，不等第一次 team.get
    assert "\ntrSyncSideBadge();" in tr_js

    # 样式：两颗角标成套，且全走主题变量（无写死色值）
    assert ".nav-badge {" in css and ".rail-badge {" in css
    assert "#rail-team { position: relative; }" in css
    for rule in (".nav-badge", ".rail-badge"):
        i = css.index(rule + " {")
        seg = css[i:css.index("}", i)]
        assert "var(--" in seg
        assert not re.search(r"#[0-9a-fA-F]{3,8}", seg)
        assert not re.search(r"rgba?\(", seg)


def test_adversarial_flow_stats_filter_wiring():
    """对抗卡升级为四阶段流程条 + 裁决统计/筛选问题清单；证据仍可展开，
    转团队工单入口不变。"""
    js = read_app_bundle()
    # 四阶段流程条（编号 + 名称 + 连接线），回放整条置 done
    assert "function advBuildFlow()" in js
    assert 'flow.className = "adv-steps"' in js
    assert "adv-step-num" in js and "adv-step-link" in js
    assert 'flow.querySelectorAll(".adv-step").forEach((el) => el.classList.add("done"))' in js
    # 统计 + 筛选：裁决徽章按实时行数计数，严重度下拉
    assert "const ADV_VERDICT_FILTERS = [" in js
    assert "const ADV_SEVERITY_FILTERS = [" in js
    assert "function advBuildToolbar(card)" in js
    assert "function advUpdateStats(card)" in js
    assert "function advApplyFilter(card)" in js
    assert 'btn.setAttribute("aria-pressed"' in js
    assert 'row.dataset.verdict = verdict || "pending"' in js
    assert "row.dataset.severity = sev" in js
    assert "没有符合筛选条件的问题" in js
    # 证据/依据/建议仍是可展开区（details/summary），并按裁决更新
    assert 'details.className = "adv-f-details"' in js
    assert "function advApplyVerdict(data)" in js
    i = js.index("function advApplyVerdict(data)")
    body = js[i:js.index("\n}\n", i)]
    assert "body.querySelector(\".adv-f-reason\")" in body
    assert "advApplyFilter(t.advCard)" in body
    # 转团队工单入口仍在（回归 test_adversarial_to_team_transfer_wiring 之外再锚一次）
    assert "function advTransferActions(meta, seq, tab)" in js
    css = read_static("app.css")
    assert ".adversarial .adv-steps" in css
    assert ".adversarial .adv-stat" in css
    assert ".adv-finding .adv-f-details" in css
    assert '.adv-finding[data-verdict="confirmed"]' in css


def test_permission_resolved_clears_only_matching_tab():
    """permission_resolved 只清「对应那一个」标签的卡数据。

    后端契约里 PermissionResolved 不带 session_id，handleEvent 的会话路由会
    回落到 activeTab。旧实现无条件清 routeTab 的 needsPerm/permData：
    多标签各挂一张确认卡时，「A 的卡被解决」会把 B 挂着的那张未决卡一并
    抹掉——切到 B 时 activateTab 的 `needsPerm && permData` 恢复分支拿不到
    数据，卡永久消失，而后端那一轮还挂在权限门上无限等待。
    """
    js = read_app_bundle()
    i = js.index('case AP_EVENTS.PERMISSION_RESOLVED:')
    body = js[i:js.index("break;", i)]
    # 必须按 request_id 匹配标签，不能无条件清 routeTab
    assert "t.permData.request_id === rid" in body, (
        "permission_resolved 必须按 request_id 匹配标签，不能无条件清 routeTab"
    )
    assert "for (const t of [...chatTabs, ...splitPanes])" in body, (
        "要遍历全部标签与分屏列，不只活动标签"
    )
    # 旧的无条件写法不得回归
    assert "routeTab.needsPerm = false;\n        routeTab.permData = null;" not in body, (
        "无条件清 routeTab 卡数据的旧写法回归了"
    )


def test_coop_cards_share_theme_tokens_and_narrow_rules():
    """三张协作卡共用同一套头部/状态/按钮节奏；新增样式只走主题变量，
    不写死颜色（六套主题自动适配），窄屏统一降级、焦点可见。"""
    css = read_static("app.css")
    i = css.index("三种协作卡共用骨架")
    seg = css[i:css.index("/* 上下文容量环形仪表", i)]
    assert ".roundtable .rt-head" in seg and ".teamcard .tc-head" in seg
    assert ".adversarial .rt-head" in seg
    assert "var(--dur-fast)" in seg and "var(--blue)" in seg
    # 该段不得出现硬编码色值（#hex / rgb() / hsl()），否则深色主题会失衡
    import re
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", seg)
    assert not re.search(r"\brgba?\(", seg)
    assert not re.search(r"\bhsla?\(", seg)
    assert "prefers-reduced-motion: reduce" in seg
    # 窄屏降级挂在归并后的统一断点阶梯上（520/860/1100，旧 760 已并入 860）
    assert "max-width: 860px" in seg and "max-width: 520px" in seg


# ---------- 审计 M18/L29：静态资源三清单对齐（防缓存清单漂移第三次复发） ----------

def _index_html_script_urls() -> list[str]:
    """index.html 实际加载的 /static/ 脚本清单（顶层模块的单一事实来源）。"""
    import re
    html = read_static("index.html")
    return [u for u in re.findall(r'<script src="([^"]+)"', html)
            if u.startswith("/static/")]


def _app_py_no_store_paths() -> set[str]:
    """从 app.py 源码抽 _no_store_static 的 no_store 集合字面量。

    app.py 不能当模块随便 import（import 即装配整台 server），这里按源码
    解析：函数体里 `no_store = {` 起步、闭 `}` 前的字符串字面量集合。
    """
    import re
    src = (ROOT / "src" / "skysheep" / "server" / "app.py").read_text(encoding="utf-8")
    m = re.search(r"def _no_store_static\(.*?no_store = \{(.*?)\n    \}", src, re.S)
    assert m, "app.py 必须保留 _no_store_static 的 no_store 集合字面量"
    return set(re.findall(r'"([^"]+)"', m.group(1)))


def _sw_shell_urls() -> list[str]:
    """从 sw.js 源码解析 SHELL_URLS 预缓存白名单（与 test_pwa_static 同法）。"""
    import re
    src = read_static("sw.js")
    m = re.search(r"const SHELL_URLS = \[(.*?)\];", src, re.S)
    assert m, "sw.js 里必须保留 SHELL_URLS 缓存白名单数组"
    return re.findall(r'"([^"]+)"', m.group(1))


def test_static_lists_stay_aligned_with_index_html():
    """index.html 加载的每个顶层模块都必须同时登记进 app.py 的 no_store
    （禁缓存，WebView 不许吃启发式缓存的旧脚本）与 sw.js 的 SHELL_URLS
    （PWA 预缓存壳不许缺角）——审计 M18/L29 的六个拆分模块就是这样漏掉的。

    口径：只断言 A ⊆ B 且 A ⊆ C，反向不要求——no_store 另含
    index.html / app.css / manifest / sw.js 等非 script 入口；SHELL_URLS
    另含 vendor 库等 index.html 不直接加载的壳文件。新增分区模块时只要
    登记了 script 标签，本用例会强制两份清单跟上。"""
    loaded = set(_index_html_script_urls())
    assert loaded, "index.html 的 script 清单不能为空"
    no_store = _app_py_no_store_paths()
    shell = set(_sw_shell_urls())
    missing_no_store = sorted(loaded - no_store)
    missing_shell = sorted(loaded - shell)
    assert not missing_no_store, (
        "index.html 加载的脚本缺 no_store 登记（升级后旧脚本与新 app.js 混跑）：\n  "
        + "\n  ".join(missing_no_store))
    assert not missing_shell, (
        "index.html 加载的脚本缺 SHELL_URLS 预缓存登记（PWA 壳缺角）：\n  "
        + "\n  ".join(missing_shell))


def test_frontend_modules_keep_required_load_order():
    """app.js 在顶层（脚本执行时、DOMContentLoaded 之前）就引用了设置页等分区模块的
    函数，所以被引用的文件必须先于 app.js 执行；app.js 自己则是后续分区文件的依赖前置。

    node --check 只能查语法，查不出「引用了还没赋值的函数变量」——那会在页面加载时
    抛 ReferenceError，表现成整页白屏。新增 app-*.js 若被 app.js 顶层引用，把文件加进
    下面的 before_app 清单（本用例按名单定位并断言顺序）。
    """
    scripts = [url.rsplit("/", 1)[-1] for url in _index_html_script_urls()]
    # 先于 app.js：app.js 顶层调用它们的函数（app-chat.js 还被 app.js 顶层值引用
    # chatBox、经启动调用 updateCoopHint 读 activeTab——let/const 的 TDZ 让
    # typeof 守卫无效，先载是唯一干净解，见 APP_CHAT_MOVERS 用例）
    before_app = (
        "app-events.js", "app-skills.js", "app-minimap.js", "app-chat.js",
        "app-whitelist.js", "app-providers.js", "app-advanced.js", "app-about.js",
        # 主题配色表（第 4 批出仓）：今日 app.js 对 THEMES 零加载期引用（消费全在
        # 函数体/回调内），纯数据 const 零依赖自包含——先载是零成本消除未来 TDZ
        # 的保守登记，落位不变量见 test_theme_alignment.py
        "app-themes.js",
    )
    # 后于 app.js：它们反过来依赖 app.js 的顶层定义。app-sidebar.js 最紧邻 app.js——
    # app.js 对其 66 个搬家符号零加载期引用，互调全在事件回调（运行时解析），
    # 见 APP_SIDEBAR_MOVERS 用例
    after_app = ("app-sidebar.js", "app-cards.js", "app-factory.js", "app-tools.js")
    names = before_app + ("app.js",) + after_app

    missing = [name for name in names if name not in scripts]
    assert not missing, (
        "index.html 的 script 标签缺少本用例点名的模块：\n  "
        + "\n  ".join(missing)
        + "\n要么在 index.html 登记该文件，要么从本用例的顺序清单里删掉。"
    )
    positions = {name: scripts.index(name) for name in names}

    hint = (
        "加载顺序反了：app.js 顶层就引用了它的函数，脚本执行时会抛 ReferenceError（整页白屏），"
        "而 node --check 查不出来。两种修法任选：\n"
        "  ① 给 app.js 顶层引用加 typeof 守卫（typeof fn === \"function\" 再调用）；\n"
        "  ② 把引用挪进调用时函数（DOMContentLoaded / 事件回调里）。\n"
        "若该文件确实要后加载（被 app.js 依赖），把文件加进本用例的 after_app 清单。"
    )
    for name in before_app:
        assert positions[name] < positions["app.js"], f"{name} 必须排在 app.js 之前。\n" + hint
    for name in after_app:
        assert positions["app.js"] < positions[name], f"{name} 必须排在 app.js 之后。\n" + hint


# ---------- 预览分栏：浏览页从右面板搬进主区 + 独立预览窗 ----------

def test_preview_split_wiring_contract():
    """预览分栏的五处接线：DOM / CSS / 搬动 / 偏好恢复 / 独立窗 RPC。

    这套功能靠「同一个 #rp-page-browser 在两处家之间搬动」实现，任何一处漏接
    都表现为空白面板或按钮死键（浏览器模式没有原生窗口，必须能退回 window.open）。
    """
    html = read_static("index.html")
    css = read_static("app.css")
    js = read_app_bundle()

    # ① DOM：分栏容器 / 拖手 / 工具栏三个入口
    for dom_id in ("preview-pane", "preview-pane-body", "preview-resizer",
                   "browser-split", "browser-unpin", "browser-popout", "browser-close"):
        assert f'id="{dom_id}"' in html, f"index.html 缺少 #{dom_id}"
    # ② CSS：定位、主栏让位、拖拽遮罩
    assert "#preview-pane {" in css and "#preview-resizer" in css
    assert "#chat-main.has-preview #chat" in css
    assert ".preview-drag-shield" in css
    # ③ 搬动与开关：同一个 section 整体搬入/搬回，不复制第二个 iframe
    assert "function openPreviewSplit" in js
    assert "function closePreviewSplit" in js
    assert 'previewPaneBody.appendChild(browserPageEl)' in js
    assert 'rpBodyEl.appendChild(browserPageEl)' in js
    assert 'chatMainEl.classList.add("has-preview")' in js
    # 打开预览卡片默认走分栏（窄屏由函数内部退回右面板）
    assert "openPreviewSplit(url)" in js
    # 与会话分屏互斥：分屏打开时先收预览，预览打开时先收分屏
    assert "if (previewSplitOpen)" in js
    # ④ 偏好：宽度走 setupResizer，启动恢复守 preview_split
    assert 'preview_w: { css: "--prev-w"' in js
    assert 'setupResizer(previewResizer, "preview_w"' in js
    assert 'prefs.preview_split === 1' in js
    assert 'saveUiPrefs({ preview_url: u })' in js
    # ⑤ 独立窗：WS 方法 + 浏览器模式兜底；本地 /preview 进沙箱壳（frame=1）
    assert '"preview.open_window"' in js
    assert "window.open(winUrl" in js
    assert '"&frame=1"' in js or '"frame=1"' in js


# ---------- 分屏 / 预览分栏藏起宠物时，不得按窄容器改写小羊落点 ----------

def test_pet_position_guard_while_hidden():
    """隐藏期间跳过一切归位计算（回归：关掉接力副屏后小羊跳到左边）。

    分屏/预览打开时宠物被 CSS 藏起来，而同一帧对话区正被让出右侧宽度：
    ResizeObserver 若照常「横向收敛」，就会把落点改写成窄容器里的坐标，
    关掉副屏只是让它重新可见——坐标早已留在左边。
    """
    js = read_app_bundle()
    css = read_static("app.css")
    # 前提：这两处分栏打开时宠物 display:none（隐藏与容器变窄同时发生）
    assert "#chat-main.has-split #chat-pet" in css
    assert "#chat-main.has-preview #chat-pet" in css
    assert "function petShown()" in js
    # 落点归位与容器尺寸观察两处都必须先判可见
    assert js.count("if (!petShown()) return;") >= 2
    # 下落逐帧同样跳过（否则会落在窄容器坐标上并写进 pet_x）
    assert "!b.ok || !petShown()" in js


# ---------- 流水线弹窗：删节点后依赖勾选按新位置重写（回归：value 停在旧行号） ----------

def test_pipeline_node_delete_rebuilds_dep_indexes():
    """新建流水线弹窗删中间节点后，依赖勾选的 value 与标签必须跟着重排。

    依赖勾选的 value 在建行时固定为当时的行号；若删节点后只重排「节点 N」序号
    而不重写 value/label，提交的依赖就会指向自身（后面的行前移后撞上自己的新位置）
    或已删节点，store 端越界序号静默丢弃（store._materialize_deps 宽松处理），
    落库的依赖图就错了（如 D 依赖 C 变成无依赖或错误节点）。
    """
    js = read_static("app-schedule.js")
    # 删除处理器：先记下被删行号再移除，重建时按它做「旧索引→新索引」映射
    assert "const removedIdx = [...nodesBox.children].indexOf(row);" in js
    assert "rebuildTitles(removedIdx);" in js, "删节点必须把被删行号传给重建"
    # 重建：指向被删节点的勾选移除、删除点之后的 value 前移一位
    assert "Number(cb.value) === removedIdx" in js
    assert "cb.value = String(Number(cb.value) - 1)" in js
    # 可见标签按勾选当前指向的节点标题重写（不再停留在建行时的快照）
    assert "label.replaceChildren(cb, document.createTextNode(name))" in js


# ---------- 长会话里过程条目被 flex 压没（回归：内容看起来消失了） ----------

def test_chat_log_items_keep_natural_height():
    """聊天流是列向 flex：子项默认 flex-shrink:1，而 overflow:hidden 的子项
    （圆桌 / 团队卡用 overflow 做折叠）按规范的自动最小尺寸是 0——历史一长，
    折叠卡就被压到只剩一条边框，看着像内容消失。所有直接子项必须不收缩，
    装不下由 .chat-log 自己滚动。"""
    css = read_static("app.css")
    assert ".chat-log > * { flex-shrink: 0; }" in css
    # 过程行的收起靠 .folded 藏正文，不引入会被压扁的 overflow 容器
    assert ".proc-row.folded .proc-body { display: none; }" in css


# ---------- 历史重开不再画「只有工具调用」的空气泡 ----------

def test_history_skips_empty_assistant_shells():
    """中间轮（只有 tool_use / thinking、没有正文）在历史里不画空气泡：工具卡本就不
    落库，空壳里什么内容都没有，只会让人以为回答丢了。思考行必须在早退之前画好，
    否则连思考过程一起丢。"""
    js = read_app_bundle()
    i = js.index("function addAssistantDone")
    body = js[i:js.index("\n}\n", i)]
    assert "if (thinking) addThinkingDone(thinking, t, thinkingMs);" in body
    assert "if (!text) return;" in body
    # 思考行先画、再判有没有正文
    assert body.index("addThinkingDone") < body.index("if (!text) return;")
    # 历史渲染按返回值挂 seq：空气泡不返回元素时不能拿 lastElementChild 顶替
    assert "el = addAssistantDone(" in js


# ---------- 过程时间线：思考行 / 工具行 / 中间说明按发生顺序交错 ----------

def test_process_timeline_rows_are_chronological():
    """思考与工具都排成一行行时间线：思考行「💭 思考 · X 秒 · N 字」（默认收起，
    点开看全文），工具行「▣ 终端 command…」；中间说明（模型动手前说的话）去掉气泡皮，
    作为时间线里的普通说明。一次模型调用结束就清掉 thinkEl，下一次思考另起一行——
    否则后面的工具行会全部堆到最后一个思考块的末尾。"""
    js = read_app_bundle()
    css = read_static("app.css")
    # 思考行：一行摘要 + 可展开正文
    assert "proc-row proc-think folded" in js
    assert ".proc-row.folded .proc-body { display: none; }" in css
    # 工具行按发生顺序进当轮的过程框（不再塞进思考块）
    i = js.index("function addToolCard")
    body = js[i:js.index("\n}\n", i)]
    assert "procBody = ensureProcBox(t);" in body
    assert "procBody.appendChild(card);" in body
    assert 'querySelector(".think-body")' not in body
    # 过程框：一轮一个（虚线框），历史渲染按「后面还有没有助手消息」分轮成框，
    # 不依赖后端是否下发 tool_use（旧引擎/旧会话也要能合成一个大框）
    assert ".proc-box {" in css
    assert "function histProcBox(tab)" in js
    assert "if (m.thinking && showThinking) histProcBox(tab);" in js
    assert "const next = messages[i + 1];" in js
    assert "const isFinal = !next || next.role !== \"assistant\";" in js
    # 框头可整体折叠：运行中展开、一轮结束收起，历史框默认收起
    assert 'class="proc-box-head"' in js
    assert 'class="proc-box-body"' in js
    assert "function buildProcBox(folded)" in js
    assert "const box = buildProcBox(true);" in js
    assert "box.classList.add(\"folded\");" in js
    # 折叠意图不变（folded 时正文收起），机制改为 height auto↔0（见下方专项用例）
    assert ".proc-box.folded .proc-box-body {" in css
    assert "height: 0; padding-bottom: 0;" in css
    # 工具行有图标 + 中文动作名（读起来像一条操作时间线）
    assert 'run_command: { ico: "▣", label: "终端"' in js
    assert 'write_file: { ico: "✎", label: "编辑"' in js
    # 中间说明：带 tool_use 的助手消息收成 proc-note，不再当回答气泡
    assert 'bubble.classList.add("proc-note")' in js
    assert ".msg.assistant.proc-note .md" in css
    # 一次模型调用结束清掉思考行状态（下一次另起一行）
    k = js.index('case AP_EVENTS.ASSISTANT_MESSAGE')
    seg = js[k:js.index('case AP_EVENTS.ROUNDTABLE_STARTED', k)]
    assert "finishThinking(t);" in seg
    assert "t.thinkEl = null;" in seg and 't.thinkText = "";' in seg


# ---------- 过程框展开/收起：行永远按内容高度排 ----------

def test_proc_box_rows_never_share_the_container_height():
    """过程框不能再靠 `grid-auto-rows: 1fr` 承接展开/收起。

    `1fr` 行的含义是「按可用高度平分」：容器一旦在某种布局里拿到确定高度（窄视口 /
    不同内核的网格解析），三条收起的行会被摊成等距的大段空白——2026-11-26 用户截图里
    思考 / 查阅 / 终端之间各空了约 250px，就是这个形态。折叠动画改走 height auto↔0
    + overflow 裁剪（与工具行 .t-body 同一机制，:root 已开 interpolate-size），
    行始终按内容高度排，多余高度只会留在最后一行下面。"""
    css = read_static("app.css")

    start = css.index(".proc-box-body {")
    rule = css[start:css.index("}", start)]
    assert "grid-auto-rows" not in rule and "grid-template-rows" not in rule
    assert "display: flex; flex-direction: column;" in rule
    assert "height: auto; overflow: clip;" in rule

    folded = css[css.index(".proc-box.folded .proc-box-body {"):]
    folded = folded[:folded.index("}")]
    assert "height: 0;" in folded
    assert "visibility: hidden;" in folded

    # 折叠动画期间子项不被压扁：保持自然高度，由外层裁掉
    child = css[css.index(".proc-box-body > * {"):]
    child = child[:child.index("}")]
    assert "flex-shrink: 0;" in child


# ---------- 发送期间切标签 / 历史晚归：别把用户的话弄丢 ----------

def test_send_keeps_originating_tab_context():
    """send() 在模板预检 / 建会话的 await 期间用户可能切走标签：清输入、加气泡、
    排队提示都必须按发起时的 tab 落地。旧写法直接读 input / curLog() / activeTab，
    会把另一个会话刚打的草稿清掉（用户看到的就是「第一句话被吞了」），或把气泡
    塞进别人的日志。历史请求晚归同理：请求期间已追加实时内容时不能重画冲掉它。"""
    js = read_app_bundle()
    i = js.index("async function send()")
    body = js[i:js.index("\n}\n", i)]
    assert "const steerThisTurn = !!(tab && tab.running" in body
    assert "if (activeTab === tab) {" in body
    assert "withTab(tab, placeSent);" in body
    assert "setRunning(true, tab);" in body
    j = js.index("async function loadTabHistory")
    hist = js[j:js.index("\n}\n", j)]
    assert "const before = tab.logEl ? tab.logEl.childElementCount : 0;" in hist
    assert "tab.logEl.childElementCount > before" in hist


# ---------- 启动首帧的历史渲染：日志还没挂进文档，不能用 isConnected 判框 ----------

def test_history_proc_box_works_on_detached_log():
    """启动时先 renderHistory 再 activateTab：日志元素还没进文档，isConnected 恒为
    false。历史过程框与思考行若用它判断「框还在不在」，会每条消息新开一个空框、思考行
    全部掉到框外（重开应用后的「一串空框」）。必须按 tab.logEl.contains 判断。"""
    js = read_app_bundle()
    i = js.index("function histProcBox(tab)")
    body = js[i:js.index("\n}\n", i)]
    assert "tab.logEl.contains(tab._histProcBox)" in body
    assert ".isConnected" not in body
    j = js.index("function addThinkingDone")
    row = js[j:js.index("\n}\n", j)]
    assert "t.logEl.contains(t._histProcBox)" in row
    assert "t._histProcBox.isConnected" not in row


# ---------- 右侧导航刻度只数对话消息，过程条目不算 ----------

def test_minimap_skips_process_items():
    """右侧悬浮刻度（minimap）只对应对话消息：过程时间线里的中间说明（proc-note）
    曾经会被当成一条助手消息多占一格；过程框本身不是 .msg，但这里把两道口子都钉住。
    分屏后每条聊天流一条刻度，取消息的函数带 log 参数（miniMsgsFor）。"""
    js = read_app_bundle()
    i = js.index("function miniMsgsFor(log)")
    body = js[i:js.index("\n}\n", i)]
    assert 'if (!el.classList.contains("msg")) continue;' in body
    assert 'el.classList.contains("proc-note")' in body
    # 截图回填与系统补记的伪 user 消息也不进刻度（2026-11-14）
    assert 'el.classList.contains("screenshot-note")' in body
    assert 'el.classList.contains("system-note")' in body
