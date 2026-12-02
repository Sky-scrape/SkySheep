# Changelog

本项目的所有重要变更记录于此。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.3.0/)。

## [未发布]

### 新增

- **空对话首屏引导与三张零破坏试跑卡**：新用户未配模型时，空白对话区直接展示「接入模型（含 DeepSeek / 智谱 / Kimi / Qwen 与本地 Ollama/LM Studio 快捷入口）→ 选择工作文件夹 → 试跑任务」三步引导；模型可用且对话为空时，展示「体检并归类当前文件夹 / 批量汇总 PDF 文档成表 / 建项目文档库并按页码问答」三张试跑卡，点一下可先只读体检或填入输入框微调。
- **工作台渐进式披露（「日常简洁 / 完整工作台」切换）**：新增侧栏底部、收起窄栏与「设置 · 界面与通知」三处同步的工作台视图开关（偏好记入 `ui.json` 的 `workbench_mode`）；新用户默认进入日常简洁模式，收敛工厂看板、接力、Mods 扩展与操作回放（宏），旧用户已用过接力的自动沿用完整工作台，命令面板或深链触发时自动展开；协作与接力菜单本身结构保持不变。
- **文件夹监听（`watch`）与项目文档库问答走上前台，新增三套日常快捷指令**：自动化页「定时」分栏新增「📂 监听文件夹」按钮，弹出窗内支持目录选择器、两个常用监听预设（新文件分类归档 / 新 PDF 抽取汇总），并修复了新建/编辑 `watch` 任务时仍错误显示 HH:MM 时间输入框的问题；右侧「文件」面板新增「项目文档库问答」卡片（`docs.index_summary` / `docs.build_index` / `docs.search_index`），可直接一键建库、按问题检索命中文件与页码或带回对话让 Agent 回答；内置提示词补充整理文件夹、批量汇总文档与文档库问答三个模板。
- **发布脚本附产免安装便携版 `.zip` 与 Scoop manifest 模板**：`tools/release.py` 在签名冒烟后同步打包 `SkySheep-<版本>-win64-portable.zip` 及其 `.sha256` 附件，并在生成安装包后联动 `make_scoop_manifest.py` 写出 `skysheep.scoop.json`（可用 `--skip-portable` 单独跳过便携包，`--upload` 禁止跳过并统一校验上传）。
- **「项目记忆」和「记忆地图」合成一个入口，演化历史能直接沉淀成项目约定**：侧栏与窄栏原来是两个入口，现在是一个带分段的「项目记忆」（约定 / 演化地图），菜单少一格、各分段仍直达，升级后旧版记住的「记忆地图」标签会还原到对应分段。演化总览与每个阶段摘要新增「沉淀为项目约定」：确认前可以先编辑，写入当前项目 AGENTS.md，下一轮对话即生效（预览的是别的项目时会提示只会写进当前工作区项目）；轮次记忆候选除「采纳→全局」（写入跨项目 `~/.skysheep/memory.md`）外新增「记入项目」，两个作用域写在按钮上，不会再分不清记到哪。在对话里新建或改动了 AGENTS.md，右侧「约定」面板与定期整理会立即看见，不用重启；切项目时上一张地图从屏上撤掉，不会先亮着别人的图。
- **工厂默认进入「调度看板」，像素「厂区场景」保留为可切换的挂机观战视图**：侧栏打开工厂现在默认先看到跨项目调度看板（总厂并发额度、实时对话/子代理/团队/接力与待确认审批、需留意一键消化、今日产出简报与运行巡检、24 小时时间轴与泳道筛选搜索），真实项目与实时工作不再被「样板厂」演示数据遮盖；需要像素小世界挂机看一眼时点顶栏切换「厂区场景」即可，停留在看板时自动暂停画布循环与天气轮询。同步修正 24 小时时间轴刻度比例与现在竖线的对齐、新建轻量定时产线补齐「工作日固定时间」，并收窄桌面看板下重复的左侧目录栏。
- **工厂场景更像一个厂区了**：远景补上山脊与台地剪影、分层积云和风成沙地纹理；外围新增拱形机库、球罐站、光伏阵列、风机、遥测铁塔等建筑群（厂区扩圈时整体外移，不压路也不互相穿插）。宽屏下运行详情抽屉改为占流内列位，画布自动缩小重对中，右边厂区不被遮住；长表单按区分段并吸底保存；窄屏面板头补「运行记录」入口。运行事件现在把 token 用量与节点状态一并带到界面上，面板不用重开也能看到本轮花销；样板厂（演示数据）里的编辑、派工、查看编排等入口改为提示切回真实厂区，不再点出一串错误。

### 变更

- **大会话库下，记忆地图、流水线列表与接力/协作的读取更快**：记忆地图的会话统计与时间线事件改在数据库里按时间窗聚合，流水线列表一次取回全部节点（原来每条流水线各查一次），定时任务与运行账本补了索引；接力双屏读对方最近一次输出、读会话最新回复也改为逆序扫描，不再整本加载。行为不变，只是不再随会话数量线性变慢。

### 修复

- **操作过程框里的思考 / 工具行不再被拉成一大段空白**：过程框展开时，三行内容各占等高的一大段，行与行之间空出两百多像素，看起来像「思考隔了很远」。原因是用网格的 `1fr` 等分来做收起动画：容器一旦拿到确定高度（窄视口等布局下），收起的三行就被摊成等距轨道。现在折叠改走高度过渡（与工具行的展开同一套机制），行始终按内容高度排，收起 / 展开手感不变。
- **删掉会话后，运行中心不再留着打不开的「打开会话」**：运行记录此前只按条数裁剪，删会话不会清它的条目——会话删了，列表里那几行还在，点「打开会话」只会开出一张加载失败的空标签。现在删会话会一并清掉该会话的主轮与子代理运行记录（标题与原文首段也不再留在 `runs.json`），工厂「全部运行」历史账本里的会话链接一并断开（账本行与统计保留）；升级后首次启动会按会话库实况清一次旧版本遗留的孤儿记录，从备份恢复或导入会话库造成会话回退时同样会收敛。其他会话的运行记录不受影响。
- **右面板标签条与顶栏的横线对齐了**：辅助对话、审查等标签页的标签条高度由标签内容撑出，比左边顶栏矮一截，同一个窗口里并排的两道横向墨线错开约 5px。现在标签条按顶栏实测高度同步（CSS 仍留 `min-height` 兜底，界面缩放后重算），窗口缩放、界面缩放与窄屏抽屉下都落在同一条水平线上。
- **副屏第一次打开时，两栏输入区的顶线也对齐了**：分屏列输入区按自己的默认高度铺（比主栏输入区矮十几像素），分屏顶部还停在 CSS 的 44px 兜底上，首次出现时左右两条线一个偏上一个偏下。现在列入册后先按顶栏实测高度同步分屏顶部；没有已开的分屏列时，输入区以主栏当前高度起步（已有列则沿用当前高度，可能是你拖出来的；双击高度手柄恢复默认会回到对齐高度）。
- **定时任务与流水线在并发和取消时的几处边界**：「立即运行」与到点扫描不再互删运行标记，同一任务不会被重复触发，工厂 HUD 的等待数也不会把它算两遍；已点「知道了」的任务若在之后才失败收尾，会重新浮回「需留意」。流水线取消后不会被扫描周期里的一次延迟派跑重新拉起来，节点重跑时因依赖失败而被标记错误的下游（含多层）一并回退，不再卡在错误态；写产物改为原子写。演示模式下运行巡检也不再发起真实模型调用。
- **接力双屏的启动与停止全程串行**：快速连点 RUN/停止不会再出现「一边在跑一边被停」，状态也不会被等锁期间的旧快照覆盖；复述核验消耗的 token 现在计入预算，到达预算会停在暂停态，不会越过上限继续跑。
- **协作的临时模型连接不再泄漏，单轮报错如实记为失败**：圆桌、对抗、团队在参数不合格、成员不可用等提前报错路径上也会释放本轮临时构建的模型连接；团队小会不再把同一份预算按两倍扣减；成员或总管的单轮里模型报错时，这一轮记为失败（带原话），不再显示成「空回复」。
- **读外部文件的编码与路径收严**：技能 SKILL.md、MCP 配置文件、`.skysheepignore` 改走统一编码探测，GB18030 内容不再读成乱码，MCP 配置文件是二进制时直接报错；Claude Mod 的 id 与入口路径必须落在 Mod 目录内（拒绝对路径、`..`、`state` 与点开头目录），单个坏清单只影响它自己，不再让整个加载中断；微信扫码时服务端下发的跳转主机与接口地址必须是公网 https，内网地址或带注入字符的一律忽略。
- **图片渲染与归档管理两处加固**：历史图片、工具截图与附件缩略图的 media type 统一过白名单（未知类型按 PNG 处理），不再可能拼出可执行的 `data:` 地址；归档管理加载失败时，异常消息按纯文本显示，不再当 HTML 拼进去。

## [2.7.4] - 2026-11-25

### 新增

- **定时任务列表能看见正在跑的那一轮，并就地停掉**：正在执行的任务此前和「刚跑完」长得一样，「立即运行」按下去也不知道到底有没有在跑。现在该行多一行「运行中 · 已跑 mm:ss」（每秒只更新这段文字，面板没开就不跳秒），原来「立即运行」的位置换成停止键，点一下取消这一轮，等取消生效后再刷新一拍回到常态；「立即运行」的 ▶ 也改成了行内文字「运行」。暂停开关仍只影响后续轮次，不会顺手掐掉正在跑的那一次。
- **团队模板没挂任何工具时当场拦下，并可一键补上默认工具**：这种模板以前能保存，跑起来成员只能对话、看不见任何文件，问题要到开跑之后才发现。现在保存时提示「这支团队还没有挂任何工具」，并给三个选择：挂默认只读工具（读文件、列目录、找文件、搜内容）、挂默认读写工具（再加写文件与改文件，全队都是只读时自动把最后一个角色抬到可写）、仍然保存（只能对话）。跑前清单也改成「本次成员只对话，不读写文件、不执行命令（照常可以开始）」，不再只写一句「工具：无」。只读团队现在允许声明只读工具，写与执行工具仍要求可写以上档位，权限门照常拦截。
- **记忆地图的日期格点一下就能跳到那天**：此前热力格只是装饰，点了没反应。现在点某一天会切到时间线并滚到该日条目；当前范围（近 7 天或近 30 天）里没有这天时，自动放宽到「全部」再定位。未来日期不再响应点击，也不显示手型。
- **设置页左侧导航可以用键盘走了**：导航项补了可聚焦与按钮语义，Tab 能走进去，Enter 或空格切页（空格不会顺带滚动页面），焦点环沿用列表项已有的样式。

### 变更

- **全站动效换成同一套语言，关掉也有交代**：此前各组件的过渡各写各的，时长、曲线、进出手感都不一致，而且普遍是「打开有动画、关掉瞬间消失」。现在统一四条曲线（进场快起慢停、退场慢起快走、颜色与折叠中段对称、落位回弹只给开关与宠物）与四档时长，弹层与遮罩、各类菜单、通知面板、命令面板、查找条、右面板抽屉与背衬、工具卡与思考行、团队卡与对抗卡、原生折叠详情、开关滑块都改成双向过渡，设置子页切换也改成旧页先淡出、退场结束再淡入；收起后还会把内部按钮请出 Tab 序与读屏树，不会 Tab 到一个看不见的按钮上。右面板收起时同时释放高度，聊天区与小羊不再瞬间跳一格。「减少动态效果」收束到一处总闸（动画与过渡压到 1ms、平滑滚动瞬时），页面内的平滑滚动也跟随系统设置。
- **运行中的停止键搬进输入栏，按下去有回执**：停止键从顶栏挪到发送键左侧，离输入框更近，不再要跨半屏去点；点下立刻变「正在停止…」并禁用（防连点），如果这一轮刚好已经自己结束，会说明「这一轮已经结束」并把键复原，请求失败也会说原因；新一轮开始时自动复位，不会卡在「正在停止…」。输入方式设为「引导」时，运行中的发送键会写「引导」而不是「排队」，悬停也说明这一下是把话补进当前这一轮，不会让人以为要等下一轮。
- **权限确认条的出现与收起有过渡，点下决策马上有回执**：确认条以前硬显示、硬消失，展开时聊天区被瞬间顶上去。现在展开与收起都平滑，长命令参数在条内滚动；只有你本来就在看最新内容（日志贴着底）时，新确认卡才把视图带到它面前，正在往上翻旧消息时不会被拽回底部。点下允许、总是允许、拒绝后三键立即禁用、被点那颗写「已提交…」，之后保持禁用等后端确认；请求本身出错会复原并提示——不再出现「点了没反应，不知道发出去没有」。
- **整屏页面里的操作结果改到右上角浮标**：设置、工厂这类整屏页面里，导出诊断包、撤销信任、删除备份的结果以前落在被页面盖住的提示条上，等于没提示。现在统一在右上角浮一张纸片，点 ✕ 关闭、按文案长短 2.4–8 秒自动收走，多行报错保留换行与长路径；和日程提醒同时出现时自动让开一行。
- **弹层更守规矩：焦点落在该填的地方，回车不会误伤**：打开弹层时若没有别的输入焦点，先聚焦第一个可用的输入控件（没有输入框才落到取消），不用先点一下才能打字；弹层里按回车直接提交（输入法组字中、文本域内、按钮与链接上的回车不拦，按钮上的回车仍归按钮自己）。删除、清空、移除、撤销信任这类确认的确定键变红，默认焦点放在取消——想删东西得多走一步，误按回车不会删。保存失败、恢复失败的错误就地显示在弹层里并带上后端原话，弹层不消失，填过的内容还在。
- **侧栏的会话搜索与列表不再自己跟自己打架**：搜索现在同时查消息与标题，并跨所有项目——以前标题里明明有这个词却搜不到；结果带项目名与工作目录，同一个会话按 id 去重、消息命中排在前面。点开某个结果即退出搜索回到正常列表，晚到的旧搜索结果直接丢弃，快速改词不会闪回上一次的结果。标签过滤没有命中时自动解除，不会留下一列空白又找不到回全量的入口。单个或批量恢复已归档会话失败时，条目留在原地、按钮可以再点，成功几个也说得清。切换项目的三处入口（其他项目列表、分组视图、搜索结果）统一走同一个函数，切换提示与面板刷新不再各写一份；切项目时发送键的复位只改文字、不重建按钮，纸飞机图标与窄屏纯图标态都保住了。
- **「删除项目」说清是彻底删除，并给出会话数**：项目行的 ✕ 提示、确认框标题与确认键统一成「彻底删除项目」，正文写明含 N 个会话、不可恢复，数字在点开时现取；同时指回设置页那个可恢复的「移除」，两个动作的区别一眼能看见。
- **日程：撞在一起的并排显示，推迟十分钟可反悔，周视图不再自己跳回顶部**：同一时段重叠的日程改为按列并排（互不重叠的仍占满整列），一眼能看出这几件事撞了；「推迟」改为「推迟 10 分钟」，开始与结束一起后移（原本没有结束时间的只移开始），完成后横幅原地留「已推迟 10 分钟 · 撤销」，10 秒内可撤回原时间。周视图重建时保住原来的滚动位置，首次打开或换周则滚到今天上方；这一周没有今天时留在顶部。
- **定时任务与流水线列表的状态更新不再把整张表推回顶部**：列表重建前记住滚动位置、画完写回，同一批条目与顺序没变时原地复用没变的行，只有增删条目才整表重画。启停按钮改用与片段列表同一套自绘图形，这一格宽度锁住，任务启停时整排图标不会左右跳。新建编排节点不再默认勾「依赖上一节点」，默认并行，提示改成「要串行才勾选」。
- **设置 · 模型服务：不再「填了半天白切一次」，没配 Key 也不会白点**：当前服务有未保存的改动时，切到别的服务或设为默认会先问——可以先保存再切换（保存失败就不切，填的内容和错误一起留着），也可以放弃改动，Esc 与点遮罩算取消。没有配 API Key 的服务，「切换使用」与「设为默认」直接禁用并提示先填 Key，不会点进去才报错。
- **设置 · 子代理、MCP 与技能：开关即时生效，表单不再静默丢字段**：子代理总开关拨一下就保存（就地显示状态，失败把开关拨回；数字不在合法区间时只存开关，不把写错的数字一起存死），工具勾选项显示只读、写入、高危徽章，长描述进悬停提示。MCP 导入遇到同名服务时不再写一行状态就关窗，而是自动勾上「覆盖同名服务」，弹窗与粘贴内容都留着，再点一次导入即可；手动添加时只填命令就收起地址与请求头、只填地址就收起命令与参数，命令与地址同时填、或只填请求头不给地址会被拦下（后端本来就会静默丢掉这半边）。技能列表与 Mods 列表重画后保住滚动位置与焦点，拨开关不再把长列表弹回顶部。
- **协作模板编辑器：切类型不丢设置，切换与关闭先问一句**：团队模板切到圆桌或对抗再切回来，每个角色的需求与团队级工具名单按角色原样恢复（以前一律被清成只读与空工具，来回切一次等于重填），模板已存的其他限额也不会被切类型顺手清零。编辑器有未保存改动时，换另一张模板、新建或关闭都会先确认，同一张模板重开直接接着草稿。保存与校验结果显示在编辑器标题下（「✓ 已保存」或「✗ 保存失败」），校验失败会滚到并聚焦到出错的字段，不再只往画廊上方写一行、还把编辑器的保存提示擦掉。
- **接力双屏不再覆盖你正在打的字**：主屏、副屏、总任务三格只在换了一对会话（或明确重置）时回填，没有配对时完全不写，草稿留在输入框里；「下一轮附言」仍按后端消费即清空的原语义。轮次列表重建时保住外滚与每轮详情的内部滚动，状态更新内容没变就只更新「共 N 轮」计数、不重画，高频刷新不会把正在读的那一轮拽走。
- **协作页与团队入口的数字有了解释**：侧栏「协作」角标悬停会说明这是「N 支团队在场（常驻登记的 + 本会话进行中的）」，空态补一句「另有 N 支常驻团队」，与角标同一份数字，不再有一个没有出处的小圆点。快速开始只列团队模板（最多 6 张），没有团队模板时指路输入框的「协作」菜单，模板多了给「查看全部（N）」。
- **设置 · 高级、关于与数据：拨一下就保存，结果看得见**：工作目录限制、系统级定时等安全开关改为拨动即保存（状态就地显示几秒，失败把开关拨回）；运行参数、热键、网络、钩子、终端、保留天数、数据库整理这些卡片成功后统一写「✓ 已保存（下一轮起生效）」这类回执，整理数据库有释放空间时给出字节数。撤销信任、恢复备份失败时错误留在弹层里显示后端原话（例如「还有会话正在运行，先停止（Esc）或等它结束再恢复」），按钮可再点。清理与清空表的确认框写明表名与条数（「删除『X』中 30 天前的记录（该表现有 N 条）」），清空按钮标红。已归档会话的「全部删除」跟随当前筛选与排序，按钮写「删除筛选的 N 个」，只删你看见的那些。
- **记忆地图的加载与失败都有交代**：打开先显示「正在装配记忆地图…」，快速切换范围时晚到的旧响应直接丢弃；加载失败回到空态，并把原因写在当前视图里，不会停在上一张图上让人以为已经是最新。候选信息点「忽略」前会先确认一次（忽略后同类信息不再向你提出、这条也会丢弃），手滑不会把还想留的线索丢掉。
- **对话里读长回答更稳**：流式光标改由样式生成（正文容器带一个类），定稿时随类消失，气泡高度不再因为光标占一整行而在最后一刻矮一行；逐字淡入的错峰从最多 600ms 压到 30ms 以内，并与重画间隔配套，长回答不会播到一半被下一次重画拦腰截断。自己发的图片点一下就在原气泡里放大、再点收回，不再另开一个浏览器标签。

### 修复

- **分组视图组头的 ＋ 回到行最右，运行巡检回到运行中心顶部**：分组视图里项目组头没有
  行尾时间标签，却沿用了会话行给时间预留的 72px 槽位，于是 ✕ / ＋ 被钉在离右缘一大截的
  位置、项目名被挤成「e..」；现在组头不再吃这段预留，＋ 与经典视图项目行落在同一条竖线上。
  设置 · 运行中心的「运行巡检」此前沉在几十条运行记录下面，要一路滚到底才看得见，
  现在排到列表上方；巡检完成后的提示也随之从「已更新到下方」改成「已更新到卡片里」。
- **长表单弹层不再顶满整屏**：定时任务、编排、子代理编辑这类字段多的弹窗此前没有
  高度上限，窗口不够高时整层靠遮罩滚动——标题被滚出视口，底部的取消 / 确定要一路
  滚下去才够得着（定时任务弹窗在 1080p 窗口下几乎占满屏高）。现在通用弹窗框限制在
  视口内，标题与底部按钮固定、正文区自己滚（归档弹窗原有的固定尺寸不受影响）；
  定时任务弹窗另做了压缩：服务 / 模型、频率 / 间隔并排两列，三段长说明收进可展开的
  「运行说明与安全须知」，同一窗口下框高少约三分之一。顺带修掉正文区可滚动后新暴露
  的两处小问题：换弹窗时滚动位置会接着上一个（现在从顶部开始）、校验报错可能落在
  可视区外（现在自动滚到眼前）。预授权工具表的权限徽章改为贴所在格右缘：原先跟在
  变长的工具名后面，同一列里只读 / 写入 / 高危的起点随名字宽度漂移，看着是锯齿。
- **拖动右面板调宽不再落后于指针**：新的宽度过渡在拖拽中没有被关掉——关过渡的规则只认横向拖拽，而右面板按轴向判定时被误判成纵向，快速拖动时面板最多落后指针 108px。现在按「拖宽度就都算横向」统一判定，拖动跟手，松手后的宽度过渡照旧。
- **输入法组字时按 Esc 不再顺手停掉正在跑的这一轮**：中文输入法组字中按 Esc 本来是取消候选，以前这一下会一路传到全局快捷键、把正在跑的一轮停掉——字还没打完，回答先停了。现在组字中的 Esc 直接交给输入法，与回车已有的判定同一口径。
- **点了停止之后不再假装还在写，也不再道喜**：停止后实时视图里的助手消息仍带着流式光标（末尾 ▍ 一秒二闪），宠物同时弹出「搞定啦！」，看着像还在生成。现在停止路径会摘掉流式态、正文照常落「…（已停止）」，宠物只在一轮正常完成时撒花，主动停下的不算跑完。
- **运行中心不再出现「已完成」配「正在执行 read_file」**：完成、失败、取消时会一并清掉进度详情，「正在执行 X」不会跟着终态留下来。这一条只保证新一轮正确，升级前写在 runs.json 里的旧记录不迁移，仍可能带着旧文案。
- **窄屏运行态不再把模型名挤成「..」**：停止键搬进输入栏后，390 宽下模型那个小胶囊被压得放不下内置箭头。现在它有最小宽度保护，运行中也能看到完整图标与箭头。
- **切主题时整页一起换，不再「底子先硬跳、零碎细节慢慢跟」**：页面底色、侧栏、顶栏、聊天区、输入栏、设置卡、聊天标签这些大面积容器在切换时一起做 200ms 的颜色过渡，根元素上的渐变底用一层旧地面淡出补成过渡；窗口一过就摘掉，平时不给全站挂过渡（给每个元素都挂会让首帧等 0.6 秒才画出来）。五套浅色主题的次要文字色一并压深到与底色对比度 4.5 以上。
- **设置页搜索浮层与搜索框对齐了**：窄屏下浮层右缘比搜索框多出 13px，看着像错位；现在贴搜索框右缘展开，宽度收在 320px 内，不推出视口。
- **手机档的会话标签能分清是哪个了**：390 宽下四个标签都只剩「帮…」，触屏又没有悬停提示，标题相同的几个会话完全无法区分。现在窄屏标签行首显示序号，桌面端不显示。
- **停用最后一个服务后，「已停用的服务」与恢复入口还在**：服务清单为空、或当前页签没有可显示的服务时，渲染会提前返回，连带跳过这一整块——停用最后一个服务后恢复入口跟着消失。现在这几种情况都会照常画出「已停用的服务」，被停用的服务随时找得回来。

## [2.7.3] - 2026-11-23

### 修复

- **应用内更新跨重启续传**：下载目录原先只在进程内缓存（`_update_dirs`），
  关掉应用再打开会新开随机目录，`.part` 不再复用——弱网下（GitHub Releases
  直连实测约 20KB/s）一份 44MB 安装包要 40 分钟，重启即清零，表现为「根本
  更新不了」。现在随机目录里写版本标记，重启后按标记找回带同版本 `.part`
  的目录继续 Range 续传；目录名仍是 128 位随机串，被抢占的目录只会被当作
  已下载前缀，最终整包 sha256 对不上就丢弃（sha256 / MZ 头 / 体积上限三道
  防线与硬编码更新源不变）。

### 变更

- **文档检索进程内缓存（重复查询不再重读库与重分词）**：search_documents 的检索
  路径原本每次查询都把全部 chunks 从 sqlite 索引库载入并重新分词（BM25 语料侧
  统计），同一文档库连续追问时纯属重复。现在按「库文件 stamp（大小 + 修改时间）」
  缓存成进程内状态：分块行与 BM25 语料统计命中直接复用，向量判定仍每查询现算；
  任何写库（含绕过引擎直改库文件）都会改变 stamp 使整库自然换代，写索引路径
  落盘后再显式失效一次，兜底修改时间粒度粗的文件系统（FAT 2 秒）。命中时的
  打分与 retrieval.py 通用打分逐行对齐（契约测试钉住逐 float 相等），同一查询
  结果与改前逐字段一致；LRU 上限（4 库 / 32 条语料）防长会话与测试进程攒
  过期条目。
- **工程质量：本批内部契约与测试守卫**：工具注解契约——`test_tool_annotations.py`
  新增「READONLY 但 read_only_hint=False」6 处有意设计的白名单（clipboard_read、
  todo_write、memory_write、schedule_write、pipeline_write、spawn_agent，各与工具
  定义处代码注释一一对应），并加双向机械守卫：未登记的不一致即红，白名单条目
  不再对应真实不一致也红；未改任何工具注解值。协作去重——散落在圆桌 / 对抗 /
  团队的共享小件（草稿截断、成员规格、重试通知文案）收敛进新建
  `core/collab_common.py` 单一来源，通知文案按主体逐字断言（「圆桌成员」/
  「对抗」），对抗模块不再依赖圆桌模块。后端杂症——协作模板画廊的计数直取
  库内 `skipped` 字段，去掉多余防御；检查点落盘失败从静默改为记 WARNING 日志
  （含检查点 id 与原因，仍返回失败、内存副本保留，行为语义不变）。契约测试——
  新增事件 kind 契约：从 events.py 反射的全部 34 个事件 kind 与前端字面比较
  逐一对照，豁免条目须登记写实理由并有防过期守卫；index.html script 清单审计
  由手抄 9 项改为运行时解析派生（现 23 项）。
- **工程质量：成员文本轮收敛共享运行时 `core/member_runtime.py`**：圆桌的
  成员轮与融合轮、对抗的文本轮原是三份逐字级近重复的「流式收集 + 用量归集 +
  超时 + 瞬态重试 + 取消保文本」骨架（差异仅称谓、用量口径、取消协议与预算
  策略），现收敛为 `run_member_text` 单一实现，差异全部策略化进
  `MemberTurnPolicy`，per-provider 信号量、fail_counts、辩论调度等模块特有
  逻辑留在各自调用侧；团队与接力经设计复核裁决暂不迁移（团队消费
  `agent.run_turn` 事件流、骨架不同源；接力的部分文本不落库是 CAS epoch
  原子性的一部分），用户可见行为逐点不变——既有圆桌 38 条与对抗 28 条测试
  零改动全绿，新增运行时行为断言 22 条（流式收集、超时截断、取消保文本、
  重试仅在未吐内容时、用量双口径、预算透传/落 error 双策略）。
- **权限门判定收敛单一决策源 `security/decision.py`（渠道门取严闭合）**：
  needs_confirm（并发只读批收集期预检）与 authorize（串行真正授权）原本各自
  维护一份手写判定序，靠注释与对照测试钉住同步——历史上已漂过两次
  （memory_write 事故 FINDING 2 的引擎主目录守卫、出站密钥审查 H1 的
  READONLY 预检）。现在两函数都改为消费新建 `security/decision.py` 的同一份
  纯同步 `decide()`（ALLOW / CONFIRM / DENY 三档；reason 机读码只进日志与
  测试，不进 PermissionRequest 事件流，前端契约不变）：needs_confirm 只做
  「结论 ≠ ALLOW」的布尔投影，authorize 只消费结论落预拒绝 / 确认卡 /
  白名单记账，两函数对调用方的签名契约不变，结构上不可能再各写各的。
  统一按分歧取严落地，用户可见变化如实列三条：渠道会话闭合档位旁路——
  桌面端「自动允许写入 / 完全访问」档位不再同步写到渠道门上，渠道门的批
  预检覆写为只认「渠道 authorize 也认的纯只读放行」，其余一律断批回串行
  由渠道门 authorize 裁决；此前桌面开完全访问或渠道门被白名单点亮后，
  memory_write 这类名义只读的调用会在渠道会话的并发批内零确认直执行，
  而串行 authorize 本会给确认 / 拒绝。批预检判定域取严——出站密钥扫描扩到
  全部安全级（旧版只扫名义只读候选；当前批收集只收只读候选，此条是防
  「预检与授权再漂移」的取严兜底）。判定序统一取 authorize 序——出站密钥
  预拒先于 Mods 收紧声明，既命中收紧又含已知密钥的调用稳定落「已拦截」
  而非确认卡。新增 `tests/test_gate_decision_sync.py` 82 用例钉三读同源
  （decide / needs_confirm / authorize 等价矩阵、十四门形态 × 只读候选跨门
  等价、force 旗标全域、上述取严回归与 memory_write 事故回归），既有权限门
  测试零改动全绿。
- **工程质量：天气服务迁出 core、内置工具注册收敛单一清单**：其一，
  `core/weather.py` 整体迁至新包 `integrations/weather.py`（git 重命名，
  内容零差异），新建 `integrations/` 定位为「只依赖引擎基础设施出网、
  不参与 Agent 循环」的外部服务薄客户端包，与 core/ 平级；活引用仅工厂
  懒导入与测试导入两处改路径，WS 方法名 `factory.weather` 与 config 键
  不变，用户无感。其二，`tools/__init__.py` 的内置工具注册原本三处手工
  同步（import 块、default_tools 函数体、__all__）外加一处平行名单
  COMPUTER_TOOL_NAMES，收敛为单一 `_TOOL_SPECS` 清单（31 条，顺序与改前
  构造顺序逐位一致，档位写错直接 ValueError 拒绝构造）；default_tools()
  改为按档位过滤、按注入标记构造的机械循环，COMPUTER_TOOL_NAMES 与
  __all__ 的工具类名由清单派生——新增工具漏改一处即静默缺席的问题在
  结构上消除，注册结果与改前一致（DEFAULT_TOOLS / CONTROL_TOOLS 契约
  测试零改动全绿）。
- **工程质量：except 静默吞错收窄（29 处补留痕，失败语义不变）**：审计点名的
  「吞错即无声」位点逐处收窄——降级 / fail-open 行为一律保持原样，只把
  「发生过什么」从无声变成可查，排障不再靠猜。出站密钥防线 3 处：权限门
  扫描故障（`egress_scan_failed`）、mcp.json 读障（`egress_mcp_json_failed`）、
  config.toml 读障（`egress_config_failed`）由静默降级改为 obs 告警——「防线
  为何整轮静默」「凭据面为何从已知密钥表消失」可查；mcp.json 不存在是
  「从未配置过 MCP」的常态，不算降级、不告警。写租约 2 处：引擎执行与面板
  保存的领取失败（`lease_claim_failed`）——本次写入失去并行冲突协调不再
  无声，仍照常执行 / 保存。能力装配 2 处：联网搜索、画图配置解析失败
  （`capability_resolve_failed`）——此前配错即工具静默消失，模型只会说
  「工具不存在」。自动化运行账本收敛单一契约：RunLedger 的 start / finish /
  skipped / progress 改为内部「warning 留痕后吞错、返回 None」（记账失败不拦
  任务，取消照常穿透），调用侧 8 处冗余静默 try 撤除，团队用量入账与失败
  回写 2 处补告警——「账本为什么没这条运行」可查。其余各 1–2 处：自动归档 /
  保留策略巡检循环（单轮失败留痕、巡检继续）、渠道停止（单个渠道停不掉不再
  无声，飞书残留长连接可查）、CLI 无人值守用量记账 2 处（debug 留痕，token
  数随日志留底，成本报表缺数可发现）、运行快照写失败（debug，崩溃恢复
  线索）、启动清扫、全局热键保存——热键是 29 处里唯一从吞错改为报错的
  （按开机自启同口径给前端可读错误；降级事实不变，只是不再谎报成功）。
  安全路径另加一处可观测性：凭据加密降级（Windows 上 DPAPI 不可用或加密
  失败时凭据按明文落盘）原先只留日志，现在进程内点亮降级标记，设置 ·
  高级「安全与后台」卡亮「凭据未能加密」提示（本次页面会话内可关闭，引擎
  重启前刷新后仍再现），「已加密」用户不再被静默降级；非 Windows 明文是
  平台基线，不点亮。各收窄点均有 caplog 行为断言锚定（失败照旧发生 +
  日志字段逐项核对）。Top 20 中 3 处本轮未动（收窄需改失败语义，按
  「语义保持」纪律跳过留档）：gate.py:1427 与 mods.py:1142 的 Mods
  确认面 fail-open（Mod 异常时用户收紧的确认要求静默失效）、
  store.py:3174 的 usage_today 预算告警 fail-open（库异常当天预算
  告警永不触发）——均为安全/预算路径语义变化，留待单独评估。
- **工程质量：内置工具清单完备性契约**：新建 `tests/test_tool_specs_completeness.py`，
  用 `Tool.__subclasses__()` 全量收集（pkgutil 导入 tools 包全部模块，显式导入
  子代理 / 团队 / Mods / MCP 四个工具定义点，按模块前缀滤出 skysheep 生产
  命名空间、滤掉抽象中间基类）得到 45 个具体工具类，与 `tools/__init__.py`
  的 `_TOOL_SPECS` 两头比对：新工具漏登记即红、清单僵尸条目即红、白名单
  过期即红。查实当前没有漏登记的真实工具——45 个中 31 个已在清单，其余
  14 个均为装配点构造注入或运行期动态包装（技能加载、流水线写、子代理
  三件套、Mods、MCP、团队总管七件套等），逐条以类对象为键登记白名单并写
  实理由；`tools/__init__.py` 一字未动。另有 4 个哨兵用例（ReadFileTool /
  LoadSkillTool / TeamAssignTool / MCPTool）钉住四种「类进入
  `__subclasses__`」的导入路径，防收集断链后完备性检查假绿。
- **工程质量：前端事件 kind 常量出仓（`static/app-events.js` 单一来源）**：前端
  app.js 的 48 处引擎事件比较（handleEvent 的 case 标签与相等判断、重放缓冲、
  事件流恢复、子事件渲染等）全是裸字面量——拼错一个字母只会让分支静默不命中，
  此前只有上一批加的事件 kind 契约做「引擎反射 ↔ 前端字面」扫描对照，没有任何
  东西保证字面本身写对。现在把这层关系升级为生成物：新增
  `engine/tools/gen_frontend_events.py` 反射 events.py 拿全部 34 个事件 kind
  字面值，生成 `static/app-events.js` 的 `AP_EVENTS` 冻结常量表（NAME =
  kind.upper()，按 kind 字典序，产物提交入库、不含时间戳），app.js 的 48 处
  比较全部改为查表引用；生成器自带防呆（事件类缺 Literal 字面默认值、kind
  重复、数量低于下限 30 一律抛错拒绝生成）与 `--check` 模式（EOL 归一化逐字
  比对，不一致打 unified diff 退出 1）。事件 kind 契约测试从 2 用例增至
  4 用例、断言只增不减：盘上产物与引擎反射双射 + 逐字新鲜度比对（忘重跑生成
  即红，报错带 diff 与重跑命令）；前端裸字面量禁令（引擎 kind 谁写回谁红，
  误伤边界写进 docstring、优先修命名不开豁免清单）；既有覆盖对照与 ALLOWLIST
  防过期守卫原样保留（豁免条目 turn_started 及写实理由不变，命中集从
  「字面三形态」扩为「字面 ∪ AP_EVENTS 引用三形态」，表外引用即拼错常量名
  直接红）。配套登记四处：index.html 尾部 script 块第一个标签挂 app-events.js
  （先于 app.js 加载，同 app-minimap 先例）、app.py `_no_store_static` 加该
  路径、sw.js SHELL_URLS 加一项并递增 SW_VERSION（v137→v138）、
  test_frontend_wiring 的 before_app 清单登记；打包零改动（spec 按目录整收）。
  既有测试锚点只换锚不削弱：test_frontend_wiring 三处 case 段锚与 test_ui_prefs
  的正负锚全部换成常量形态，段内断言原样。用户可见行为零变化：48 处全部是
  行内单 token 等价替换（`case "x":` → `case AP_EVENTS.X:`），分支逻辑 / 顺序 /
  兜底未动，DOM / 文案 / CSS 零改动；后端直接广播的非引擎 kind
  （update_progress / relay_pair_* / session_updated 等约 22 种）不经
  events.py 事件类，不进本表、前端分支保持字面量，广播 kind 出仓属后续批次
  （产物头注释与契约测试均写明）。
- **工程质量：协作卡片渲染整簇拆出 `static/app-cards.js`（前端拆分路线图第 2 批）**：
  app.js 的协作卡片区段自成一体——圆桌 rt* 簇 13、对抗 adv* 簇 26、团队 tc* 簇
  53 共 92 个顶层符号（含历史回放卡），只被事件分发与协作入口在运行期调用，
  却在单文件里占着 2300 多行。本批整簇原子搬入新建 `static/app-cards.js`
  （2358 行 = 6 行文件头 + 2352 行逐字平移，符号保序、逻辑一字未改），app.js
  由 20039 行降至 17689 行；共享助手 fmtTokens 是唯一例外、按设计留驻 app.js
  （任务页签与工厂视图也在用）；顶层语句块里唯一引用搬家符号的 window
  resize 接线（圆桌对照卡断点重排）随簇迁移——搬前扫描仅此 1 块、搬后为零，
  所以本批一处 typeof 守卫都没加（不同于 app-collab.js「app.js 侧调用一律带
  守卫」的形态），改以常驻断言闭环：新增
  `test_app_cards_movers_and_appjs_top_level_clean` 钉三条不变量——92 符号在
  bundle 里恰好各声明一次且都在 app-cards.js（搬丢即调用点白屏、搬错文件即
  重名静默覆盖，从此是红灯）、fmtTokens 必须仍在 app.js、app.js 顶层语句块
  零搬家符号引用（要新增顶层接线就搬进 app-cards.js，或经评审改断言，不开
  静默豁免）。配套登记：index.html 尾部加载顺序定为 app.js → app-cards.js →
  app-collab.js → app-teamroom.js（团队室页签复用本文件的 tc* 渲染系，
  `test_team_room_tab_wiring` 顺序断言从两链加强为三链，app-teamroom.js 文件
  头注释同步改指）；app.py no_store 集合登记该路径；sw.js SHELL_URLS 加一项
  并递增 SW_VERSION（v138→v139）；test_frontend_wiring 的 after_app 清单登记。
  app.js 卡片区段两端各留一行指路注释。剩余的协作发起区（setWorkMode /
  showCoopMenu 等）留待第 3 批续搬进同一文件，本批不动。用户可见行为零变化：
  纯移动不改逻辑，DOM / 文案 / CSS / 事件契约零改动。
- **工程质量：聊天与流式渲染两板拆出 `static/app-chat.js`（前端拆分路线图第 3 批）**：
  app.js 里还压着两段自成一体的渲染——会话标签 / 贴底跟随 / 输入区会话记忆的聊天
  渲染板（34 个顶层符号）与用户气泡到轮末定格的流式渲染板（8 个），共 42 个顶层
  符号。本批整段原子搬入新建 `static/app-chat.js`（774 行 = 8 行文件头 + 聊天渲染板
  + 1 行分隔注释 + 流式渲染板，符号保序、逻辑一字未改），app.js 由 17689 行降至
  16928 行，两板原位各留一行指路注释；fmtTokens / addNotice / 历史渲染系 / 页签
  拖动 / 分屏 / 侧栏按设计留驻 app.js（跨区共用或属后续批次），jump-bottom 跳转
  接线与 persistSessionTabs._last 两条顶层语句随板迁移。与第 2 批（app-cards.js）
  的关键差别是加载方向反过来：app-chat.js 必须先于 app.js 加载——app.js 顶层就
  值引用 chatBox（scroll 监听接线），启动调用 updateCoopHint 又经 activeTab 读
  协作模板名，let/const 的 TDZ 让 typeof 守卫彻底无效，先载是唯一干净解；而
  app-chat.js 顶层只依赖 DOM 与 app-minimap.js（mainMinimap 实例），自包含，
  运行期对 app.js 助手的调用全在事件回调里解析。所以本批一处 typeof 守卫都没加，
  改以常驻断言闭环：新增 `test_app_chat_movers_and_appchat_toplevel_clean` 钉
  三条不变量——42 符号在 bundle 里恰好各声明一次且都在 app-chat.js（搬丢即调用点
  白屏、搬错文件即重名静默覆盖，从此是红灯）；globalProviderName 一行内含
  globalModelName / globalSupportsVision 两个同句名字（顶层声明扫描只捕行首名），
  整行由行级断言钉在 app-chat.js 只增不删；app-chat.js 顶层语句块零「app.js 独有」
  引用——本文件先于 app.js 执行，顶层引用 app.js 的声明会在加载期直接 TDZ 白屏，
  要新增顶层接线就搬进 app-chat.js 或经评审改断言，不开静默豁免。配套登记：
  index.html 加载顺序定为 app-minimap.js → app-chat.js → app.js（app-chat.js 顶层
  就 new 主栏 minimap 实例，app-minimap.js 行注释同步改写）；app.py
  `_no_store_static` 登记该路径；sw.js SHELL_URLS 加一项并递增 SW_VERSION
  （v139→v140）；test_frontend_wiring 的 before_app 清单登记，既有断言零改动；
  app-proc.js 与 app-minimap.js 文件头注释把搬家符号的来源改指 app-chat.js。
  侧栏区留待下一批续搬进 app-sidebar.js（测试注释已登记平行名单接续方式），
  协作发起区（setWorkMode / showCoopMenu 等）仍留驻 app.js。用户可见行为零变化：
  纯移动不改逻辑，DOM / 文案 / CSS / 事件契约零改动。
- **安全：Mods 收紧档的逐次确认在 Mod 查询异常时不再静默失效（改为需要确认）**：
  「吞错收窄」条目留档的 Mods 确认面 fail-open 按用户拍板取严收口。原本 Mod 查询或
  回调抛异常时两层兜底都回落「不干预」——用户在设置 · Mods 扩展里给某工具收紧的
  「逐次确认」会在 Mod 自身坏掉的会话里静默失效，调用照常自动放行（连「完全访问 /
  整工具白名单」的放行门也照放不误）。现在两层同步取严：gate.py
  `_extra_confirm_required`（外层，门对回调的调用兜底）与 mods.py
  `ModManager.extra_confirm`（内层，`requires_confirm` 查询）查询 / 调用异常一律按
  「该工具要求确认」处理——判定不了就当 Mod 点了名，多确认一次无害，漏确认不可逆；
  两层旧注释「查询失败按不干预 / 绝不影响门原判定」同步改写。连带加固：authorize
  确认卡的 `describe_confirm` 说明查询失败只丢展示行、落通用文案「Mods 收紧声明
  命中：该工具被要求逐次确认（设置 · Mods 扩展 可查看）」——取严后说明端同样可能
  坏，说明行丢展示不能把确认卡本身炸掉。decision.py 未动——needs_confirm 与
  authorize 都经 decision.decide 消费同一份兜底，取严后两边天然同结论（READONLY
  短路也被压住）；新增三读一致与两层各自独立的取严回归用例钉住（只改一层、
  另一层突变即红）。边界：正常路径（Mod 查询无异常）判定逐字不变——命中收紧
  声明仍把自动放行降级为逐次确认，未命中仍按门原判定走；Mods 功能关闭不是
  异常路径，仍按「不干预」；既有用例中「抛异常视为不干预」的锚点随口径改写
  （False / None 仍钉「不干预」），异常路径另立用例。
- **安全：当日用量统计在库异常时不再静默记 0（取严），预算告警改为触发**：
  「吞错收窄」条目留档的 usage_today 预算告警 fail-open 按用户拍板取严收口。原本
  `store.usage_today` 查询异常静默回落 0——用量库坏掉的当天预算告警永不触发
  （0 用量永远不会越线），用户对「今天到底花了多少」也毫无线索。现在签名改
  `int | None`：查询失败回落 None 并记 WARNING 日志留痕；消费侧按职责分两类口径。
  预算告警取严——`_check_budget_alerts` 把 None 按已越最高档处理：推一条「今日
  token 用量读取失败」告警（数字栏如实写「未知」，不编一个 0，也不谎称「继续发
  会被护栏拦下」——护栏在用量恢复前仍按放行走），并按既有「同日同档最多一条」
  口径认领最高档防重发；白天真实用量发过低档后库才坏掉的，未知仍补推最高档。
  护栏类保持原「读不到按未越线放行」——send() 每日预算护栏与团队预算钩子显式判
  None（坏仪表不停对话 / 团队，文档化语义零变化，顺带防 None 参与比较炸
  TypeError）；展示面透传空值——用量页 today 字段库异常时发 null（前端既有
  `r.today || 0` 兼容，显示不变），运行巡检总览显式按 0 展示（原靠异常兜底）。
  边界：正常路径完全不变——当天有真实数据时返回值、告警分档、护栏判定与展示
  均与改前一致（既有 test_usage_today 等用例零改动），新增 None 回落留痕、
  「未知」告警防重发与「先真实低档后未知补最高档」回归用例。
- **工程质量：侧栏整板拆出 `static/app-sidebar.js`（前端拆分路线图第 3b 批）**：
  app.js 的侧栏分区自成一体——经典视图渲染 / 折叠窄栏 rail / 无障碍键盘 / 分组视
  图 / 拖动排序状态机 / 会话搜索与消息跳转 / 会话操作菜单，共 66 个顶层符号 + 6
  条顶层接线语句（view-toggle / fold-all / 搜索框 / 菜单收起 ×2 /
  wireListDrag.active 初始化）。本批整簇原子搬入新建 `static/app-sidebar.js`
  （1458 行 = 7 行文件头 + 1 空行 + 1450 行板体逐字平移，符号保序、逻辑一字未改，
  板体与原区段逐字节一致），app.js 由 16928 行降至 15481 行，接缝留两行指路注释
  （写明「弹层四件套被本文件加载期取值引用，留驻 app.js」的 tail 裁决）。加载期
  可达性按设计复核：app.js 对 66 符号零加载期引用（区段外 42 个命中块逐一复核——
  wireListDrag 三处接线全在回调体、initUiPrefs 的搬家符号引用全在首个 await 之后、
  顶层同步调用仅 initUiPrefs() 一处），互调全在事件回调运行时解析，所以本批一处
  typeof 守卫都没加，改以常驻断言闭环：新增
  `test_app_sidebar_movers_and_toplevel_clean` 钉三条不变量——66 符号在 bundle 里
  恰好各声明一次且都在 app-sidebar.js（搬丢即调用点白屏、搬错文件即重名静默覆盖，
  从此是红灯）；app-sidebar.js 顶层语句块自包含（第 3 批用例 ② 同款 union 口径：
  只准引用本文件声明 ∪ 先载文件声明，顶层引用后载绑定即 TDZ 白屏，要新增顶层接线
  就搬进本文件或经评审改断言，不开静默豁免）；弹层四件套仍声明在 app.js——app.js
  顶层有 `modal-cancel.onclick = hideModal` 的加载期取值引用，被「顺手整理」搬进
  after_app 模块即白屏，把 tail 裁决从一次性结论升级为常驻不变量。配套登记：
  index.html 在 app.js 标签后加注释 + script 标签（加载顺序 app.js →
  app-sidebar.js → app-cards.js）；app.py `_no_store_static` 带分区注释登记该路
  径；sw.js SHELL_URLS 加一项并递增 SW_VERSION（v140→v141）；
  test_frontend_wiring 的 after_app 清单登记（首项），唯一跨界切片
  （test_ui_prefs 的 showSessionMenu 区段）改为直读 app-sidebar.js、断言文本不变；
  打包零改动（spec 按目录整收）。用户可见行为零变化：纯移动不改逻辑，DOM / 文案
  / CSS / 事件契约零改动。
- **工程质量：THEMES 表出仓 `static/app-themes.js`（前端拆分路线图第 4 批）**：
  26 套主题的 `const THEMES` 纯数据表（id → 名称 + 深浅）此前埋在 app.js 主题区
  段，是 app.css 变量组、index.html 主题卡、remote.py 白名单、wintheme 色板等七
  处登记的对齐真源（test_theme_alignment.py 机械校验）。本批把表出仓为独立数据文
  件 `static/app-themes.js`（43 行 = 5 行自述头注释 + 1 空行 + 37 行原样平移单元
  ——表说明注释 / 同步注记 / `const THEMES`，纯数据、零顶层语句，逐字节与原文一致），
  app.js 原位留一行指路注释，再降至 15445 行。生成决策按设计裁决——生成器不随本
  批：出仓后表已不在 app.js，落点形态无先例、既有对齐测试已是等价护栏、单独生成
  收益窄，且本批的输入 app.js 自身正在搬家、批次边界干净；只做物理搬家 + 对齐测
  试演进，remote.py / wintheme.py / bootpages.py 零改动。对齐测试演进：
  test_theme_alignment.py 真源锚从 app.js 换到 app-themes.js（docstring 与
  assert 消息同步改写，解析逻辑、登记集合与 dark 派生一字未动；
  `_themes_from_app_js` 函数名沿用出仓前叫法并注明缘由——将来生成器 recipe 引用此
  名），新增 `test_themes_table_lives_in_app_themes_js` 落位断言：真源恰在
  app-themes.js 一处、app.js 不留副本（谁抄副本谁分叉名单，红灯）；
  test_frontend_wiring 的 before_app 清单登记（纯数据表先于 app.js 求值，零成本
  消 TDZ）。配套登记：index.html 插在 app-chat.js 与 app.js 之间（先于 app.js 加
  载）；app.py `_no_store_static` 在 app.js 条目后登记；sw.js SHELL_URLS 加一项
  并递增 SW_VERSION（v141→v142）；app.css「新增主题同步清单」③ 由 app.js 改指
  app-themes.js（该文件本批唯一改动行）；打包零改动（spec 按目录整收）。用户可见
  行为零变化：纯数据搬家，26 套主题逐字不变，全部消费点（xtermTheme /
  initUiPrefs 续体 / 主题系函数 / 两个「跟随系统」下拉 onchange / openPalette）
  都在函数体与回调内，加载期零顶层引用，DOM / 文案 / CSS 零改动。
- **工程质量：backend.py 按 Mixin 分批拆分批 1 开工（热身域：D5 前端服务面板）——
  SystemMixin 与 RelaySettingsMixin 解耦，工作区面板簇外迁
  `backend_parts/workspace_panel.py`**：backend.py 单体瘦身与 app.js 前端拆分同
  思路，第 1 批选前端服务面板域做热身——只动一处类声明与一个新文件，施工面最小，
  把施工法走通给后续 5 批当可复制模板（抽 HEAD 双拍快照 → 锚点断言 + 行号切片
  搬迁 → 函数内导入改层排查 → 重拍快照逐项 diff → 定向测试）。其一，解耦：
  SystemMixin 不再继承 RelaySettingsMixin——advanced.py 内 0 处 relay 方法调用，
  原继承纯属接线取巧；RelaySettingsMixin 改为 ServerBackend 基类列表的显式直接
  基类、紧随 SystemMixin，属性查找语义不变。其二，外迁：新建
  `backend_parts/workspace_panel.py`（527 行），`WorkspacePanelMixin` 承载设计
  点名的全部 17 个类成员（fs_read / fs_write / workspace_files、路径校验与
  扫描常量 _workspace_path / _validate_rel_path / _BAD_NAME_CHARS /
  _RESERVED_NAMES / SKIP_DIRS / MAX_FILES、提示词库播种 / 找回 / 润色 / 导入
  导出六件、内部辅助 _file_text_meta / _walk_workspace_files，实际搬移 484 行）
  与模块级内置提示词示例 `BUILTIN_SNIPPETS` 整块，方法体逐字保留；
  WorkspacePanelMixin 置于 WebtoolsMixin 之后（D5 分组、保序插入），backend.py
  由 9705 行降至 9228 行。backend.py 顶部保留
  `from .backend_parts.workspace_panel import BUILTIN_SNIPPETS`（noqa F401）
  re-export，`_dispatch_files.py` 与测试的 `from .backend import BUILTIN_SNIPPETS`
  引用面不变；仅被 fs_write 使用的 `leases` 导入与 textio 的 `encode_text` 随
  消费方迁出（textio 其余三个名字留守），已 grep 全仓 src / tests / tools /
  examples / evals 确认无人经 backend 模块引用这两个随迁名。其三，注记：D5 七
  文件（advanced / terminal / webtools / macros / data_retention / archive_mgmt /
  browser_data）文件头挂「D5 前端服务面板域」注记；terminal.py 按设计只加注记
  不搬方法——加 term / aux_histories 字段所有权与 aux_histories 双域写分区注记
  （D1 只写元数据、D5 写消息体）；backend.py __init__ 三处字段声明（term /
  aux_histories / _text_meta_cache）加所有权注记。其四，硬验证：git archive 抽
  HEAD 与工作区各真实 import 一遍，拍 dir(ServerBackend) 全属性集 / 完整 MRO /
  per-class vars / 模块顶层名四类快照逐项比对——dir(ServerBackend) 属性集 diff
  为空；MRO 既有类相对顺序逐位不变、唯一新增 WorkspacePanelMixin 紧随
  WebtoolsMixin；per-class 唯一例外是 SystemMixin 解耦后直继 object 自持
  __dict__ / __weakref__ 描述符（拆分前从 RelaySettingsMixin 继承），属解耦的
  结构副产品、实例行为无差异；backend 模块顶层除上述四个名字外零增减。施工已知
  例外一条：被迁方法体内 4 处函数内相对导入因包层级 +1 机械改层（`from ..tools.docs`
  / `from ..textio` ×2 / `from ..core.ignore` → 三点版），初跑定向测试即红
  （ModuleNotFoundError: skysheep.server.tools），改层后全绿——后续批次施工模板
  固化「新文件 `grep -n 'from \.\.'` 必须 0 命中（顶层三层与函数内都查）」。
  其五，契约测试：新增 `tests/test_backend_mixin_layout.py` 5 条——解耦关系
  （RelaySettingsMixin 不在 SystemMixin.__mro__、在 ServerBackend MRO 上紧随
  SystemMixin）、17 成员外迁落位（WorkspacePanelMixin.__dict__ 提供、主类
  __dict__ 不再自带、经 MRO 仍可达）、BUILTIN_SNIPPETS re-export 与新落点是
  同一对象、MRO 禁止新增重名遮蔽（既有唯一重名 respond_permission 白名单
  登记）、全部 Mixin 无 __init__ 施工纪律；既有测试断言未削弱，唯一锚点调整是
  test_write_leases.py 的 monkeypatch 目标随落点改名（backend → workspace_panel，
  被 patch 对象与全部行为断言不变，注释写明缘由）。用户可见行为零变化：纯内部
  结构重构，WS 方法、事件契约、权限门与前端零改动。
- **工程质量：backend.py 按 Mixin 分批拆分批 2（最大一片：D6 基础设施与迁移）——
  Whitelist / Skills / Trust / Subagent / SettingsIO 五个新 Mixin 外迁，
  backend.py 9228→7635 行**：沿用批 1 走通的施工模板（抽 HEAD 双拍快照 →
  锚点断言 + 行号切片搬迁 → 重拍快照逐项 diff → 定向测试）扩大切割面，
  59 个类成员行号校验后逐字切割、方法体逐字保留，`_dispatch_*.py` 与全部
  342 个 WS 方法注册表零改动。其一，外迁：新建
  `backend_parts/whitelist.py`（192 行，WhitelistMixin，白名单规则增删改查 /
  校验 / 导入导出 11 个方法）、`backend_parts/skills.py`（353 行，
  SkillsMixin，技能开关 / 装卸 / 扫描 / 草稿 / 会话保存 12 个方法）、
  `backend_parts/trust.py`（155 行，TrustMixin，11 个成员——`trust` 属性、
  trust.* WS 方法族与每轮对话起点的热路径 `recheck_trust_before_turn`）、
  `backend_parts/subagent.py`（264 行，SubagentMixin，子代理设置与定义管理
  8 个方法，`subagent_store` 字段所有权注记划归本域）、
  `backend_parts/settings_io.py`（804 行，SettingsIOMixin，设置导出 / 导入与
  整机迁移包导入侧 15 个方法 + SETTINGS_EXPORT_FILES /
  FULL_IMPORT_KNOWN_TOP 两个类属性；文件头注记与 migration.py 是同一安全
  模型的两半、必须同域——迁移红线「降防护不随包生效」两侧各实现一遍，
  改任一侧必须同批核对另一侧）。其二，接线：ServerBackend 基类列表 24→29，
  五个新 Mixin 带「D6 基础设施与迁移」分组注释作为整块插入、紧随
  RoundtableBodyMixin；import 面同步清理——skills.installer / draft /
  loader 整撤，security.trust 只留 WorkspaceTrust 供 __init__ 注解，
  RULE_KINDS / _is_arbitrary_exec_prefix / ProviderConfig /
  set_subagent_settings_in_config / BUILTIN_* / COMPUTER_TOOL_NAMES /
  record_audit / zipfile / date / write_bytes_atomic 随消费方撤出，均经
  grep 证明残留代码零引用。其三，注记：preferences / mcp / mods /
  providers / migration 五个既有 Mixin 文件头挂 D6 域注记（字段所有权
  mcp* / mods / mods_claude / _pending_mod_install；跨域只读点位照实
  登记——mods 217 / 284 两处与 migration 804 行读 `self._teams`，批 6
  收敛时统一；trust.* 信任门实现面已迁 trust.py，分发表不动）；
  STRING_PREFS 类属性按设计批 2 清单不动（仍留主类，preferences.py 经
  self 取用）；backend.py 原「# ---- 设置页 ----」节标头因唯一内容（子代理
  块）外迁暂成孤头，按最小 diff 保留，批 5 重排时处置。其四，施工中修复
  一处机械改层真问题：外迁方法体内 6 处相对导入在 backend_parts 包深度下
  解析错误（`from .. import support` 等指向 skysheep.server 而非
  skysheep）——双拍快照只 import 模块，顶层导入写错即红，函数体内延迟导入
  却盖不住；由 probe_export.py 走真实 WS 调用复现 data.export_full 报错后
  定位修正，施工模板固化「快照之外必须真实 WS 调用抽验」一层。其五，硬
  验证：git archive 抽 HEAD 与工作区各真实 import 一遍拍快照逐项比对——
  ServerBackend 全属性集（MRO 解析名集合）diff 为空；MRO 既有类相对顺序
  逐位不变，唯一新增五个 D6 Mixin 整块紧随 RoundtableBodyMixin。施工约束
  「不移动文件」：只从 backend.py 切出新文件，既有文件零移动、零改名、
  零删除（git status 无 R / D 条目），五个新件均为新增。其六，契约测试：
  `tests/test_backend_mixin_layout.py` 增批 2 契约——五新 Mixin 直继基类、
  59 个外迁成员逐一落位（新 Mixin `__dict__` 提供、主类 `__dict__` 不再
  自带、经 MRO 仍可达）、settings_io 原 3 处 `ServerBackend._xxx` 静态
  自引用改指 SettingsIOMixin 自身（同一实现 MRO 上仅此一份，新文件不得
  反向依赖宿主）、MRO 无新增重名遮蔽、全部 Mixin 无 __init__ 施工纪律；
  既有测试断言未削弱，patch 锚点随落点改名并沿用批 1 先例在测试内注明
  缘由（test_settings_io / test_data_migration 的 write_bytes_atomic /
  write_text_atomic patch 目标迁到 backend_parts.settings_io，
  test_skills_scan 的 LOCAL_SKILL_SOURCES 迁到 backend_parts.skills，被
  patch 对象与全部行为断言均不变）。用户可见行为零变化：纯内部结构重构，
  WS 方法面、事件契约、权限门与前端零改动。
- **工程质量：backend.py 按 Mixin 分批拆分批 3（D4 渠道与远端）——ChannelsMixin /
  RemoteMixin 归位挂域注记，零方法搬移，backend.py 7635→7688 行**：沿用批 1/2
  走通的施工模板做第三批；渠道与远端两簇在早前批次已整装
  `backend_parts/channels.py` 与 `backend_parts/remote.py`，本批按设计
  （§2.1）定为「归位」批——领域只落在文件头所有权注记上，实际搬移 0 行
  （纯注记与 docstring 批注净增 53 行），channels.py / remote.py 各在文件头
  挂一段 D4 域注记，方法体一字未动。其一，域注记：channels.py 文件头写明
  渠道域整装——channel.* 10 个 WS 方法全在本 Mixin（_dispatch_ops.py 注册）、
  渠道五字段所有权（channels / _channel_gates / _channel_names /
  _channel_last_chat / _weixin_login_channel）与跨域读写点照实登记（D1
  LifecycleMixin.delete_session 清登记残键、内核 _reload_agent_history 读
  _channel_names、_sync_team_gate 键式读 _teams）；remote.py 文件头写明远端
  域整装——15 字段所有权（令牌与访问留痕五字段 + ws_connections + 更新链路
  九字段）、ws_connections / token_generation / token_throttle 的 app.py
  记账语义（握手 append、断连 remove、世代快照、验令牌调 blocked /
  note_success / note_failure——记账在 app 侧调用，策略与留痕落点都在本域）、
  内核 snapshot 对 update_info / update_success / update_failure /
  _is_frozen 只读（boot 契约口径）。其二，三个小方法按批内决策留内核并
  注记：_remote_workdir / _remote_project_id / is_remote_project 不随
  RemoteMixin 外迁——三者被内核 _session_project / setup / history_sync
  消费，_remote_project_id_cache 是设计 §3.2 内核字段、is_remote_project
  在设计 §2.0 前门契约清单，外迁会把内核工作目录解析倒挂成对 D4 的依赖，
  docstring 加批注记写明归属依据。其三，backend.py __init__ 20 个 D4 字段
  逐字段所有权注记（更新链路 9、渠道 5、令牌与访问留痕 5、ws_connections 1），
  每处含消费方（RemoteMixin / ChannelsMixin 方法名）与跨域读写点（D1
  delete_session 清登记、内核 _reload_agent_history 读 _channel_names、
  app.py 记账、内核 snapshot 只读）。其四，契约测试：
  `tests/test_backend_mixin_layout.py` 新增批 3 契约——ChannelsMixin /
  RemoteMixin 是 ServerBackend 直接基类、三个小方法留在主类 __dict__ 未随
  D4 外迁且经 MRO 仍可达，仿批 1/2 先例；既有测试断言零削弱（本批只新增
  一条测试）。硬验证按批 1/2 同款配方实测：git archive 抽 HEAD 与工作区各
  真实 import 一遍拍快照——MRO / dir(ServerBackend) 属性集 / per-class
  成员映射 diff 为空（本批不新增基类不搬方法，快照零差异即「纯注记」的
  机械证明）；全部 342 个 WS 方法注册表（含 local_only 标记与 local_gate
  挂钩）HEAD 与工作区逐项一致，local_only 零回归。用户可见行为零变化：
  纯内部注记重构，WS 方法面、事件契约、权限门与前端零改动。
- **工程质量：backend.py 按 Mixin 分批拆分批 4（D3 自动化与任务）——
  AutomationMixin / FactoryMixin / SpectateMixin 归位挂域注记，一搬一增
  （`_emit_factory_run` 并入 FactoryMixin、新增 `automation_busy()`
  accessor），backend.py 7690→7698 行**：沿用批 1/2 走通的施工模板做第四批；
  与批 3 同为「归位」批，但形态是纯注记与代码搬移的混合，分别写明如下。
  其一，方法搬移：`_emit_factory_run`（backend.py 原「生命周期」段
  :1774-1786，13 行）方法体逐字并入 FactoryMixin「公共小件」段首
  （backend_parts/factory.py），docstring 加「自拆分批 4 起自 backend.py
  并入本域」批注；两处调用点零改动——backend.py setup 构造 RunLedger
  （emit=）与 automation.py 派发 run_cron_task_core（emit_run=）均经 MRO
  照常解析到新落点，setup 注记补一句出口落位。其二，accessor 新增（设计
  §3.3 雷区收敛①，owner=D3）：automation.py 新增 `automation_busy()`——
  返回占用方可读名词（「定时任务」/「流水线节点」，空闲 None），判定与
  lifecycle 原两处裸读逐字等价（`_cron_running` dict / `_pipeline_running`
  set 非空即占用）；lifecycle.py `_backup_busy_message`（备份/恢复/迁移导入/
  存储清理共用的预检，设计 §4.1 所称「删除会话判忙」按实况注记）两处裸读
  （原 :428-431）换成 accessor 单点合判，用户可见文案
  f"有{kind}正在运行，等它结束再{action}" 与原两串逐字符相同——这是批内
  唯一的判定收敛代码改动，test_migration 的 match="定时任务" 断言原样通过
  即靠此对齐。其三，纯注记（批 3 remote.py / channels.py 同款形态）：D3 域
  注记落三文件头——automation.py 写明域内职责（定时任务/流水线/提醒/日报/
  预算告警/运行账本记账，「定时与编排」全在本 Mixin；模块级
  run_cron_task_core 与后端扫描循环共用同一条执行路径、CLI 与测试直连同一
  入口）、十个字段所有权（逐字段注记见 backend.py __init__）与 run_ledger
  记账消费、跨域读写点照实登记（读 D2 `_teams` / team_templates /
  resident_teams、读 D6 `mods`、内核 `ws_emitters` 只许遍历 emit、D4
  `channels` 终态推送与预算告警出站）；factory.py 写明「跨项目自动化观战
  数据面」定位（读 `_cron_running` 并发闸余量与「叫停」句柄、读 `run_ledger`
  热更保留策略、派工复用 AutomationMixin._run_cron_task）、`runs`（运行中心
  RunCenter）所有权划入本域（state.live 口径即 RunCenter 快照）、
  `ws_emitters` 由 `_emit_factory_run` 遍历 emit 只许遍历不许增删；
  spectate.py 写明归 D3 不归 D4 的理由（「看自动化」不是「做远端」：数据源
  是工厂/团队只读快照、出站复用 automation 的 push_text_to_targets、
  spectate.snapshot / spectate.send 两方法 local_only 注册在
  _dispatch_automation.py）与本域无自有 D3 字段；backend.py __init__ 三段
  字段所有权注记块（十个 automation 字段 + run_ledger + runs，共 12 个 D3
  字段全覆盖，每条含消费方与跨域读写点）。每条「消费方是谁」声称均先
  grep 核实后才写入（_resident_team_is_live / _resident_wake_board 键式读
  `_teams`、factory 对 `_cron_running` / `run_ledger` 的 getattr 防御读、
  spectate 两方法注册）。其四，硬验证：git archive 抽 HEAD 与工作区各真实
  import 一遍拍快照（完整 MRO / dir(ServerBackend) 全属性集 / per-class
  vars / 模块顶层名四类）逐项比对——MRO 逐项 diff 为空（31 类，本批不新增
  基类、不改基类顺序）；属性集与 per-class 成员面的差异恰好只有批内声明的
  两处：`_emit_factory_run` 由主类 __dict__ 移入 FactoryMixin.__dict__
  （dir() 集合不变、经 MRO 仍可达）、`automation_busy` 由 AutomationMixin
  新增（dir() 集合唯一新增项）；模块顶层名零增减（230 个）。其五，契约
  测试：tests/test_backend_mixin_layout.py 按批 3 先例新增两条——三 Mixin
  直继基类 + `_emit_factory_run` / `automation_busy` 落位（新落点 __dict__
  提供、主类 __dict__ 不再自带、经 MRO 仍可达）+ lifecycle 预检经 accessor
  不再裸读（inspect.getsource 锚：源码含 self.automation_busy()、不含两处
  裸读名）。既有测试断言未削弱，唯一锚点调整是 test_writer_lease.py 的
  极简宿主 _Backend(LifecycleMixin)：原以 _cron_running=False /
  _pipeline_running=False 两字段桩喂旧裸读，改走 accessor 后该宿主不含
  AutomationMixin 会 AttributeError，把两字段桩换成 automation_busy() 返回
  None 的桩（测试内注释写明缘由），既有 4 条断言逐字未动。RunLedger
  「warning 留痕后吞错」契约与预算告警语义未触碰；设计 §6 点名的辅助模块
  daily_report.py / run_inspect.py / budget_alert.py 按设计维持现状未加
  注记。用户可见行为零变化：纯内部结构重构（一搬一增均为 MRO 解析内的
  等价归位），WS 方法面、事件契约、权限门与前端零改动。
- **工程质量：backend.py 按 Mixin 分批拆分批 5a（D1 会话与运行时前半）——
  ChatPipelineMixin / CheckpointsMixin 外迁，全库最大单方法 _run_turn_pipeline
  搬移，backend.py 7698→6231 行**：沿用批 1/2 走通的施工模板（抽 HEAD 双拍
  快照 → 锚点断言 + 行号切片搬迁 → 重拍快照逐项 diff → 定向测试）。其一，
  外迁：新建 `backend_parts/chat_pipeline.py`（1349 行），`ChatPipelineMixin`
  承载 11 个方法与 5 个不可变常量——入参预处理 `_sanitize_images` /
  `_sanitize_refs` / `_recent_turn_seconds` / `_build_refs_context`、唯一对话
  入口 `send`（320 行：会话解析、运行级授权、引导、排队、团队 / 圆桌 / 对抗
  同轮互斥与分流）、全库最大单方法 `_run_turn_pipeline`（722 行：模型调用、
  工具循环、流式合并、权限挂起、上下文压缩、轮末落库与收尾冲刷）、
  `_auto_title` / `_reload_agent_history` / `_persist_turn` / `_run_queued` /
  `cancel_run`，常量 `IMAGE_MEDIA_TYPES` / `MAX_IMAGES_PER_TURN` /
  `MAX_IMAGE_B64_CHARS` / `REF_MAX_SESSIONS` / `REF_MAX_CHARS`；新建
  `backend_parts/checkpoints.py`（239 行），`CheckpointsMixin` 承载 5 个方法
  （`_checkpoint_store_for_session` / `list_checkpoints` /
  `restore_checkpoint` / `_check_checkpoint_ownership` / `checkpoint_diff`）
  与模块级 `MAX_DIFF_CHARS` / `_decode_bytes` / `_unified_diff` /
  `_checkpoint_diff_files`；21 个类成员（含 5 个常量）逐一落位、方法体逐字
  保留，唯一机械改写是两处方法内相对导入因包层级 +1 改层（`..` → `...`）。
  `_decode_bytes` 设计未点名但仅被 `_checkpoint_diff_files` 消费（全库仅 2
  处引用），留在主类会成死代码、新文件又够不到，故随迁并纳入模块级逐字比对。
  其二，接线：
  ServerBackend 基类列表末尾追加 `ChatPipelineMixin, CheckpointsMixin`
  （D1 分组注释）；内核事件广播 `_broadcast_ws` 按设计 §2.0 留在主类，契约
  测试钉住它不在新 Mixin 的 `__dict__`。其三，内核共用件 seam（与设计的
  唯一结构性偏差，已注记）：`StreamDeltaMerger` 与 `_MERGEABLE_DELTA_KINDS`
  按设计 §2.0/§6 永不随域迁移，仍定义在 backend.py（`StreamDeltaMerger`
  的 `__module__` 不变，既有测试锚点不动）；但 backend_parts/`__init__.py`
  明定各 Mixin 模块不得 import backend（会成环），方法内局部 import 又会
  改方法体，故由 backend.py 在自身定义完成后以一条 `# noqa: E402` 的模块
  末尾 import 把 Mixin 运行期需要的 `StreamDeltaMerger` / `QueuedTurn` /
  `_stamp_turn_estimate` / `_PERSIST_HARVEST_TIMEOUT` 四个名字单向注入
  chat_pipeline 模块命名空间，新文件侧另用 `if TYPE_CHECKING:` 做类型声明
  ——方法体因此保持 100% 逐字；契约测试断言注入的是内核同一对象、新文件
  无第二份定义。其四，import 面：随搬移撤掉 14 个不再使用的导入名
  （difflib / CHANNEL_STYLE / CheckpointConflictError / PLAN_MODE_PREFIX /
  PermissionResolved / QueueUpdated / TaskEstimate / estimate_task /
  is_compaction_summary / obs_info / export_messages_text / schedule_warmup /
  pop_bg_notes / collect_stream_text），删前 grep 确认无测试或其它模块经
  backend 模块名引用。其五，逐字红线：`_teams` 成员判定 4 处（send 1 处、
  _run_turn_pipeline 3 处，含「建队轮已开跑、_teams 尚未登记」窗口期重验
  守卫）保持裸访问逐字未动，收敛进 team_active() 是批 6 的事（设计 §3.3），
  契约测试断言源码含 `in self._teams` 恰 4 处且无 team_active。其六，硬
  验证：git archive 抽 HEAD 与工作区各真实 import 一遍拍快照——
  dir(ServerBackend) 全属性集 diff 为空（809 名）；MRO 既有 31 类相对顺序
  逐位不变（既有部分 diff 为空），唯一新增即末尾 ChatPipelineMixin、
  CheckpointsMixin 两个基类（共 33 类）；per-class 唯一差异是主类 `__dict__`
  的 21 个成员移入两新 Mixin 的 `__dict__`（经 MRO 仍可达）；模块顶层名
  229→214（减 18 增 3，净差恰为 14 个导入名 + 4 个随迁助手）；WS 方法注册表
  零改动（全部 `_dispatch_*.py` 无 diff）。其七，流式 flush 三路径契约专项
  验证：`_run_turn_pipeline` 的 finally 收尾仍调 `merger.aclose()`，轮末 /
  异常 / 取消三条路径都要走到（漏一条即回答缺尾），而 merger 是内核同一
  对象（见其三），合并窗口、首条立即发、非增量事件先冲刷的语义随对象一起
  原样保留；定向实跑 `tests/test_backend_mixin_layout.py`（4 条批 5a 契约：
  成员归位、merger 不随迁且同一对象、检查点 diff 助手落位、`_teams` 四读点）
  + `tests/test_stream_merge.py`（尾部定时冲刷 / 重复 flush 幂等 / 并发嵌套
  flush / 长流不丢字）+ `tests/test_multi_session.py`（取消与二次取消收尾
  落库不跳过）= 44 passed。既有测试断言零调整（test_backend_mixin_layout.py
  89 行全是新增、0 行删除）。用户可见行为零变化：纯内部结构重构，WS 方法面、
  事件契约、权限门与前端零改动。
- **工程质量：backend.py 按 Mixin 分批拆分批 5b（D1 会话与运行时后半，
  批 5 收口）——SessionModel / PermissionModes / Usage / ProjectMgmt 四个新
  Mixin 外迁，backend.py 6231→4649 行**：沿用批 1/2/5a 走通的施工模板
  （抽 HEAD 双拍快照 → 锚点断言 + 行号切片搬迁 → 重拍快照逐项 diff →
  定向测试）。其一，外迁：
  新建 `backend_parts/session_model.py`（784 行），`SessionModelMixin` 承载
  25 个方法——分叉 / 恢复（`fork_session` / `resume_session`）、会话级模型与
  思考档位（`session_model_switch` / `session_model_get` /
  `session_reasoning_get` / `session_reasoning_set`）、全局模型切换与「新会话
  默认模型」「辅助对话模型」两套偏好、模型三段解析与 provider 生命周期
  （`_session_effective_model` / `_runtime_provider` /
  `_apply_model_routing` / `_release_turn_providers` /
  `_close_provider_after`）、会话观测（`compact_now` / `status` /
  `_context_detail` / `_estimate_session_context`）；新建
  `backend_parts/permission_modes.py`（157 行），`PermissionModesMixin`
  承载 7 个方法（`permission_mode` /
  `_apply_gate_accept_pref` / `_sync_default_accept_to_runtimes` /
  `set_permission_mode` / `_accept_mode_of` / `session_accept_get` /
  `session_accept_set`），方法体 113 行原样搬移（设计估 ~310 行偏高，7 个
  清单方法一个不缺，非漏搬）；新建 `backend_parts/usage.py`（463 行），
  `UsageMixin` 承载 `usage_stats` / 协作成本看板（`usage_collab_report` /
  `usage_pricing_set` / `_fold_usage_cost`）/ `turn_breakdown` 与
  `_MARK_ADVERSARIAL` / `_MARK_ROUNDTABLE` / `_MARK_TEAM` 三个不可变 SQL
  片段；新建 `backend_parts/project_mgmt.py`（375 行），`ProjectMgmtMixin`
  承载 `_bind_project` / `switch_project` / `delete_project` /
  `remove_project` / `restore_project` / `project_admin_list` /
  `_toast_blocking`。记忆域三件并入既有 `backend_parts/memory.py`：
  `_memory_retrieval_query` / `compose_system` / `compose_system_for`
  （系统提示词组装唯一实现，主类不再自带）。
  其二，接线与随迁：ServerBackend 基类列表末尾追加
  `SessionModelMixin, PermissionModesMixin, UsageMixin, ProjectMgmtMixin`
  （D1 分组注释、保序插入）。随迁与否按导入期求值判定：
  `turn_breakdown` 的形参默认值在导入期求值，故轮次日志的模块级件
  （`TURN_LOG_LIMIT_DEFAULT` / `TURN_LOG_LIMIT_MAX` / `_LOG_TS_RE` /
  `_log_line_ts` / `_turn_int` / `_turn_row` / `_load_turn_rows`）随方法
  整体落 usage.py（沿批 5a checkpoints 随迁 `MAX_DIFF_CHARS` 等的先例），
  backend.py 以 import 转发测试锚点用到的 5 个名字，
  `tests/test_turn_breakdown.py` 与 `tests/test_app_file_logging.py` 从
  `skysheep.server.backend` 取用的既有锚点不变；`HISTORY_SYNC_LIMIT` /
  `_msg_brief` / `_window_briefs` 只在调用期使用，仍由内核在模块末尾单向
  注入 session_model 模块（`_msg_brief.__module__` 仍是
  `skysheep.server.backend`，`test_message_brief_contract.py` 锚点不动）。
  其三，机械改写与注记：`_toast_blocking` 是 staticmethod，体内
  `ServerBackend._toast_launch_uri()` 无法保留（backend_parts 不得 import
  backend，成环），改为 `PreferencesMixin._toast_launch_uri()`——该助手
  定义在 D6 `preferences.py:330`，纯静态拼 `skysheep://` 激活 URI、无状态，
  行为逐字相同；`test_m4_features.py` 的 monkeypatch 经 MRO 照常生效。
  注记面：lifecycle.py / memory.py / project_data.py 文件头挂 D1 域注记
  （会话级覆盖清理义务、`instructions_file` / `instructions_text` 双写
  面、`_teams` 删除路径留批 6），backend.py `__init__` 加 13 个 D1 字段
  所有权注记（会话级模型 / 默认模型快照 / 思考档位 / 权限档位 / 标题单飞 /
  在飞落库 / 记忆单飞 / 项目说明，每条消费方均 grep 核实）；
  `backend_parts/__init__.py` 模块文档按实况订正（批 5a 后「backend 保留
  对话主流程」已过期，改为「保留运行时内核 + 各外迁件落点」）。
  其四，注释完整性自验：按行号自底向上删除时，D5 区间删完后原「# ----
  模型/配置操作 ----」节标头上移、恰好落入 D4 删除区间被吞——已补回
  （`add_provider_model` 之前，backend.py:4379）。随后普查删除区间内的
  全部注释行，只剩 2 条为有意合并/替换：「新会话默认模型」节标头与
  「设置/清除走 WS」合并成一条（后句原文保留在 session_model.py），
  「系统提示词 / 会话」节标头半边并入 memory.py 的「系统提示词组装与记忆
  检索查询」小节。
  其五，逐字红线：`_teams` 成员判定保持裸访问——ChatPipelineMixin 4 处
  逐字未动（契约测试 `in self._teams` 恰 4 处、无 team_active），
  ProjectMgmtMixin._bind_project 的切项目中断块（`rt.ctx.own` 分屏列豁免、
  `interrupt_reason="项目已切换，团队已中断"`、条件 `_persist_team_state`）
  逐字搬移，`self._teams` 裸访问 4 处、`self._teams_interrupted` 2 处，
  未引入任何 accessor；收敛进 `team_active()` /
  `team_interrupt_for_project_switch()` 是批 6 的事（设计 §3.3）。刻意不搬
  并注记：`peek_session_messages` / `session_messages_earlier`（设计 §2.1
  D1 外迁清单未列，会话只读历史窗口随内核留 backend.py，节标头改为
  「会话只读历史窗口」）、`add_provider_model` / `remove_provider_model`
  （同属未列清单）。
  其六，硬验证：git archive 抽 HEAD 与工作区各真实 import 一遍拍快照——
  dir(ServerBackend) 全属性集 diff 为空（809 名）；MRO 既有 32 类相对顺序
  逐位不变（既有部分 diff 为空），唯一新增即末尾四个 D1 Mixin（33→37 类，
  object 前）；per-class 差异是主类 `__dict__` 的 50 个成员移入四个新 Mixin
  与 MemoryMixin 的 `__dict__`（经 MRO 仍可达），既有类无其它增减；模块
  顶层名 215→201（随方法撤掉 19 个导入名，新增 4 个 Mixin 导入名与
  `_session_model_module`）；WS 方法注册表零改动（全部 `_dispatch_*.py`
  无 diff）。其七，契约测试：`tests/test_backend_mixin_layout.py` 新增 5 条
  批 5b 契约——四 Mixin 直继基类且 47 个成员逐一落位（主类不再自带、经
  MRO 可达且解析到新 Mixin）、内核件注入或转发（`HISTORY_SYNC_LIMIT` /
  `_msg_brief` / `_window_briefs` 同一对象，轮次日志 5 个名字与 usage.py
  同一对象、`turn_breakdown.__defaults__` 与 usage 常量一致）、memory 三件
  并入、`_teams` 裸访问计数、`peek_session_messages` /
  `session_messages_earlier` 留内核；既有测试断言零调整（112 行全是新增、
  0 行删除）。定向实跑 `test_backend_mixin_layout.py` +
  `test_turn_breakdown.py` + `test_app_file_logging.py` +
  `test_m4_features.py` = 54 passed。收口：`backend_parts/settings_io.py:22`
  的 `_apply_gate_accept_pref` 注记原写「主类，批 5 外迁」，5b 后该实现属
  PermissionModesMixin，已在本批一并订正（纯注记，不动方法体）。
  用户可见行为零变化：纯内部结构重构，WS 方法面、事件契约、权限门与前端
  零改动。
- **工程质量：backend.py 按 Mixin 分批拆分批 6（D2 多模型协作域，收口批）——
  CollabBodyMixin 外迁与 `_teams` 跨域 15 处收敛，backend.py 4649→2138 行**：
  沿用批 1/2/5a 走通的施工模板（抽 HEAD 双拍快照 → 锚点断言 + 行号切片搬迁 →
  重拍快照逐项 diff → 定向测试），本批兼作拆分批收口：D2 整域外迁、`_teams`
  跨域调用点一次收敛干净。其一，外迁：新建
  `backend_parts/collab_body.py`（2673 行），`CollabBodyMixin` 承载三段
  职责——成员装配（`_build_member_provider` / `_auto_pool_rank` /
  `_auto_pool_services` / `_resolve_members`，坏服务降权表
  `_BAD_POOL_CATEGORIES` 随行）、圆桌与对抗（`roundtable_detail` /
  `roundtable_save`、`_adversarial_body` 四角色流水线、
  `adversarial_detail` / `adversarial_save` / `adversarial_export` /
  `adversarial_fix_prompt` / `adversarial_compare`）、团队（建队与一轮
  团队轮、工单板与频道、团队设置与模板、常驻团队登记、`team.log` 回放），
  共 49 个方法（方法体 2191 行、原类体区 2285 行）逐字搬移；模块级
  helper / 常量 11 个名字随迁（`_TEAM_INTERRUPTED_KEEP` / 三个 `_ADV_*`
  标签表 / `_adversarial_fingerprints` / `_adversarial_report_markdown` /
  `TEAM_DIGEST_EXCERPT_CHARS` / `_team_digest` / `_ROOM_TASK_STATUSES` /
  `_room_empty_stats` / `_room_stats`）与类属性 `_BAD_POOL_CATEGORIES`
  （frozenset）。新 Mixin 无 `__init__`、无类级可变属性，状态仍由主类
  `__init__` 一次铺齐；头文档写明字段所有权（`_teams` / `_teams_interrupted`
  / `_team_state_path` 归 D2、域内裸访问，`resident_teams` 由主类构造、D2 只
  经 store API 读写不重赋）与五个跨域入口（3 只读 accessor + 2 写封装）的
  语义。其二，接线与随迁：ServerBackend 基类列表末尾（ProjectMgmtMixin 之后、
  object 之前）追加 `CollabBodyMixin`（D2 分组注释，直接基类 35→36、MRO
  37→38 类）；backend.py 删除已迁段落，同时撤掉因此变为未使用的 46 个导入名
  （ruff F401 核实）；两个对抗报告助手以 import 行转发同一对象
  （`backend._adversarial_fingerprints is collab_body._adversarial_fingerprints`
  为 True，契约测试锚定，`test_adversarial.py` 的既有导入点不变）；
  `_PERSIST_HARVEST_TIMEOUT` 留内核（批 5a 起同时供 `_run_turn_pipeline`），
  由 backend.py 模块末尾单向注入 collab_body（沿 chat_pipeline 先例），方法体
  保持 100% 逐字。其三，`_teams` 收敛：15 处跨域调用点（2 写 + 13 读，grep
  计数核实）全部改走五个入口——成员判定 4 处（chat_pipeline 的 `send` 1 +
  `_run_turn_pipeline` 3，`send` 的 `target_sid is not None` 前置与「建队轮
  已开跑、`_teams` 尚未登记」窗口期重验注释原意保留）→ `team_active(sid)`；
  键式取 3 处（channels 的 `_sync_team_gate` + automation 的两处 resident live
  判定）→ `team_orchestrator(sid)`；遍历 6 处（backend 的
  `respond_permission` 1、advanced 1、mods 2、spectate 1、migration 的
  `.items()` 判忙 1）→ `team_orchestrators()`（返回 dict 本体，values /
  items 按形态用）；写块 2 处——lifecycle 的 `delete_session` 摘队收进
  `team_detach_for_delete`（保留 orch 供在飞轮收尾后释放 provider）、
  project_mgmt 的 `_bind_project` 切项目中断收进
  `team_interrupt_for_project_switch`（own-ctx 分屏列豁免、
  `interrupt_reason="项目已切换，团队已中断"`、条件 persist 原样）。第 16 处
  （`_dispatch_chat.py` 的 `_h_permission_queue`）在分发层，超出设计 §3.3 的
  ≤15 闸门，批 6 先按降级条款保留裸读 + 注记；随后收尾提交把该处也改为经
  `team_orchestrators().items()` 取 dict 本体（语义零变化），最终 collab_body.py
  之外只剩主类 `__init__` 的字段声明；D2 域内裸访问不变。其四，
  注记收口：chat_pipeline / project_mgmt / lifecycle / migration（文件头 +
  模块 docstring + 方法 docstring）/ advanced / mods / spectate / channels /
  automation 的未来时写法全部改成实况（「批 6 已收敛」），「不收敛，注记」
  只留在确实不收敛的项上（mcp / mods / channels 等文件的其它跨域读写、
  team_templates / resident_teams 等只读面）；backend.py `__init__` 加 D2
  字段所有权注记指向 CollabBodyMixin，跨域口径行改为「批 6 已收敛：五个入口
  见 CollabBodyMixin」。
  其五，契约测试：`tests/test_backend_mixin_layout.py` 翻转两条旧断言（批 5a /
  5b 的「留批 6」裸访问红线 → 收敛后形态
  `test_batch6_chat_pipeline_member_checks_converged_to_team_active` /
  `test_batch6_project_switch_converged_to_write_wrapper`），另新增 6 条批 6
  契约——直接基类 + 50 成员解析、无 `__init__` / 无可变类属性、三个 accessor
  语义（含 dict 本体与 getattr 兜底）、两个写封装行为（源码含豁免与中断
  原因）、collab_body 之外裸 `self._teams` 唯一例外是主类 `__init__` 字段
  声明且 15 处逐域形态锚定、helper 随迁与内核注入，`test_batch6_*` 共 8 条；
  既有断言零削弱，其余断言未动。test_migration.py / test_spectate.py 的极简
  宿主改为混入 CollabBodyMixin（accessor 与真实 ServerBackend 走同一份读取
  实现），断言未动。其六，硬验证：属性集快照（git archive 抽 HEAD 74faef4
  与工作区各真实 import）——MRO 只多 CollabBodyMixin 且紧邻 object，主类
  lost 50 / gained 0（49 方法 + `_BAD_POOL_CATEGORIES`，与搬移清单逐一相符），
  其余 35 个类 `__dict__` 无增减，`dir(ServerBackend)` 新增恰为 5 个入口；
  逐字校验 60 项（49 方法 + 5 helper + 6 常量）AST 全等、文本逐行全等（行尾
  规范化后），被迁方法体内相对导入 0 处（无需 `..` → `...` 深度改写）。
  七道门全部通过：点名 16 个测试文件 459 passed、快速验收 42 passed / 3
  skipped、机械守卫组 71 passed、全量 non-e2e 4394 passed / 14 skipped、
  e2e 36 passed / 3 skipped、ruff `All checks passed!`、行尾门 15 个本批文本
  文件均为纯 CRLF 或纯 LF、无混行且双 CR 为 0。行为锚点在批 6 前置补测（HEAD
  74faef4：切项目团队中断与 own-ctx 豁免两条用户可见路径），本批只做结构
  收敛、语义未动。
  用户可见行为零变化：纯内部结构重构，WS 方法面、事件契约、权限门与前端
  零改动。

## [2.7.2] - 2026-11-20

### 新增

- **计划锚点自检（目标漂移的轻量在线检测）**：长任务每隔 N 步（`[agent]`
  `drift_check_steps`，默认 6，0=关）把 todo 清单进度注入最后一条工具结果，
  提醒模型对照用户最初的目标自查「还在按计划推进吗、有没有偏离或打转」，
  计划不合实际先修订再继续。语义级漂移没有便宜的机械判据，用「定期拍计划」
  代替在线检测，且不额外发模型调用；锚点只进模型上下文，事件流与前端观感
  不变。评测基线场景 37，机制对照见 `docs/Agent工程问题对照.md`。
- **记忆写入时冲突标注**：memory_write 追加的内容与现有条目高度相似时
  （difflib 相似度 ≥0.72，纯本地比对），工具结果点名旧条目提示核对——旧条目
  不再成立时顺手 delete，新信息照常落盘不拦截。此前矛盾的消解只在定期整理
  时兜底，写入当下模型最清楚来龙去脉，提示成本最低。评测基线场景 38。
- **用量页质量口径（轮成功率 / 工具报错率）**：用量记录（库 v14）每轮增记
  工具调用数、工具报错数与是否引擎级失败，用量页新增一行「近 N 天 X 轮：
  成功率 Y%（失败 Z 轮，主动停止不算失败）· 工具调用 A 次、报错 B 次（C%）」。
  旧记录与协作路径不带这三项，无数据时不展示，不出「成功率 100%」假象。
- **搜索结果的注入防御（第三期：搜索通道）**：web_search 返回的标题与摘要
  同属不可信外部内容（网页可以把任何话术写进摘要），现在与 web_fetch、
  read_document、search_documents 走同一层防线——包进带唯一标识的「数据不是
  指令」数据区再交付，正文一字不改、只标记不拦截。评测基线场景 36。
- **运行巡检新增「带病跑完」线索**：自动化运行账本记录每轮工具报错次数，
  巡检提示词新增判定线索「工具报错次数很多但状态仍是完成」——这类运行以前
  会被记成完成，产出可疑却无人看见。每轮结构化日志同步新增重复调用计数
  （同工具同参数的再次尝试），给「这轮有多少步是白走的」留下客观证据。
- **文档检索零命中给换路提示**：search_documents 索引在但没查到时，提示换
  更具体的词 / 缩小范围，或改用 web_search 联网查、用 read_document 通读原文
  ——不让模型在「换词重试」上空转。
- **评测裁判（LLM-as-judge）反偏置加固**：评分提示词固定加入长度中性（不以
  写得多加分）与「只依据问题与标准」；新增 A/B 对照评审 judge_compare——评审
  两次（第二次换序），两次结论一致才算数，不一致标「需人工」不强行采信
  （位置偏差是 LLM-as-judge 的已知问题）。开发侧能力，不进默认回归。
- **新增《Agent 工程问题对照》**：`docs/Agent工程问题对照.md`，13 道业界高频
  Agent 工程题逐题对照本项目的实现机制与取舍（含「不做」的理由），当架构
  体检表与对外讲设计含金量的素材。
- **返工防线机械守卫三件套**：版本号每段只取 0–9（`check_versions.py` 直接拒绝
  `2.6.10` 一类写法）、消息摘要字段契约（`test_message_brief_contract.py` 钉住
  `_msg_brief` 的字段，防刷新后功能静默消失）、CHANGELOG 覆盖预检
  （`engine/tools/check_changelog_coverage.py` 逐条核对 `v<上一版>..HEAD` 的
  feat/fix/perf 是否进过 CHANGELOG，默认只报告、`--strict` 才拦）。根因与取舍
  见 `docs/返工复盘-2026-11.md` §4。

### 变更

- **全产品界面文案去「AI 味」一轮走查**：约 125 处用户可见文案重写——删冗长解释、
  换掉普通用户看不懂的工程词（注入 / 落盘 / 快照 / 固化 / 并发 / 终态 / 无头浏览器 /
  `/models` 列表 / provider 调用 / 本期 / 服务商 等），确认卡注记与设置页长说明改短句；
  覆盖 index.html、app.js 与 13 个 app-*.js 模块及后端用户可见文案（backend.py、
  gate.py、app.py、collab_templates.py、trust.py、mcp/installer.py、_dispatch_prefs.py）。
  术语表钉死的规范叫法（权限三档、子代理 / 步骤 / 事项、检查点、圆桌 / 团队 / 对抗 /
  接力 等）一律不动；安全语义在改短时保留原话——密钥外传拦截文案保留
  「检测到疑似密钥外传，已拦截」前缀，目录覆盖警示保留「递归删除」；顺手修一处
  错别字（远程 Host 校验「已拒绍」→「已拒绝」）。PWA 壳 SW_VERSION v136 → v137。
- **发布链与前端守卫补强（2026-11-20 批次）**：`AGENTS.md` 施工图按当前目录与
  架构修订；CLI 的 `wait_task` 与引擎同口径（按会话归属校验）；前端补加载顺序与
  主题切换守卫用例；CHANGELOG 覆盖预检接进 `release.py` 必经路径（`--strict`
  不可跳过）；`release.py` 增加 SW_VERSION 提示级对账；静态资源清单注释清理。

### 修复

- **历史包袱拍板项落地（9 项）**：手编成 GBK 的 `mcp.json` 不再让启动抛编码错误
  （读取按空配置处理并给可读告警，口径同技能安装配置）；`skysheep app` 在缺
  pywebview 的环境恢复「自动走浏览器」降级（`--browser` 显式路径不变）；删除
  `MemberSpec.system_prompt` 兼容别名与 `app.css` 23 类死样式（`.market-fold`
  残留改名 `.fold-card`）；数据保留页隔离区行补「未启用」说明。
- **主题登记守卫与发布预检补洞（2026-11-20 复核）**：主题对齐用例补齐 `app.css`
  清单里漏掉的登记处——设置页静态主题卡、两个「跟随系统」下拉、
  `wintheme.DARK_THEME_IDS`、`THEME_AUTO_LIGHT/DARK`，加主题漏登记不再全绿；
  CI 发布候选 job 的 checkout 改为取全历史与 tag（`fetch-depth: 0` /
  `fetch-tags: true`），浅克隆下 CHANGELOG 覆盖预检显式报错退出，不再退化成
  只查 HEAD 而空过。

## [2.7.1] - 2026-11-15

### 新增

- **定时任务支持「文件夹有变化时触发」**：频率下拉新增一档「文件夹有变化时
  （高级）」——盯一个已存在的目录（glob 过滤），发现新文件或同名文件内容变化时
  排队跑一次。规格（dir / glob / 防抖秒数）以 JSON 存在 `time_of_day` 列里，
  无需库迁移；防抖窗口内的多次改写只触发一轮，窗口最后的变化记 pending 到期
  补触发，不会丢。触发只把 `next_run_at` 顶到当前时刻，执行仍走定时任务的既有
  链路（预授权工具、HeadlessGate、运行账本、工厂观战、渠道推送全部复用）。
  目录不存在 / glob 带路径分隔符在入口拒绝；只在应用运行期间生效，导出系统
  计划任务时明示拒绝（schtasks 只有时间维度）。
- **对抗审查「一键修复成立项」**：审查卡新增按钮，把「成立 / 部分成立」的发现
  （含位置、问题、修复建议与验收口径）从库内 meta 组装成一段修复指令填进输入框
  ——只回填不发送，修不修、在本会话还是转团队由用户决定；已推翻的发现不进指令。
  新增 WS 方法 `adversarial.fix_prompt`（只读、归属校验与导出同口径）。
- **团队 AI 总管也能看到用户点名的项目文件**：总管只挂内部团队工具（没有文件
  工具），此前用户说「按 calc.py 拆活」它只能盲拆。现在发起前把用户点名、会话
  上下文还没读过的项目内文本文件只读预取进下一总管轮唤醒（最多 3 个、含截断），
  不进团队频道、不落库——频道里仍是用户原文。插话路径同样生效，且只注入一轮。
- **接力看板「下一轮附言」**：可给下一次换手附带一句微调（例如「交回前先跑一遍
  测试」），随那一轮的交接简报一起注入并参与复述核验，开轮成功后自动清空。
  刻意不落库：这是短命的运行期意图，为一句话升库版本不划算；重启后清空（面板
  文案已如实说明）。

- **定时任务支持「工作日每天」与 Cron 表达式**：频率下拉新增「工作日每天（周一至
  周五）」与「Cron 表达式（高级）」两档。Cron 支持标准 5 段（分 时 日 月 周）的
  `*` / 单值 / 范围 / 列表 / 步长，入口校验不合法表达式并给中文原因（不静默降级）；
  表达式存在 `time_of_day` 列里，无需库迁移。Cron 任务只在应用内调度，导出系统
  计划任务时明示拒绝（映射不到 schtasks 参数面，静默降级会放大频次）。
- **协作轮「提到就带上」项目文件**：圆桌 / 对抗成员没有文件工具，用户提问里点名
  的、且会话上下文还没读过的项目内文本文件，发起前由后端只读预取进本轮协作输入
  （最多 3 个、单文件 12k 字符、总量 24k，项目外路径与目录一律跳过）。落库的用户
  消息不变、不写盘。
- **对抗发现阶段坏服务自动替补**：自动挑选的发现者因鉴权 / 网络 / 限流 / 余额等
  「换一个服务可能就好了」的错误失败时，按自动池顺序换一个不同服务的替补重试
  一次；仍失败才整场报错。显式指定模型的角色不替换（用户的选择不被静默改写）。

- **模型自动分层（省钱档）**：设置 · 高级新增「模型自动分层」，默认关。开启后按任务
  复杂度给普通单 Agent 轮换档：寒暄 / 翻译 / 格式整理走「轻活模型」（更快更省），
  调试 / 架构 / 多步作业走「重活模型」（不配则留在会话模型）。复杂度信号复用思考
  强度自动档的启发式，零额外请求；只在本轮临时换 provider，轮末还原并释放。
  三条边界：团队 / 圆桌 / 对抗轮不参与（模型由模板决定）；会话里手动选过模型时不生效
  （用户的选择优先）；轻活/重活服务未配置或构建失败就静默留在原模型，不拦本轮。

- **团队隔离执行（可选，默认关）**：设置 · 多模型协作 → 团队卡片新增「隔离执行」。
  开启后执行型队员的每一轮跑在各自的 git worktree 分支上（`skysheep/team-*`），
  写入不碰主工作区；每轮完成自动提交到该分支，并在团队频道提示「复核并合并」
  （引擎**不自动 merge**，由主会话 `git merge`）。命令与工作区外写入仍走会话权限门；
  非 git 仓库的项目自动退化为共享工作区。适合多个队员同时改代码、想把改动逐个过审
  再合并的场景。

### 变更

- **右栏形态一键互切**：预览分栏与会话分屏共用同一块右侧空间、此前互相排斥且
  只能各自关开。现在开着其中一个时顶栏出现 ⇄ 按钮，点一下换另一个——切走时
  记住上次的分屏会话与预览页地址，切回来原样恢复。
- **协作设置「谁生效」说清**：设置·多模型协作的高级折叠区改名「没用模板或模板没填
  时的兜底上限与超时」，并在折叠状态下常显一行优先级说明——模板「限额」填了非 0 就以
  模板为准，填 0 或没用模板才用这三张卡，团队额外受模板预算约束；同时指路「复制内置
  模板再改」。控件一个没删，只是不再需要用户在两处对照猜。
- **接力会话名收短**：新会话第一句话就是接力指令时，主屏名不再取指令前 40 字
  （「【接力 · 主屏】总任务：…你这一轮的任务：…」），改为「接力 · 主屏 ·
  <总任务摘录 ≤14 字>」，副屏对应「接力 · 副屏 · <摘录>」；旧版留下的超长
  自动名在打开接力页 / 执行时自动收短。用户自己起的会话名原样保留。
- **分屏后每块屏幕都有右侧消息导航条**：此前分屏一开，主栏导航条整条隐藏、
  分屏列也没有自己的刻度，长对话只能盲滚。现在主栏保留一条（缩小 15%），
  每个分屏列各挂一条（缩小 20%，同一套圆点/高亮/点击跳转样式，各自绑自己的
  聊天流）；关列时连带销毁观察器与滚动监听。
- **接力轮次卡改成「一行概括 + 可展开详情」**：不再把整段原始 Markdown 截
  120 字塞进一行（满屏 `**` 与表格井号）；概括去掉标题/强调/表格符号后取第一句，
  完整产出收进「详细内容（N 字）」折叠区并按 Markdown 渲染，展开状态在轮次
  刷新后保留。失败轮用红色概括显示失败原因。
- **用量页看清「统计口径」**：设置·运行中心·用量新增「全部 / 本项目」切换，默认
  「全部」= 所有项目 + 快聊。此前有项目态只统计当前项目——刚打开 / 新建的项目里还
  没有会话时，整页统计与图表全是 0，而下方「今日已用 …（全局）」又是在算总账，两个
  数字互相矛盾。切换结果记在 `ui.json` 的 `usage_scope`；远端连接仍只按当前项目下发
  （会话标题不跨项目，安全审查 B14 的口径不变）。
- **长任务默认不再被轮数 / 工具调用次数截停**：主副屏连续交替与串行接力的
  `token_budget`、`max_steps` 默认改为 0（不限制）——连续交替不会再跑完一轮就被
  旧的 10 万 token / 32 轮预算停在换手前；全局「最大执行轮数」默认也改为 0
  （不限制），Agent 一直迭代到模型自己收尾。各项显式填正值时越线照旧暂停/停止。
- **自动挑模型避开坏服务**：圆桌 / 对抗 / 团队的自动成员池按健康状态稳定排序——
  近期鉴权或余额失败的服务排到池尾（不剔除：全都坏时仍给错误角色卡）。成员轮
  失败会回写健康灯，供后续自动挑选参考。
- **工厂视图「全部运行」改名「运行记录」**：原按钮实际打开的是运行记录抽屉
  （按状态 / 厂区筛选），旧名字容易被读成「把所有任务一起启动」。
- **代码结构增量拆块**：`backend.py` 的协作模板画廊（含跑前预览）拆到
  `backend_parts/collab_gallery.py`、团队模板协作扩展字段拆到
  `backend_parts/collab_team_templates.py`；前端把过程时间线（思考行 / 工具行 /
  过程框）拆到 `static/app-proc.js`。行为不变，加载顺序由 `index.html` 管理。
- **代码卫生机械化守卫**：新增 `tests/test_code_hygiene.py`——全部工具子类必须
  显式声明 `safety` 与 MCP 四注解、源码禁止 `json.dump(` 直写文件、状态 JSON
  读取必须容忍非 UTF-8。`ModTool` / `MCPTool` 补上显式注解声明。
- **第二批拆块（O5）**：前端把消息导航条（minimap 的常量、`miniMsgsFor`、
  `createChatMinimap`）整体拆到 `static/app-minimap.js`（排在 app.js 之前加载，
  主栏实例仍在 app.js 创建）；后端把圆桌轮主体与「提到就带上」预取拆到
  `backend_parts/roundtable_body.py`（`RoundtableBodyMixin`），`_dump_emit` /
  `_strip_image_blocks` 两个共用小件下沉到 `backend_parts/_shared.py`。
  行为不变；`SW_VERSION` 与 `SHELL_URLS` 同步（新文件已登记）。
- **操作过程默认收起**：工具调用卡不再自动展开（写入 diff、附带截图、子代理直播都改为
  点卡头再看）。卡头箭头展开时转 90°，有额外内容时给「改动 / 截图 / 进度」小提示——
  写大文件时不会再让一整屏 diff 一出现就顶掉对话。
- **「本轮改动」条收成一行标签**：文件清单按个渲染成小标签，「↩ 撤销」也做成同款小标签
  跟在它们右边，不再是一个单独的大按钮；整条与 AI 回答同宽，不再横贯整个对话区。
- **过程改成一条时间线**：思考收成一行「💭 思考 · 3.3 秒 · 470 字」（默认收起，点开看
  全文），工具调用收成一行「▣ 终端 command…」（点开看输出 / diff），模型动手前说的
  中间说明去掉气泡皮、作为普通说明段落。三者按发生顺序与正文交错排布，一次模型调用
  一段，不再把工具全堆到最后一个思考块的末尾；一轮的过程整体收在同一个虚线框里
  （与回答气泡区分；历史恢复按「后面还有没有助手消息」分轮，旧引擎/旧会话也合成
  一个大框，不再一条消息一个小框）。框头可整体折叠：框头显示「💭 操作过程 · N 步 ·
  思考 X 秒」，运行中默认展开、一轮结束自动收起，历史恢复默认收起、点框头展开。
  任务进度卡仍是独立的进度表。
- **思考时小羊不再剧烈抖动**：干活动画从 0.5s 蹦跶（上下 10px + 挤压旋转）改成
  1.8s 的轻轻起伏（上下 4px、几乎不转），待机 / 完成 / 落地等其它动画不变。

### 修复

- **会话库启动时校验 WAL 实际生效**：此前只发 `PRAGMA journal_mode=WAL` 不看
  返回值；库落在不支持 WAL 的路径（网络盘 / 只读挂载）时静默退化成 rollout 日志，
  并发写入变慢却查不出原因。现在读回实际模式，不是 WAL 就留一条带路径的警告。
- **Node 探测的编码兜底**：`probe_node` 的 `subprocess.run` 补 `encoding="utf-8"`
  ＋`errors="replace"`（本地化系统的版本字符串不再是未处理解码异常源）。
- **消息导航刻度把「截图回填」也算成对话**：工具返回截图后 agent 会补一条
  「[screenshot] 上述工具附带以下屏幕截图」的 user 消息，系统补记也是 user
  气泡——两者都不是用户说的话，却被导航条当成消息计了一格，接力一轮里截图
  多时刻度条数会明显多于对话条数。现在这类伪消息不进刻度（也不再挂编辑重发
  操作）。
- **接力交接的指令在副屏分屏里不显示**：交接 brief 由 relay worker 通过
  `send()` 广播成 `user_message`，但前端只按主标签栏（`tabFor`）找接收方，
  副屏开在分屏列时事件被整条丢掉——副屏只剩工具在跑、看不到这一轮的任务
  说明。现在 `user_message` 与其它轮次事件同一路由：先找标签、再找分屏列。
- **快聊接力的 pair 切到别的项目后点「执行」无反应**：归属校验此前拿
  `pair.project_id` 与当前项目比对，快聊 pair（project_id 为空）只要当前项目
  不是空就报 `relay_not_found`；前端 finally 的 render 又把错误覆盖成旧的暂停
  提示，看起来完全没反应。现在归属跟随主屏会话——快聊 pair 在任意当前项目下
  都可本地操作，项目 pair 仍按项目隔离；执行失败原因不再被状态行覆盖。
- **交接复述核验的 3 次重试没有任何反馈**：驳回理由此前没有写回下一次复述请求，
  三次提问一字不差，模型只会重复同一个错误、白白用尽次数。现在第二次起带上
  上一次的驳回 / 结构不合格原因，要求针对性修正。
- **核验失败暂停后点「执行」的承诺没兑现**：面板写着「点执行由你确认后继续」，
  实际会再跑一遍同样的核验、多半再次暂停。现在核验失败后的手动执行视为人工
  确认这一次交接，跳过该次复述协商（一次性，后续换手照常核验）。
- **快聊里的接力副屏跑到当前项目**：主屏是快聊（无项目）时，副屏会话会按
  「快聊按当前项目收编」落到当时选中的项目里，工具读写都进了那个项目目录。
  现在副屏跟随主屏的项目归属（快聊→快聊、fast-talk 工作目录），pair 仍按
  当前项目收编以保留归属校验。
- **跑前清单的工具说明与复选框脱节**：团队模板声明了写入 / 命令前缀、但用户没勾
  「本次运行中不再逐次确认」时，工具表仍写「工作目录内写入免确认」——现在「本次」
  列与说明列随勾选实时改写；只读工具的 auto 与复选框无关，不再被误改写成「逐次
  确认」。
- **团队顾问成员编造执行报告**：被 @ 点名干活时，没有工具的顾问型成员会声称
  「已创建文件并运行通过」。唤醒提示词现在按本轮真实工具表显式声明能力边界
  （纯文本顾问 / 可执行 / 规划模式），明确禁止声称未发生的写文件与命令执行。
- **排队提示条被拉满整行**：`.queue-chip` 与用时芯片同族，补 `align-self:
  flex-start` 按内容收缩，不再横贯对话区。
- **会话库写入失败不再静默**：写事务提交后若仍处于事务中、或消息落库后按主键
  读不回来，当场报错并留日志（此前可能表现为「聊了半天、重启全空」）；启动时
  记录实际使用的库文件路径与版本，便于排查两个实例指向不同数据目录。
- **手编非 UTF-8 的 mcp.json / 技能状态文件会让启动崩**：读取路径补
  `UnicodeError` 容错（顶层不是对象也按空配置处理），坏文件不再阻断启动。
- **右侧导航刻度把过程说明也算一格**：minimap 只数对话消息，过程时间线里的中间说明
  （`proc-note`）不再被当成一条助手消息多占一格；过程框本身不是消息，也不参与刻度。
- **重开应用后过程框变成一串空框**：启动时先 `renderHistory` 再挂标签，日志还没进文档，
  历史过程框却用 `isConnected` 判断「框还在不在」——此时恒为 false，于是每条消息都新开
  一个空框、思考行全掉到框外。改用 `logEl.contains` 判断框是否还在本栏；启动首帧与
  普通历史恢复一样按轮合成一个大框。`SW_VERSION` 同步升到 v122，旧壳缓存一并清掉。
- **发送时偶尔把用户消息弄丢**：`send()` 在模板预检 / 建会话的 await 期间用户可能切走
  标签，旧代码仍按 `input` / `curLog()` / `activeTab` 落地——切走后会把另一个会话刚打的
  草稿清掉（表现为「第一句话被吞了」），气泡也塞进别人的日志。现在清输入、加气泡、
  排队提示都按发起时的标签处理（已切走只清该会话记下的草稿，不碰当前输入区）。
  同因的另一处：会话历史请求晚归时不再无条件重画（期间已有实时消息就保留现状），
  避免刚发出的消息被历史回填冲掉。

- **长会话里折叠卡片被压成一条线**：聊天流是列向 flex，子项默认 `flex-shrink: 1`；
  带 `overflow: hidden` 的折叠卡（圆桌 / 团队卡）按规范自动最小尺寸是 0，历史一长就被
  压到只剩边框，看着像内容丢了。聊天流直接子项统一 `flex-shrink: 0`——条目保持自然
  高度，装不下由聊天区自己滚动。
- **历史里一排排空白气泡**：只有工具调用、没有正文的中间消息，工具卡不落库、历史
  重开后就只剩一个空气泡。历史渲染不再画这类空壳（思考行照常保留），消息操作按钮
  也不再多挂一份。
- **接力时有一屏在等权限确认，看板看不出来**：副屏（或主屏）那一轮挂起在确认上时，
  事件只写进它自己的会话，看板永远显示「执行中…」——确认卡躲在另一个往往还没打开
  的标签里，接力卡到单轮超时。后端把确认请求/结束抬成 `relay_pair_permission` 帧，
  看板据此提示「副屏正在等你确认：<工具>」并给「去确认」入口（跳到那一屏并补出
  确认卡；事件到达时该会话还没有标签，也能按后端队列恢复）。
- **接力轮失败只报「没有产出文本」**：上游 403 / 断网这类引擎级错误被统一写成
  「这一轮没有产出文本，已暂停」，看不出是 Key 或网关的问题。暂停说明里附上真实
  错误原文。
- **「撤销本轮改动」留下本轮新建的空目录**：`write_file` 会隐式建父目录
  （写 `docs/a.txt` 带出 `docs/`），检查点只记文件，回滚后留下空目录看着像没撤干净。
  回滚删除新建文件后，把随之变空、且仍在工作目录内的目录一并收掉（非空目录与
  项目根不动）。
- **系统补记被当成用户消息，可编辑重发并截断会话**：「撤销本轮改动」写进历史的
  「(系统提示) 文件已回滚」是 user 角色（模型需要知道），界面却按用户气泡挂了
  「编辑这条消息并重新发送」——点一下就会把该消息之后的内容全部删掉。消息新增
  `system_note` 标记，补记渲染为虚线提示条、不挂任何消息操作，编辑重发也会被拒绝。
- **短用户消息的气泡比文字宽一截**：外层消息块的收缩宽度被下方那条操作按钮行
  （复制 / 编辑 / 存为提示词三个按钮）撑到 76px，蓝气泡随之拉伸——「你好」两个
  字也被画成一条长胶囊。气泡改为按内容收缩并靠右（`width: fit-content`），长文本
  仍在 70% 宽度上限内正常折行；系统补记条保持铺满整行。
- **重启后「还没有可用的模型服务」，其实早配好了**：停用内置默认 deepseek 且配置里
  没有显式 `default` 时，加载期兜底按预设顺序挑到第一个内置服务 anthropic——它通常
  没填 Key，启动构建直接失败，界面一律显示「没有可用的模型服务」。兜底改为优先挑真正
  能用的（有 Key，含环境变量，或演示模式）；停用/删除默认服务时也不再写死一个候选，
  交回加载期按「能不能用」重选。
- **命令输出里的中文变问号**：`run_command` 按系统首选编码（UTF-8）解码子进程输出，
  中文 Windows 的 cmd / 工具输出实际是 OEM 代码页（cp936）。改用 `GetOEMCP` 判断后
  再解码，GBK 输出不再乱码。
- **白名单「测试这条规则」的结论与实际放行相反**：测试器读的是主权限门缓存，聊天里
  「总是允许」写进的是会话私有门——解释规则前先重载白名单，测试结论与实际一致。
- **本地 zip 技能导入必败**：预览只扫目录、不解压 zip，任何 zip 都被判「没有
  SKILL.md」。预览先按安全成员清单解压到暂存目录再扫描，导入恢复正常。
- **刷新页面后团队成员的确认卡找不回来**：`permission.queue` 只扫主会话 Agent，
  不扫团队编排器里的成员 Agent，刷新即丢卡、成员轮卡到超时。队列扫描面补上
  团队/分屏成员。
- **团队模板的说明在落库时丢失**：`teams.json` 的协作扩展模型没有 `desc` 字段，
  保存团队模板时说明被静默丢弃；补上字段并随模板往返。
- **对抗轮失败只剩一句「没有产出」**：角色调用失败的引擎级错误（403 / 断网）没有
  留痕，报告卡看不出原因；失败原因写进对抗元数据并随轮次呈现。
- **接力面板刷新后不恢复、分屏列可被拖到不可用宽度**：接力面板按扁平 pair 行恢复
  （此前解构层级错、误判为缺接口）；分屏列宽度加 `clamp(260px, …, 100%-420px)`
  下限。顺带修了斜杠菜单提示、日程删除确认、运行巡检设置卡、白名单页失效角标。

## [2.7.0] - 2026-11-11

### 新增

- **文档索引与按问题检索（文档级 RAG）**：新增 `index_documents` /
  `search_documents` 两个工具——把项目内的 PDF / Word / Excel / PPT /
  Markdown / 文本按页切成小块建本地索引（`<项目>/.skysheep/doc-index.sqlite3`，
  增量更新，源文件改过自动标失效），再按问题返回最相关的几块并带文件名与页码；
  长手册不必整本塞进上下文。本机有 Ollama 时自动补向量、走 BM25 + 余弦混合
  检索，没有则纯关键词（中文二元组）照常可用。建索引是写操作、走权限门确认，
  检索只读。
- **回答来源可核（引用溯源）**：`web_fetch` / `web_search` 本轮读过的网页分配
  `[来源 N]` 编号并随工具结果交给模型；最终回答下方渲染一行可点开的来源 chip
  （域名 + 悬停看完整 URL，刷新或重开会话仍在），点开走系统浏览器。
- **记忆检索升级为混合排序**：本机有 Ollama 时，超过阈值的记忆按 BM25（版本号、
  参数名等精确命中）+ 嵌入余弦（同义改写）加权排序；没有 Ollama 仍走一期规则
  评分，行为与之前一致。
- **评测指标化**：评测基线每条用例自动记录结果与耗时，场景可附本轮指标（token、
  工具次数与耗时、确认次数、重试），运行结束写 `evals/.metrics/last-run.json(l)`；
  `python tools/eval_report.py` 可出 Markdown / JSON 报表（含 p50/p95 与逐场景分桶）。
  另附 LLM-as-judge 助手 `evals/judge.py`（需真实模型，不进默认回归）。
- **终端与代码外观可调**：底部终端可在 PowerShell / cmd / Git Bash / WSL 之间
  选 Shell（`ui.json` 的 `term_shell`，只影响新开/重启的标签），终端字体与字号
  即时应用到已开标签；代码块新增独立浅/深色语法配色（GitHub / Solarized /
  One 三套）、代码字号、行号与长行换行开关，设置 · 界面与通知新增「代码外观」
  二级页与浅/深双预览。
- **全局自定义指令**：`~/.skysheep/instructions.md`，每轮注入系统提示词，
  与项目 `AGENTS.md`、全局记忆分开；设置 · 记忆页可直接编辑，最多 8000 字。
- **保持电脑运行 / 关闭到托盘**：设置 · 高级新增「阻止空闲睡眠」（Windows
  `SetThreadExecutionState`，退出时清理）；设置 · 界面与通知新增「关闭窗口时
  直接缩到托盘」（托盘不可用时仍退回三选一）。
- **自动下载更新**：设置 · 关于新增开关，发现新版本后台下载并核对校验和；
  安装仍需用户点「退出并安装」，不静默重启。
- **交互「引导」模式**：运行中发消息可选择排队（旧行为）或注入当前轮
  （下一次模型调用前生效）；圆桌/团队/对抗轮自动回落到排队。
- **消息流显示开关**：可隐藏思考过程、把 `todo_write` 工具卡渲染成任务进度卡。
- **项目软移除 + 管理页**：设置新增「项目」页，把项目从侧栏/项目选择器移除时
  只打 `removed_at` 标记（库版本 13），会话、白名单与自动化全部保留，可在
  「已移除的项目」恢复或彻底删除；页面同时给出会话数、最后活动时间与
  「30 天无活动/无会话」的闲置提示，支持搜索、排序与按疑似闲置筛选。
- **提示词片段支持 `/斜杠命令`**：片段可设 ASCII 别名（`snippets.slash`），
  输入 `/review` 直接插入；内置命令名与重复别名在保存时拒绝，导出/导入一并带上。
- **用量统计补连续天数与最长聊天**：用量页新增「当前/最长连续天数」与
  「最长聊天时长」（首条→末条消息跨度），口径与原有按天/按会话统计一致。

### 变更

- **记忆检索排序口径**：有 Ollama 时由「纯余弦排序」改为「BM25 + 余弦混合」，
  精确编号/术语不再被语义相似度淹掉；无 Ollama 的回落路径逐字节不变。
- **发版流水线补上正文哈希对齐**：打包与 Inno 编译不可逐字节复现，正文里预填的
  sha256（先本地构建取得）与上传阶段重新构建的产物必然对不上。
  `release.py --upload` 现在会在上传前按本次实际产物改正正文里的哈希、提示把
  修正提交上去，发布清单与 `docs/release-notes/README.md` 同步补注。
- **修好「副屏提示不串台」的浏览器回归用例**：2.6.9 收掉模型切换的成功提示后，
  用例仍在断言那条文案；改用权限三档的切换提示（仍走 paneNotice）作载体，
  串台防护的断言不变，CI 的 Playwright 作业恢复绿。

### 修复

- **团队协作实测四处回归修复**：模板显式指定的 AI 总管不再被模板缺省配置
  静默降级；`team=true` 直发也照常消费 grant（成员写文件不再挂 300 秒确认
  等不到人）；排队状态改为按会话广播，发起连接断开后其他端不再永远停在
  「排队」；模板自动池按「服务 × 模型」展开补位，单服务多模型配置下不再
  塌缩成一名队员。
- **接力交接复述核验不再误驳回**：核验方此前只看到「自己刚完成的输出」，看不到
  总任务和双方分工，真实模型会把复述里对任务的正确理解当成凭空添加，连续三次
  驳回、接力卡在换手前。核验提示现在与复述请求使用同一份交接上下文（总任务、
  双方常驻任务、移交方刚完成的输出、接收方上一轮输出），真实模型实测可通过。
- **接力跑满迭代上限不再误报「没有产出文本」**：一轮做完数据收集、成稿、审校
  到达 Agent 迭代上限时，最后一条 assistant 往往只是纯 todo / 工具调用（正文
  0 字），旧逻辑把它当空产出，暂停原因写成「这一轮没有产出文本」。现在读取
  `TurnFinished.stop_reason`，到顶时保留本轮最后一条非空正文，暂停原因明确
  写成「本轮达到迭代上限（N 次工具循环）」，产出与历史都在，点「执行」可由
  这一方继续。
- 帮助里的快捷键清单与实现漂移：`Ctrl+K` 实际已是全局命令面板（原清单仍写
  「切换模型」）；补上 `Ctrl+B` 与 `Ctrl+Tab` 两条实际可用的快捷键。
- **Agent 执行命令时不再弹黑窗口**：桌面版是 GUI 进程、自身没有控制台，
  Agent 每跑一条命令（`cmd.exe` / `git` / `taskkill` 等控制台程序）Windows
  都会新分配一个控制台窗口，屏幕上就一闪一闪地弹终端。现在引擎自有 spawn
  点（run_command 前台与后台、超时树杀、隔离任务的 git、Tailscale 探测）
  统一带 `CREATE_NO_WINDOW`：命令行为、管道输出、退出码与树杀全不受影响，
  只是不再显示窗口；终端面板里「Agent」只读镜像照旧能看到每条命令与输出。

- **工厂「全景」不再局部放大**：取景改回整个场景的包围盒——台地、厂区坪与
  九宫格外的料场 / 罐区 / 冷却塔群一起入画，外圈设施不再被画幅边裁断；在
  聚焦档里点「全景」也真正回到「一眼看全」的画幅（以前重算的是同一个厂区
  坪框，画面不变，看着像按钮失灵）。近看仍走聚焦档：点厂区标题飞过去，
  Esc 或「全景」返回，机台名与计时照旧在近景出现。

- **分屏列的模型菜单与主栏统一**：在副屏（分屏列）点模型徽章，弹出的还是分屏
  功能上线时的旧版平铺清单——所有服务的模型混在一起、按「默认 / 自定义」分组、
  没配 Key 的服务也列出来，与主栏的「服务 → 模型」两级菜单完全两样。现在两处
  共用同一套菜单：只列配好 Key 的服务、当前模型打 ✓ 并自动展开所在服务、带
  「视觉」标签与「★ 新会话默认」标记；选中后仍只切换这一栏的会话
  （`session.model_switch`），主栏与其他会话不受影响。分屏列关掉时，从它开出
  的菜单一并收起。

## [2.6.9] - 2026-11-09

### 变更

- **官网宣发重做**：首屏改成「让 AI 不再单打独斗」，多模型协作从第 8 屏提到
  第 2 屏，按「协作 / 接力」两条线重排——协作下三张工牌卡（圆桌 / 团队 / 对抗），
  接力单独一张宽卡；首屏切图也收成「协作 / 接力」两档并固定同高，新增分工拓扑条；
  「它真动手」用 `message-ops` 的 diff 与撤销入口讲证据，安全区前置，工厂与更新
  日志降为次级。视觉在纸墨语言
  上做加法：旁注栏编号、印章、版本铅字、统一墨色窗口壳，浅色 `--dim` / `--gold`
  压深过 AA。顺手修掉实机演示两枚 CTA 漏 `.btn`、`Sky-scrape` 大小写、SmartScreen
  相对链接、视频无控件自动播放与 `.rise` 无 JS 时整页不可见。截图按 v2.6.8 重拍：
  主工作台（右侧文件树）、模型服务、日程、用量、协作页五张换新（旧图是 9 月/10 月的
  侧栏与设置导航，`teamroom` 还写着「团队室」），并新增 `relay.webp` 接力工作台实拍，
  官网接力卡从双屏示意换成真实界面。协作卡与接力卡改为无声循环短片（11.5 秒 /
  10 秒，186 KB / 101 KB，H.264）：进视口才播、离开暂停，点按或回车可暂停，
  `prefers-reduced-motion` 下不自动播并给出播放控件。
- **Release 正文改成双层结构**：新增 `docs/release-notes/` 的功能版 / 修复版两套
  模板（收益在前、工程明细折叠、必须有 1 张图）与 `engine/tools/check_release_notes.py`
  机械校验（版本号、安装包名、sha256、图片、句中硬折行）；`release.py --upload`
  找不到本版正文会拒绝上传，堵住「线上停在占位正文」。
- **版本号第七处**：`check_versions.py` 增加 `index.html` 的 `data-current-version`
  校验，官网对外版本不再靠手工对齐。
- **成功操作的提示收掉一批**：点「保存 / 恢复 / 删除 / 置顶 / 切换模型」这类操作
  不再弹「✓ 已保存」式的 toast——列表与状态本身的变化就是确认，反复弹提示反而是
  噪音。只保留失败提示与需要指路的信息（如「已停用…可在『已停用的服务』里恢复」
  「已归档…点侧栏底部『归档会话』可找回」）。覆盖会话菜单、归档管理、模型服务、
  技能、子代理、Mods、白名单导入、高级设置、渠道、备份迁移等页面。

### 修复

- **添加自定义服务：勾选检测到的模型即可直接添加**：模型名输入框空着时，第一个
  勾选的模型自动成为「当前使用」，不再被「请填写要使用的模型名」拦住；检测列表每行
  带「当前使用」角标与「设为当前」按钮（只改当前模型、不动勾选）。勾选状态改按值
  记录，搜索筛选后已勾选项不再丢失。
- **接力不再标注「实验性」**：官网与两份 README 统一成「协作 / 接力两条并列线，
  圆桌 / 团队 / 对抗归在协作下」，删掉「（实验性）」「整体冻结中」的措辞；README 的
  「团队室」改称「协作页」，与界面术语表 2026-11-06 的改名对齐。
- **接力副屏的命名跟随主屏**：副屏会话标题从固定的「接力 · 副屏」改为
  「主屏名 · 副屏」（主屏还没有标题时保持原名），主屏改名或首轮自动标题落地后，
  在飞接力的副屏标题自动对齐；分屏列头与接力看板的「副屏」胶囊即时同步，
  不再需要手动刷新。
- **子代理的模型选择换成纸面弹层**：设置 · 子代理的「使用模型」从原生下拉换成
  与主/辅模型菜单同款的弹层（默认/自定义页签、服务头像、未配 Key 标 ⚠），
  弹窗里点选不再被系统灰高亮打断纸墨风格；「跟随全局」始终在第一行。
- **局域网页的「服务端口」行对齐**：输入框与「保存」按钮此前一个按中线、一个按
  基线排，上下错位约 7px；整行改为 flex 中线对齐、按钮定高 34px，不再靠内边距凑齐。

## [2.6.8] - 2026-11-07

### 变更

- **官网与两份 README 的对外口径改成「协作 / 接力」两条并列线**：此前笼统写成
  「多模型协作」，现在官网多模型区拆成 Line 01 协作（圆桌 / 团队 / 对抗，三种形态
  一套模板）与 Line 02 接力（两个会话按轮交接，补上主副屏流程与复述 / 核验 / 盘点
  三步），接力从尾部小注升级为并列分块；首屏、事实条、场景卡、FAQ、页脚与 meta
  description 同步改口径。两份 README 对应小节改成「两条线，协作与接力」，能力一览、
  完整清单与对比表同步。产品功能零改动，只是把原来的事说清楚。

### 修复

- **点「退出并安装」会弹出一个 `ping -n 3 127.0.0.1` 的终端窗口**：更新助手
  `apply-update.cmd` 里用 ping 做 2 秒等待（应用先退出、单实例互斥体释放），
  而助手是以 `DETACHED_PROCESS` 拉起的——cmd 没有控制台，里面的 ping 是控制台
  程序，系统就给它新分配一个控制台。Win11 默认终端是 Windows Terminal，于是
  那个窗口带着命令行标题弹出来（约 2 秒后自己关掉）。改为 `CREATE_NO_WINDOW`
  起 cmd（隐藏控制台，ping 继承它）：等待照常生效，窗口不再出现。

- **应用内更新下载慢、断流从头再来**：安装包 42MB 托管在 GitHub Releases，国内
  直连实测 89~358 KB/s，而机器上开着的系统代理可到 0.9~1.8 MB/s；旧链路只在
  「连接根本建立不起来」时才回退代理，于是「直连能连但被限速」的机器永远走最慢
  那条路，且下载一失败就丢弃 `.part`、下次从 0 重来。现在 ① 下载前对直连与每条
  代理候选各拉一小段实测吞吐，按快慢排序后再下（没有代理候选时零探测开销）；
  ② `.part` 保留并 `Range` 续传，换路也接着下（服务端不认 Range 就整包重写，
  校验失败必丢坏前缀）；③ 下载过程推送 `update_progress`，关于页显示百分比 /
  速率 / 预计剩余，完成时如实注明「已走系统代理加速」。三道防线（sha256 / MZ 头 /
  体积上限）与硬编码更新源不变，另加更新链路主机白名单（仅 `github.com` 与
  `*.githubusercontent.com`；环回、内网、任意第三方地址一律拒绝，含跳转后的最终
  地址），落点统一钉在系统临时目录内。

## [2.6.7] - 2026-11-07

### 修复

- **并发只读批绕过出站密钥预拒绝（高危）**：并发只读批对第 2..n 个成员只做
  `needs_confirm` 预检、不再过 `authorize`，而基类 `PermissionGate.needs_confirm`
  的 READONLY 分支没有出站扫描——已知密钥（config.toml / mcp.json 里的真实凭据）
  可以在同一条消息里连发两个只读工具（如 web_fetch / web_search）零确认外发。
  现在 READONLY 分支照协作门已有的写法补上出站扫描：已知密钥命中即要求确认，
  批路径回退串行走 authorize 的预拒绝；无头 / 渠道 / 子代理等子类门一并生效。
- **前缀白名单对「任意执行面」整族收窄（高危）**：`tar x --to-command=…`、
  `npm install <远程包>`（远程包的 postinstall 即任意代码执行）这类「两词前缀 =
  整族放行」的命令，此前批准一次就会沉淀成永久免确认规则——模板通道早有同款
  收窄，手工白名单与「总是允许」自动沉淀两条通道漏了。现在匹配与沉淀两侧都按
  任意执行面清单收窄，历史遗留的危险前缀规则不再命中；`git commit`、
  `npm run build` 等逐条批准的正常前缀不受影响（`npm run` 在沉淀时收窄为
  「同参数命令才免确认」，变体重新走确认）。
- **导入技能确认弹窗必然报错（高危）**：「场景模板下线」删掉了 officialNote 的
  定义却漏删模板串里的引用，文件夹 / .zip / 网址三种装法共用的两段式安装确认
  一打开就报「✗ officialNote is not defined」，网址安装走不下去。删掉残留引用，
  并给弹窗插值加护栏测试。
- **桌面壳「鼠标侧键 / 触控板后退」的系统级吞并从未生效（高危）**：
  SetWindowLongPtrW 的窗口过程参数按整数声明，传回调必抛 ArgumentError、被启动
  兜底吞成日志——关掉滑动历史导航的钩子一次都没装上。改为按窗口过程类型声明
  （同托盘写法），真实窗口实测侧键后退 / 前进被吞、普通消息照常转发。
- **远程连接读到别的会话的诊断**：`diagnostics.turn_breakdown` 的远程分支读全局
  活动会话指针，违反本模块声明的连接级授权基线——远程连接绑定会话 X 时，本机
  窗口切到 Y 就会拿到 Y 的轮次耗时 / 工具 / token 拆解。改照检查点作用域同款
  收敛到连接绑定会话（未绑定一律查不到），并收掉空会话时的二次回退。
- **网页工具会话串页与 SSRF 逐动作复核**：web_page 的常驻标签页没有动作级互斥，
  并行会话 / 定时任务的动作会交错操作同一页面（A 会话可能读到 B 导航后的页面，
  共享连接还会互相吞响应），现在每个动作全程串行；extract / click / press /
  screenshot 前后对当前页地址补逐动作复核，模块注释如实写明浏览器自身 DNS 的
  残余窗口（根除需代理级钉连）。
- **事件循环阻塞与资源泄漏一批**：read_file 的全文读盘与编码探测、浏览器数据的
  状态统计与「清除数据」（GB 级 WebView2 缓存期间全部会话的流式输出停摆）移进
  线程池；「测试连接」对话段的 SDK 客户端在成功 / 失败路径都确定性关闭（此前
  每点一次泄漏一个 httpx 连接池）。
- **长会话压缩在小窗口模型上失效**：compact_history 的摘要请求只有单条截断、
  没有总量上限，历史逼近触发线时摘要请求自身就放不进窗口，之后自动压缩与手动
  /compact 一直失败。摘要请求现在有总量预算（按剩余上下文折算，超预算从最旧起
  等比压缩带标记），落盘原文的 Spill 机制不变。
- **编码与原子写纪律收口一批**：子代理任务簿、团队常驻状态等四处「坏文件容错」
  读取接不住 UnicodeDecodeError（GBK 编码的状态文件会让应用启动直接崩）；隔离
  worktree 对 `.git/info/exclude` 的直写会把 GBK 注释固化成乱码；`skysheep config
  init` 的模板写入写一半会留半截 TOML；workspace-trust.json 的两处手写临时文件
  写入缺 fsync 与失败清理——全部改走 textio 编码探测与原子写。
- **子代理事件收编进无头协议**：subagent_spawned / subagent_event /
  task_finished 此前以裸 dict 直达前端、绕过 events.py 契约，无头运行
  （`skysheep run --output stream`）里子代理过程一个事件都没有。三种事件现在
  进 AgentEvent 联合（kind 与字段不变，前端无感），无头流与 WS 消费同一套。
- **统计与并发竞态一批**：轮级统计（工具数 / 总耗时 / 重试次数）从不重置，
  TurnFinished 报的是会话累计值、「本轮已自动重试 N 次」会把上一轮次数算进来，
  现在逐轮重置；接力主副屏首次启动加并发锁，两个窗口同时点不再建出两条 pair、
  双 worker 交替空转；流水线删除补事务边界，取消 / 并发下不再留半删除孤儿节点。
- **Mods 确认安装不按模式路由**：Claude 兼容模式下本地安装 Mods，启用名单写进
  quickjs 的配置表——接口报「已启用」实际未激活，还误开 quickjs 总开关，切回
  模式时全部 Mod 被静默启用。读侧写侧都按当前模式路由（与其他写路径同款）。
- **键盘输入超 BMP 字符静默截断**：电脑控制的 keyboard 工具把码点直接塞 16 位
  扫描码，emoji、CJK 扩展 B 等增补平面字符被截成错误按键还报「已输入 N 个
  字符」。超 BMP 码点现在拆成 UTF-16 高低代理项各发一个事件，由接收应用重组。
- **微信扫码登录轮询参数未编码**：服务器下发的 qrcode 裸拼进 query（同函数里的
  verify_code 却做了编码），含 + / & 的令牌会让轮询请求变形，扫码确认后永远
  停在等待且无报错。对 qrcode 同样做 URL 编码（对齐官方实现）。
- **前端一批**：记忆图谱把模型可控的主题与文件 id 未转义拼进 SVG 属性（CSP 挡住
  脚本执行，但 iframe / meta 伪装仍成立），补转义；图谱观察器随渲染次数无上界
  累积（持有整份图谱数据的真泄漏），挂载前先断开旧的；新建流水线弹窗删中间
  节点后依赖勾选还指向旧行号（落库时被静默丢弃成错误依赖图），删除时按新旧
  索引映射重写勾选；设置·关于页排版过密，分段留白并合并重复的「说明」折叠。
- **search_history 工具补 MCP 四注解**：纯读召回工具此前落回基类缺省、对外标注
  成「可能有破坏性」，注解点名清单也漏收——显式声明（只读、非破坏、幂等、
  不触网）并收进测试清单，漂移从此被测试拦住。
- **发布脚本不再泄露签名密码**：signtool 的 PFX 密码此前随完整命令行打进 stdout
  与失败信息（本机其他进程也能从进程列表读到）；打印与报错统一打码，sha1 证书
  指纹在场时优先走证书存储路径（密码不进进程参数）。

## [2.6.6] - 2026-11-06

### 新增

- **协作模板（L1）**：圆桌 / 团队 / 对抗统一成「协作模板」——三个内置模板
  （圆桌·多模型评审 / 团队·交付小组 / 对抗·代码审查）+ 用户可复制、编辑、删除的
  模板画廊；团队模板可声明 `needs`（只读 / 可写 / 可执行）与工具白名单，跑前弹
  一次授权清单，「本次运行中不再逐次确认」只免模板声明过、且落在工作目录内的写入
  与命令前缀（删除、DANGEROUS、引擎主目录 / 目录外写入仍逐次确认；模板 schema
  里没有 gate 字段，数据永远关不掉权限门）。新增 `collab.template_list/save/remove`、
  `collab.preview`，`chat.send` 支持 `template` / `grant`；侧栏「团队」入口与右面板
  「团队室」页签统一为「协作」，协作页空态改成仪表盘（快速开始模板 + 最近协作记录 + 管理模板入口），协作菜单改列模板（内置 / 我的），
  分屏列同样支持按栏选模板。
- **接力与破坏性操作的级联收敛**（接力模式设计 §7 必须级要求的实现）：删除会话 /
  清项目前先找出关联的非终态接力（串行任务的绑定会话、主副屏 pair 的任一侧，或项目
  内全部接力），取消在飞 worker 并标 interrupted（附「关联会话或项目被删除」原因并
  广播快照），再执行删除；库内接力历史行保留只读，不做级联隐删，删除结果带
  `relay_converged` 清单说明关联历史。恢复备份 / 完整导入在换库前 `relay_freeze_all`
  冻结全部接力运行（取消串行与主副屏 worker、清内存登记、不复用旧内存 owner；失败
  路径保持冻结），替换完成后按重启恢复——新库非终态任务标 interrupted（旧 token 作废），
  不自动重放。备份 / 导出预检补上接力盲区：接力 worker 的写不在普通轮 busy 预检的
  runtimes 视野里（串行路径走 detached provider，主副屏轮间隙与交接核验窗口也不挂
  run_task），备份入口单独盘点 `relay_inflight`，有在飞接力即拒绝。新增
  `relay_inflight` / `relay_freeze_all` / `relay_converge_for_deletion` /
  `relay_after_store_replace`（backend_parts/relay.py）与
  `relay_tasks_by_session` / `relay_pairs_by_session`（session/store.py）。
- **协作行为评测回归基线**（CHANGELOG [2.6.3] P29「另批」项落地）：evals 新增
  `test_eval_collab_scenarios.py` 三个种子场景（fake provider 池化驱动真实
  ServerBackend 协作管道，不联网、临时 home 隔离、evals conftest 自动打 eval 标记）：
  圆桌融合（主席也出草稿 + 两成员独立作答 + 主席融合——草稿不进主历史、融合答案带
  roundtable 元数据落库、融合输入含全部草稿）、团队闭环（AI 总管拆解 → 派工 → 验收 →
  交付——《交付说明》随 team_finished 落库、user+assistant 成对可审计、工单板走完
  状态机、用量按角色入账）、对抗裁决（四阶段流水线——裁决统计随 adversarial_finished
  下发、终审报告带对抗元数据落库）。评测断言只看事件序列 / 元数据 / 落库后果，不评
  文本质量；总管脚本按「轮内续跑」语义排布，闭环每一步的脚本位确定、不依赖时序。
  场景本体放 tests/test_collab_scenarios.py 并进默认套件（协作组装行为进默认回归；
  evals 目录的用例被 addopts 在收集期剔除，直接 pytest evals/xxx.py 一条也收不到），
  evals/test_eval_collab_scenarios.py 只做 re-export 挂载进 evals 基线（-m eval 跑
  同一份实现，无两套断言）。
- **接力收敛屏障补全：shell/外部任务**（接力模式设计 §4 三条、§13 重点落实项的
  收尾）：交接门的外部副作用盘点从「只看后台子代理任务」扩到「加上仍存活的后台命令
  进程树」——复用 2.6.4 的后台进程登记面（owner=启动会话、进程存活可查）做 pid 存活
  盘点，接力开始前就在跑的后台命令同样挡住交接，按 `external_effects_unknown` 暂停并
  列出具体命令与进程号；接力自己的轮次开跑时先把会话 runtime 就位（副屏首轮 / 重启后的
  主屏的 runtime 由本轮懒建，不就位就打标会整轮漏置位）再在 agent 上置位接力执行标记并
  随轮清除，工具上下文据此在工具层直接拒绝 `run_command` 的 `background=true`（后台进程
  脱离本轮生命周期，屏障证明不了它静止——明确中文错误让模型改前台执行；用户在同一会话
  里的普通轮不受限，其后台进程由轮首盘点兜住）。轮次与 token 上限
  （cfg.relay.workflow 的 max_steps / token_budget）兜住连续空产出与预算失控，worker 外
  层异常兜底不再把 pair 卡死在 running，收轮带 turn 状态 CAS 守卫（迟到的 abort 不得把
  已成功的 done 轮改写成 cancelled，worker 兜底转暂停不卡 running）。
- **渠道遥控对抗轮**（对抗模式设计 §12 二期项落地）：飞书/微信新增 `/对抗 <内容>`
  斜杠命令（别名 `/adversarial`），余下文本即被审内容——改写成普通消息走渠道既有的
  排队 / 串行 / busy 提示与回复路径，本轮经 `channel_run(adversarial=True)` 接到与
  chat.send 同一条执行链（`_run_turn_pipeline` 的对抗分支，含与进行中团队的同轮互斥、
  四角色事件流与报告落库）；角色未指定按对抗设计 §2 自动补位（已配置服务按序补齐，
  裁判由本会话模型担任），终审报告随回复发回聊天窗口，报告消息带对抗元数据落库
  （前端对抗卡与「发现转团队工单」的事实源不变，渠道里跑的对抗轮在桌面上照常可回看、
  可转单）。对抗消息不参与多消息合并（恒单条成批，普通批次在遇到它时按到达位置
  提前收口），避免被审内容被前后的话稀释；渠道命令面刻意不带逐角色下拉——那是桌面端
  弹层的活，渠道是受限遥控端。`/help` 命令表带上 `/对抗` 用法。
- **定时团队二期：系统计划任务入口支持团队任务**（团队模式设计 §14.6 明列的二期实现项）：
  `skysheep cron run <task_id>` 不再对 mode=team 报错拒绝——与后端扫描触发共用同一条
  执行链。团队轮本体从后端 `_execute_cron_team_turn` 提取为共享核心
  `run_cron_team_turn_core`（automation 模块级，宿主差异全部参数注入：模板册 / 工具表 /
  成员 provider 构建 / 常驻登记册与存活判定 / provider 释放 / 用量入账后的预算告警钩子），
  CLI 侧在 `_assemble_headless_engine` 装配链补上建队模板册（teams.json）与成员解析等价物
  （未知服务降级 build_error，与后端同一容错面），mode 分流后团队任务按模板建队、AI 总管
  自动闭环，《交付说明》走既有收尾（错误回写 / 硬超时 / 渠道推送 / 运行账本 / CAS 认领
  全沿用）。CLI 入口不复用常驻队伍：跨进程无从核对登记的队伍是否仍在应用内活动
  （resident_live 缺席），复用会并行建出第二个编排器写同一 team_id 的频道——缺判定能力
  就整段不复用（每次新建队伍，注册表不动，登记的队伍仍由应用内触发复用）；后端触发路径
  行为零变化（常驻复用照旧）。
- **侧栏「团队」常驻入口（团队模式设计 §15.3.5）**：常驻团队落地后团队「常在」，侧栏
  新增「团队」项——点击直接打开团队室页签，条目挂活动团队数角标（展开态条目右端与
  折叠栏图标右上角两处成套），插在「接力」之后、与折叠栏图标条同序。角标计「常驻登记
  的团队 + 当前会话进行中的团队」（去重）：进行中的团队以 team.get / team.room 既有
  权威回包对齐（切会话、团队室装载、起队校准三处顺路喂入，起队事件即时计数、终态清位）；
  跨会话锚是常驻登记册 team_resident.json 的 team_id 集合，前端按权威信号（快照 resident
  标志、resident_get 探询、set/clear 回包）维护本地镜像（localStorage，正负都收——册内
  本页从未探过的登记计数不到，探到即补上），后端不给枚举入口的既有口径不变。数据面
  纯前端、零新后端方法。
- **接力的「交接前复述核验」与副作用收敛门**：自动交替换手不再「轮到即执行」——
  接收方先做一次无工具复述（目标 / 已完成 / 待办 / 计划 / 不确定五节，服务端做
  结构校验），移交方对照自己刚完成的输出核验，通过才真正开轮，复述随之注入
  下一轮指令；驳回带理由重述，默认三次不通过就暂停等人。看板新增
  「交接前复述核验」开关（默认开，人工逐轮批准时自动跳过）、轮次卡显示核验徽标
  （含第几次通过）、状态行提示复述 / 核验进度。另在每轮开跑前盘点两个会话名下
  仍在运行的后台子代理任务，收敛不了就按「外部副作用未知」暂停并列出具体任务，
  等它完成或取消后再继续。
- **二十套新主题（浅色十套 / 深色十套）**：设置 · 外观的主题选择从六套扩到二十六套。
  浅色新增青提（青提绿 × 雾蓝）、豆沙（豆沙灰 × 灰苔藓绿）、芥末（芥末黄 × 雾霾灰）、
  嫩芽（嫩芽绿 × 米杏色）、银笺（银白 × 合欢红）、刃银（刃银 × 鞘蓝）、
  樱粉（浅粉 × 天蓝）、草兰（草绿 × 紫兰）、菀雾（菀雾紫 × 晴霜白）、
  醇巧（醇巧 × 蜜黄）；深色新增深海（深海邃蓝）、赤青（赤赭红 × 冰湖青）、
  雾紫（雾柔紫 × 晨青绿）、青柠（青柠绿 × 浅紫）、胭脂（烈粉红 × 琉璃金）、
  曜金（曜黑 × 灿黄）、墨朱（墨绿 × 朱红）、沉海（沉海墨 × 幽萤青）、
  浓巧（浓巧 × 杏桃）、丹金（丹红 × 古金）。逐套校准正文、链接与主按钮对比度
  （正文/浅色小字 AA），标题栏、启动动画与失败页同步换色；「跟随系统」深浅落点
  下拉与定时切换自动带上新主题，首帧注入与旧版 light/dark 映射不变。
- **主题设置收成二级页**：设置 · 界面与通知只留一张「当前主题」卡（色板 + 名称 +
  更改入口），完整二十六套色板与跟随系统 / 定时切换进独立「主题」页，页头返回按钮
  回到界面与通知；主题卡仍即时生效并保存，设置内搜索可直接跳到该页。

### 变更

- **「添加自定义模型服务」改为页内表单**：设置 · 模型服务右上角的添加入口不再弹窗，
  改成与服务详情页同一套「列表 → 表单 → 返回列表」的页内视图：服务类型 / 名称 /
  base_url（带端点预览）/ API Key / 模型名 +「检测」多选、以及「添加后立即切换」
  「设为默认」两个勾选项全部保留；校验与检测失败在表单内就地报错，填了一半点返回
  或取消会先确认丢弃，输入框内回车即添加。

### 修复

- **接力轮间隙误杀与副屏复用**：`stop` 与级联收敛按 `current` 取消会话轮之前，先以库为准核对最新轮仍 running 且轮号 / 侧位一致（`_relay_pair_turn_in_flight` / `relay_pair_latest_turn`）——`current` 在交接协商窗口不清零，此前会把用户在同一会话里自己新起、正在飞的轮一起取消；「接力轮真在跑时 stop 可取消」的语义不变。`relay_peer_session` 的复用查询同时排除已被 `relay_pairs` 引用的空会话（被占即新建，`exclude_pair_id` 放行自己 pair 的重绑）——同项目两份接力不再绑到同一条副屏、轮次交错互当上下文，一条副屏只属于一份接力。
- **接力副屏收起后「小羊」跳位**：分屏 / 预览分栏打开时宠物按 CSS 被 `display:none`
  藏起来，而同一时刻对话区正被让出右侧宽度——ResizeObserver 仍按变窄后的容器做
  「横向收敛」，把小羊落点改写成窄容器里的坐标；关掉副屏它只是重新可见，坐标早已
  留在左边（再开一次继续往左收，表现为「乱跳」）。现在隐藏期间不做任何归位/重力
  结算（归位、容器尺寸观察、下落逐帧三处都先判可见），重新可见时再按真实宽度归位，
  关掉副屏小羊回到原处。
- **源码运行默认使用 dev 数据目录**：库结构会单向迁移，源码版与安装版共用
  `~/.skysheep` 时，装旧版的用户下一次启动就会被「库版本过新」拒之门外
  （2026-11-06 一天内复发两次）。现在非打包运行（`uv run skysheep app`、
  `engine/SkySheep.pyw`、示例脚本）默认身份为 `dev`——数据目录、单实例互斥体、
  窗口标题、开机自启值名一并落到 `~/.skysheep-dev`，与 `启动SkySheep.bat` 默认一致；
  安装版（PyInstaller 打包，`sys.frozen`）行为完全不变，
  `SKYSHEEP_HOME` / `SKYSHEEP_INSTANCE` 显式指定仍然优先。

## [2.6.5] - 2026-11-05

### 变更

- **设置页三处收口（只动结构与入口，不减功能）**：
  - 「提示词」不再是独立设置页，整卡并进「全局记忆」页（导航去掉「提示词」一项）；
  - 「多模型协作」独立成页：圆桌 / 团队 / 对抗 / 接力四张卡从「技能与工具」页搬出，
    技能页只留技能与工具配置；接力功能保留，入口与工作台不变；
  - 「关于」页重排为三组：关于（含数据与隐私）/ 数据（数据管理、存储、备份、导入导出）/
    迁移（跨机迁移）。
- 右面板「MCP / Skills」的技能段收掉「管理与安装」入口行：管理列表本就常驻在
  总览卡正下方，这张卡只剩重复——技能总数与本项目生效数并进列表工具条的提示行，
  不丢概览信息。设置页里的入口行不变（仍是进独立技能页的导航）。

### 修复

- **在途落库的边界时序**：用户消息与助手消息两个边界改为强制落库、不再吃 1 秒节流
  （节流原本只该压工具边界的写锁竞争）。慢机 / 高负载下「事件已到、库里还没有」的
  窗口就此消失——崩溃或强退后，刚发出的一句与刚答完的一段都还在。
- **设置页行内按钮与表单标签对齐**：「存储占用与清理」的账本行拆成
  「名称 / 条数 / 动作」三段分列（三行按钮同一起点），占用总览三项一组，
  VACUUM 收进卡片头与「刷新」同组；表单标签列 96px → 112px，子代理基础设置
  单独放宽到 168px，修掉「成员历史上下文」「每日 token 预算」「子代理报告保留」
  等标签折行；钩子空态改为左对齐小字；手机控制的端口说明另起一行，
  保存按钮不再夹在输入框和说明文字之间。

### 移除

- **工厂看板「回放今天」下线**：工具栏的「回放」按钮、回放进度条、`toggleReplay()` /
  `drawReplay()` / `replayTick()` 状态机与相关文案一并移除。场景仍保留实时包裹、
  成品垛与返工堆三条「看得见的现场」；回看历史运行请用「全部运行」列表或运行中心。

- **场景模板（内置官方技能包）整体下线**：设置 · 技能页的「场景模板」卡片、
  随包内置的 22 个中文场景技能包（仓库根 `skills-gallery/`）、`skills.gallery`
  接口与相关打包/发版校验一并移除。技能导入仍走既有的文件夹 / .zip / 链接
  导入与「本机现存」扫描；已装进 `~/.skysheep/skills` 的旧模板技能不受影响，
  可照常在技能列表里停用或删除。

## [2.6.4] - 2026-11-04

### 新增

- **预览分栏 + 独立预览窗**：浏览器预览（网页 / 本地 HTML / 图片）不再只能挤在右侧
  面板——工具栏「分栏」把它搬到主区与对话并排，左缘拖手调宽（双击回 50/50、
  拖动中 Esc 还原），宽度与开关记 ui.json（`preview_w` / `preview_split` /
  `preview_url`），重启原样恢复；「收栏」搬回右侧面板，✕ 直接关掉。写文件卡片上的
  「在浏览器面板预览」默认走分栏（窄屏自动退回右面板）。新增 **`preview.open_window`**：
  桌面壳在同一进程开一个 WebView2 子窗口（共享 profile，关掉不影响应用，主窗口关闭
  时一并收掉），浏览器模式 / 手机远端退回 `window.open`。预览分栏与会话分屏互斥
  （同一块右侧空间只放一层），切项目时清空预览地址并收起分栏。

- **压缩落盘 + 历史召回（Super-agent「Inline / Spill」的最小可用版）**：
  历史压缩不再只留一份有损摘要——被摘要替换的原文按 `[ROLE] 正文` 落盘到
  `<项目>/.skysheep/transcripts/<会话>-<时间>.md`（无项目态落 `~/.skysheep/transcripts/`），
  摘要末尾附可续读路径，新增只读工具 **`search_history`** 按关键词在本会话
  历史里召回原文（多条命中、带 seq 锚点，跨会话搜索仍是界面搜索框的活）。
  摘要丢掉的路径、数字、报错原文从此可回溯；落盘失败只降级为「只摘要」，
  不拖垮压缩本身。

- **后台进程结束回灌**：`run_command(background=true)` 起的进程退出时记一条
  提示（退出码 + 尾部输出），宿主在下一轮开头与子代理终态注记同一口径注入，
  模型不必再自己烧轮次 `action="read"` 轮询。主动 `action="kill"` 的不发提示
  （结果已知，别白耗上下文）。写提示在 watcher 线程、读在事件循环，加锁保护。

- **渠道话题分会话与多消息合并**：飞书群话题（`thread_id` / `root_id` /
  `parent_id`）成为会话键的一部分（`feishu#<topic>`），同一群里互不相干的多段
  讨论不再挤进一个会话互相污染；平台给不出话题键时仍按平台名分会话，老绑定
  不需要迁移。连续消息改为**一批一轮**（最多 3 条合并、编号说明），连发
  「改这个 / 顺便跑测试」不再拆成三轮白烧 token；`/stop` 同时丢弃排队中的消息。

- **渠道输出纪律**：渠道会话的系统提示词追加 IM 说话规范（结论先给、
  默认 100 字内、不贴日志代码、只问一个待拍板问题）。约束下在生成侧——按长度
  截断会把结论切掉，用户还以为 Agent 没做完。

- **运行巡检（Watchdog 的本地便宜版）**：`run_timeout_minutes` 只管跑完没跑完、
  「连续失败告警」只管错没错，都不回答「跑完了但跑歪了」。新增事后巡检：每
  `interval_hours`（默认 12 小时）最多一次，把最近 `hours`（默认 24 小时）的
  终态运行压成一张紧凑表问模型一个问题——有没有无效循环或偏离任务目标；
  结论落 `~/.skysheep/reports/inspect-*.md`（只留最近 30 份）并可推渠道。
  **只建议、不自动改配置**；只吃账本字段，不读会话正文。设置与方法：
  `automation.inspect_status` / `inspect_save` / `inspect_now`（后两个 local_only），
  开关默认关；样本不足（少于 3 条）不消耗巡检时钟。

- **工厂抽屉处置台**：点开机台首屏先给一句话诊断（厂区不可用 / 已暂停 / 缺预授权 /
  连续失败 / 上次失败 / 跑完但有拦截 / 没有产出）和一个主按钮，没病就不出现。
  能一键修的（补预授权）就地修——`factory.grant_tools` 两步确认、只增不减；
  修不了的把最近运行史写成开场白交给 Agent（只预填、不代发）；配置本身错了才去
  编辑页，编排线的对应动作统一导到编排编辑器。体检新增最近一次的错误归因与
  7 天被拦工具并集，`pending_tools` 再按当前名单过滤，补完权限不会继续喊；
  「跑完但被拦」不再显示成「已完成」。

- **工厂观战补两处「看不见的状态」**：live 抽屉现在显示运行中心的进行态
  （排队中 / 正在思考 / 正在执行 `write_file` / 等待确认），「等待确认」不再按
  「5 分钟无更新」判成疑似卡死，设置抽屉入口有等待时直接报「等你确认 N · 在跑 M」。
  运行账本新增 `config_snapshot`（schema 升级）：详情末尾的「本轮配置」给出开跑时的
  提示词首段、预授权与形态（定时团队带模板名，编排工位带类型与超时）——配置是
  原地改的，改完再看历史运行也能分清「配置改坏了」还是「环境坏了」。
  「让 Agent 看看」的预填报告把运行记录标成参考资料并逐行包成引用块，记录里的
  文字不会被当成新指令。

- **产线级模型**：定时任务可以单独指定模型服务与模型（`cron_tasks.provider_name` /
  `model`，schema v10；空 = 跟随全局）——日报用便宜模型、周报用强模型，不用再改
  全局「当前使用服务」。到点执行走独立 provider（不碰全局记账），用量按实际
  服务 / 模型入账，服务被删或 Key 失效按本轮失败收尾并给出中文归因；
  自动化页任务弹窗新增「模型（可选）」（服务清单与设置页同源，模型留空 = 服务
  默认，团队任务的模型仍由模板决定），工厂机台的悬停 / 抽屉 / 聚焦名牌与运行
  详情「本轮配置」同步显示。

- **验收工位**：定时任务可选「跑完后让验收模型判一次」（`cron_tasks.review`，默认关，
  schema v11）。轮末一次只读、不联网、单轮的模型调用判断产出是否真完成，结论落
  `outcome` / `review_note`（`outcome_source=reviewer`），运行详情显示「（验收判定）」
  与判定理由。**只能降级**——被门控拦过的轮次不会被评成做成；验收超时 / 上游报错 /
  输出不可解析时保留自动判定并写明原因，验收本身永远不会把跑完的任务改成失败。
  评审沿用这条产线自己的服务（不把任务内容额外发给另一家），token 记入
  `usage_log`；桌面与 CLI 的 `cron run` 同口径。

### 变更

- **聊天界面交互精修**：中文输入法组字中的回车不再误发（`isComposing` /
  keyCode 229，选字结束后 500ms 收尾窗内也拦；吞掉伴生 Enter 后立即复位
  时间戳，选完词马上再按一次回车仍能正常发送）；流式跟底阈值改为 40px、
  超过 120px 才出「跳至最新」浮标；分屏拖拽加透明遮罩，拖拽中 Esc 还原原比例、
  双击回 50/50、左栏超过 82% 松手自动收起右栏；长文件名中间省略且完整保留
  后缀（完整路径进 title）。视觉底座同步收紧：容器内按钮去边框、hover 只换
  底色，描边改 inset box-shadow；输入框聚焦去 outline、加深双环；外圆角按
  「内圆角 + 内边距」嵌套；折叠改 grid 0fr↔1fr；流式新字符 blur(6px)
  120ms 渐显、字间 30ms；复制对勾 2.5s 自隐并带弹簧反馈。深色三主题改为
  1–3% 明度的四层背景、字重整体降 40，并清除纯黑描边与 #000。

- **按 desktop-agent-ui 规范做了一轮界面精致度收敛**：字号阶梯从 6 档收到
  12 / 14 / 16 / 20 四档（画布/环形仪表等图形标注除外）；HTML 与前端 JS
  里作为分隔符的中点「·」全部改成 `&nbsp;&nbsp;` / `\u00a0\u00a0` 留白；
  子代理、通知、对抗发现、检查点条等状态卡的左缘粗色条改为背景微色阶，
  卡片四边保持完整；设置页 90 字以上的长说明自动收进「说明」折叠层
  （含安全/不可逆提示的保持常显）；聊天控件与内容卡改用 0.5px hairline
  描边；聊天流新增 CSS 滚动驱动上下 40px 渐隐（0 JS，减弱动效时关闭）；
  附件托盘接入原生 View Transitions；骨架屏改为 2.0s / 105° 双模动效；
  补了基础 RTL 镜像与代码/终端/路径等强制 LTR 例外，固定像素文字列改 em。

- **输入框聚焦不再用蓝色高亮环**：聊天输入框 / 分屏输入 / 辅助输入 / 文件编辑器的
  聚焦态改为中性描边压深一档（`--text` 混透明，亮底压深、暗底提亮），蓝色留给
  可点交互件；日报与周报两个时刻框、主题「定时切换」的 time 控件统一纸面样式，
  深色主题下不再是一块系统灰底。

### 移除

- **空白会话欢迎卡下线**：新建会话或打开没有消息的会话时，不再显示「欢迎使用」
  卡片与示例任务，空白会话就是空白。随之移除设置 · 界面与通知里的「空白会话欢迎
  卡」开关、`welcome_card` 偏好键（旧 `ui.json` 里残留的键读取时直接忽略）以及
  卡片样式（含右上角「准备开始」角标）；`skills.gallery` 的场景模板不再被欢迎卡
  预取，技能页照常使用。原先锁这条链路的源码契约用例一并删除。

- **首启配置向导下线**：没有可用模型的首次启动不再弹「欢迎使用 SkySheep」三步向导
  （选服务 → 粘贴 Key → 开始），直接进主界面；模型服务统一在 设置 · 模型服务 里配置。
  随之移除 `onboarded` 偏好键（旧 `ui.json` 残留键读取时忽略）与向导专用样式；向导
  里的「先看演示模式」入口一并消失（`demo.enable` 后端方法保留，脚本/测试仍可用）。

### 修复

- **启动失败不再让人干等启动页**：此前只探测本机端口能否连通就判定「服务就绪」，
  端口通只说明 socket 起来了，不代表建库、跑迁移这些 lifespan 初始化成功——启动
  失败与「启动很慢」在界面上无法区分，用户要盯着「正在启动 · 引擎准备中」干等满
  60 秒超时才看到失败页，中途关窗就永远不知道原因（2026-11-04 实测：「会话数据库
  由更新版本的 SkySheep 创建（库版本 11 > 当前程序支持 8）」就是这样被吞掉的）。
  现在以 `server.started`（lifespan 成功后才置位）为唯一就绪信号，服务线程提前
  结束立即判失败（不再干等 60 秒超时），并从 uvicorn 的 ERROR 日志里捞回原始异常
  消息（纯文本 traceback 取最后一行）塞进 `SystemExit`，启动失败页直接显示真原因；
  超时预算与「慢≠死」的约定不变。回归用例见 `tests/test_startup_readiness.py`。


- **Agent 运行时加固（2026-11-04）**：一轮对话的五个运行期缺口一起收口。
  - **主循环防打转**：新增 `core/loop_guard.py`——同参数 + 同结果的原样重试
    第 4 次后拦下下一次执行（第 2 次起在工具结果尾部提示模型换做法），
    同一工具连续返回同一句错误 5 次则本轮暂停该工具（错误文案每次不同不触发，
    正常调试不受影响）。用户连续拒绝同一工具也计入熔断，模型不再反复弹卡。
    状态按轮重置，不跨轮记忆。
  - **停止真的能停**：`run_command` 前台命令此前跑在线程池里，取消轮次杀不掉
    线程，命令会继续跑到 `timeout_s`——现在把 pid 交给取消路径，点停止即树杀
    （`taskkill /T /F`）；非 Windows 直接 `kill`。
  - **确认卡超时**：新增「确认等待上限」（设置 · 高级，0 = 一直等），超时按
    拒绝继续本轮并给模型一句可读说明，离开电脑不再把会话永久挂在权限门上。
  - **断线重连补帧**：会话事件带全局单调 `ev_seq`，服务端按会话保留当前轮已
    下发的帧；重连后前端调 `events.replay` 按水位补齐，并每 1.5 秒续拉到
    `turn_finished`——轮次事件只推给发起那条连接，新连接不会自动收到后续帧，
    只补一次会停在中途。补不齐（跨轮/超容量）返回 `gap` 转历史重载；断线期间
    的 `chat.send` 不再报「出错」，而是提示「正在重连、输出会自动补齐」，耗时
    芯片留给补帧带回来的引擎实测值定格。长回答断网不再缺段、不再假报失败。
  - **在途轮增量落库**：用户消息、已完成的助手消息与工具结果在轮次进行中
    按消息边界写库（轮末仍批量收尾、按消息 id 去重），进程崩溃/强退最多丢
    最后一小段，而不是整轮消失；下一轮 `repair_dangling_tool_uses` 会把缺
    结果的工具调用补成 interrupted。
  - **OpenAI 兼容端点工具载荷**：function 里的参数 schema 键名由 `input_schema`
    改为规范要求的 `parameters`（前者是 Anthropic 叫法）——严格网关此前会
    400，宽松网关会把工具当无参函数。
  - **可观测性**：轮末结构化日志的 `error` 从「异常类名」改为「类名 + 消息」
    并带上错误类别；修正运行终态里一个永远不成立的工具失败分支。

- **最近改动对抗性审查（2026-11-04）修复**：对 `ced5d55..HEAD` 的功能提交与未提交
  工作树跑了一轮红队审查（6 领域 19 条发现，独立确证后 17 条代码问题、2 条门禁
  误报），本轮修掉其中可修项：
  - **压缩 Spill 原文防外泄**：`.skysheep/transcripts/` 自带 `git ignore` 通配
    文件，并进引擎发现类忽略（glob/grep/@/文件树）——`git add -A` 不再把含密钥/
    客户数据的会话原文提交进版本库，同项目其他会话/子代理也不能无确认扫到它。
  - **渠道分批不串聊天**：合并批次按 `(chat_id, actor)` 分组（跨聊天不再把私聊
    请求混进群聊回复）；审批裁决与「正在等确认」探测改按绑定键（`feishu#话题`）
    查门；`/stop` 停在跑的那一批并如实回执是否停到；排队上限恢复为**全局**计数；
    每平台话题绑定数设上限（50），删会话时一并清绑定与门控残键。
  - **search_history 假阳性**：SQL 分块扫描、正文校验后才截断到 limit，JSON 键名
    子串不再把真命中挤成 0 条。
  - **后台进程回灌**：团队轮不注入（与子代理注记同一守卫）；外部命令输出加
    「不可信」来源标注与围栏；`clear=true` 读走后退出不再承诺「取完整输出」；
    watcher 等两个泵线程读干再取尾巴（防中间态）；会话删除清掉提示桶并设会话数
    上限。
  - **权限门提权前缀**：`nohup/timeout/xargs` 等包装器垫在 sudo 前时锚定跳到 sudo
    （三词前缀或 exact），历史「包装器+sudo」两词前缀在匹配侧判死；纯包装器前缀
    （`timeout 10`）按任意执行面处理。
  - **信任指纹内存放大**：单文件哈希上限 2MB（超限只哈希前缀+大小），打开恶意
    项目不会因 GB 级载荷文件把内存/事件循环拖死。
  - **工厂预授权工具名**：落库截断上限 60→120，100 字符级 MCP 工具名不再被截成
    补不中的假键；带逗号、超长、账本截断名（带「…」）在入口明确拒绝，处置台不再
    报「已补齐」的假闭环。
  - **独立预览窗**：`/preview?frame=1` 返回沙箱 iframe 壳（属性级 sandbox 跨导航
    持续，顶层窗不再直出用户文件）；建窗经 executor，不再阻塞事件循环。

- **小尺寸应用图标发糊**：ICO 各帧原先都是 256px 原图 LANCZOS 缩出来的，而原图边缘本身
  是软的（覆盖率从 0 到满要 8px），再缩一次等于二次采样——32px 上那圈线糊成一片灰，
  200% DPI 下托盘/任务栏就是这个观感（用户实测）。`engine/tools/make_ico.py` 新增
  `--art`：从 256 帧描出轮廓（外/内边界 + 两只眼睛的亚像素边界，形状一点不改），按目标
  尺寸 16× 超采样重新光栅化，再按原图墨量把软边摊掉的线宽补回去；帧补齐 20/40/96 覆盖
  125%/150% DPI。窗口大图标改按 `SM_CXICON` 取系统尺寸，不再写死 48 让系统二次放大。

## [2.6.3] - 2026-10-31

### 新增

- **一分钟介绍片上线官网与 README**：品牌介绍片（logo 动画开场 → 圆桌 / 团队 /
  对抗 / 接力 → 命令可见与一键撤销 → 自动化工厂 → 收尾口号）进落地页新增
  「介绍片」区（`#intro`，实机演示区之前）：页内播放器直接用 1080p 完整版
  （`docs/demo/skysheep-intro-1080p.mp4`，15 MB，`preload="none"` 不拖首屏），
  封面 `skysheep-intro-cover.webp`；两份 README 在实机演示前各加「介绍片」区，
  封面图链接到 1080p。完整片同时作 Release 资产分发
  （`intro-2026-10`，`skysheep-intro-1080p.mp4`）供直接下载。

- **渠道富卡片（P21）**：飞书 interactive 卡接入无人值守推送——cron 终态与流水线
  收尾在推纯文本的同时附一张完成卡（标题栏按成败配色，`--msg-type interactive
  --content` 经 lark-cli 发送）；不支持卡片的渠道（微信/webhook）由基类默认降级
  成卡片文本，卡片路径失败再落回纯文本，同一次推送对同一渠道只发一份。
  新增权限请求卡构建器：**不内嵌任何放行/拒绝按钮**，只带说明与「打开应用处理」
  跳转（skysheep://focus），操作永远回桌面端经 PermissionGate 确认（本批只落
  构建器与测试，权限事件推渠道的开关另批）。

- **检查点时间线（P12）**：右面板「审查」从平铺列表升为 git-graph 式时间线——
  左侧纵向轨道、每轮改动一个节点，轨道顶端的「现在」标记指向当前磁盘状态；
  回滚到某轮后标记自动挪到该轮之下（磁盘停在该轮改动前），回滚后又产生的新
  改动照常排在其上。仅前端结构升级，list/diff/restore 协议不变。

- **跨机迁移包（P24）**：设置 · 高级新增「跨机迁移」——导出把会话库、技能、
  界面偏好与配置打包成 zip（`migration.export`），导入（`migration.import`）
  在新机器一键还原。**模型密钥与 MCP 配置不进包**：config.toml 逐行剥除
  api_key/secret/token/password 类键（导出后 tomllib 复核，剥不干净拒绝导出；
  导入侧对包内配置再脱敏一遍）。安全路径：zip 条目白名单（zip-slip/盘符/未知
  条目整体拒）、manifest 逐项比对、全部校验先于任何写盘、导入前自动备份本机
  库到 backups（滚动裁剪照旧）、库走原子替换、会话/定时/团队循环在飞时拒绝。
  技能合并还原（同名覆盖、本机多余保留）；导入后需重启生效。仅本机设置页可达
  （两个方法均 local_only）。

- **工单板看板增强（P2）**：工单行可拖拽流转——拖到目标列高亮、松手即按
  既有按钮操作表流转（非法跨列不响应；打回仍走行内理由表单）；看板上方新增
  出勤/绩效摘要条，按名册聚合每人完成/进行/待办/打回次数，没派到单的成员
  标「未派单」。数据全部来自板面现有行，不加后端查询。

- **跨形态流转：圆桌结论转团队工单（P5）**：圆桌卡（实时/回放）新增「转为
  团队工单」——融合结论登记为一张执行型待办（detail=结论全文、title=首行
  截断），按 (roundtable, seq) 幂等、不自动派工；对照模式与已取消不受理，
  正文只认库内数据（客户端提交忽略）。指派表单与对抗转工单同款。另一条边
  「对抗发现转圆桌议题」落为发现行「转议题」按钮——把发现连同依据/建议填进
  输入框作议题，发送与否由用户决定，不制造意外开销。

- **对抗审查报告导出（P3）**：对抗卡（实时/回放）新增「导出报告」——新增
  只读方法 `adversarial.export` 从落库元数据组装结构化 Markdown（角色名册 /
  裁决统计 / 终审报告原文 / 发现清单全字段：严重度·类别·位置·描述·依据·
  裁决·理由·修复建议），前端下载 `.md`。归属校验与 messages.earlier 同口径
  （本机任意会话可读、远程只认自己名下会话），正文只认库内数据；「与历史
  对比」另批。

- **日报模板自定义（P10）**：设置 · 自动化的「每日运行日报」支持自定义模板
  （最长 2000 字符）——占位符 {date} {cron_ok} {cron_fail} {pipe_done}
  {pipe_fail} {pipe_stop} {detail} 直替，{detail} 展开为失败明细多行（无失败
  =「无」），模板里其余花括号原样保留、未知占位不炸；留空恢复内置格式，
  超长显式报错。周报排期另批。

- **主题定时切换（P20）**：设置 · 主题新增「定时切换」档——设定时段内用
  「跟随系统」的深色落点、时段外用浅色落点（可跨零点，如 19:00→07:00；
  起止相同视为空窗），运行中每分钟巡检、跨边界自动换装；首帧由服务端按
  本地时刻直接把落点解析进 `<html>`（不依赖前端二次判定，慢启动也首帧
  即正确）。

- **WS 方法参考表自动生成（P27）**：`engine/tools/gen_ws_reference.py` 从
  `_WS_METHODS` 注册表（8 个 dispatch 域合并表）生成 `docs/WS方法参考.md`
  （按域分节，含 local_only 标志与 handler 说明首行），配套防漂移测试逐字
  比对——新增方法忘更新文档会被测试抓住；域重名、新域漏登记在生成期
  fail-closed。文档纳入 docs/README.md 索引。

- **大会话历史窗口化（N2 P1）**：打开会话不再全量下发历史——`session.resume` /
  `session.peek_messages` / boot 快照 / fork 一律只回最后 200 条 brief（与前端
  HISTORY_SYNC_LIMIT 同值），附 `messages_total` / `messages_offset`；新增只读 WS 方法
  `messages.earlier`（按 before_seq 向前翻页，归属校验与 peek 同口径、远程不放开跨项目，
  limit 缺省 100、上限 500），存储半边 `store.load_messages_window` 在 SQL 层截窗（几千条
  的会话不再全量反序列化）。前端「加载更早」改走服务端翻页（在途防抖复用同一 Promise、
  滚动补偿、渲染代际守卫）。5000 条会话的打开载荷 3.4MB→约 140KB，打开成本从
  「随总历史线性」变为常数。

- **远程观战最小闭环（T4）**：新增只读摘要 `spectate.snapshot` 与渠道推送
  `spectate.send`（均仅本机）——摘要由工厂计数/需留意明细与各团队状态拼装
  （`compose_spectate_digest` 纯函数，字段全容错），推送复用 cron 收尾同款的
  渠道出站小件（聊天渠道名单非空才发、Webhook 广播、未配置静默、失败只记
  日志）。设计见 `docs/远程观战设计.md`；定时节律与富卡片列二期。

- **并行子会话 HUD（顶栏徽标 + 浮层）**：顶栏加一个「只在真有子任务在跑时才
  出现」的入口——没有后台并行任务时它整个让位，不做常驻导航项；有任务时带
  蓝色计数徽标，点开是从右上角放下的轻量浮层：一行一个子会话，显示子代理名、
  状态（运行中/排队中/完成/失败/已取消）、实时走秒的耗时、任务摘要、最近一次
  工具动作与累计调用次数，可直接取消或点开看完整报告，页脚一键跳到右侧面板的
  完整任务清单。**事件驱动、不加轮询**：`subagent_spawned` 建条目、
  `subagent_event` 推进度、`task_finished` 收尾；刷新页面时用一次 `tasks.list`
  补齐已在跑的任务。右侧「任务」标签保持原样，两者不抢职责。

- **终端面板加「Agent」命令镜像标签**：底部终端面板最左固定一个只读标签，
  Agent 每跑一次 `run_command` 就滚出「`$` 命令 + 输出预览 + 耗时」，主会话与
  并行子会话的命令分色标注（子会话带 `[子代理名]` 前缀），失败输出走红色；
  超过 600 行从头部丢，用户回看历史时不抢滚动。跑命令时标签上有呼吸点，面板
  收着或停在别的标签时终端按钮留一个小圆点。数据源就是现有事件流
  （`tool_call_started` 的 input / `tool_call_finished` 的 preview），**不新增
  后端方法**；预览是引擎侧 500 字截断，界面如实标注，要完整滚动或自己接管仍
  用旁边的真终端标签（ConPTY 会话原样不动）。切项目清屏，清屏按钮对该标签
  生效。

### 修复

- **流水线终止态被迟到的收尾判定改写成「失败」**：终止节点（control=stop）把流水线
  置已停止后，另一条并发推进路径（周期扫描 / 节点完成触发的补扫）可能还拿着改写前
  的旧快照走到收尾判定——快照里 status 仍是 running，节点却从库里读到了含 cancelled
  的全部终态，于是「有节点未成功」成立，把刚写入的 cancelled 覆盖成 failed（CI 并行
  下稳定踩中，本地串行靠时序侥幸绿；用户侧表现为线明明被终止节点截停，通知与面板
  却报「结束（有失败）」）。收尾写入改为条件更新（`update_pipeline` 新增
  `only_if_status`：库里不是 running 就让位返回 None），终止路径同步内存快照；
  存储层 CAS 与收尾让位各有回归用例。

- **「技能与工具 → 管理与安装」页面错乱**：点进独立技能页后，总览那组卡（外部
  服务 / 多模型协作 / 内置工具，两千多像素高）仍排在详情页前面，先把设置体撑溢
  出；详情页又要抢剩余高度，剩余高度已是 0，于是技能卡被压成 0 高、技能列表整块
  裁在折叠线以下（真机上表现为卡片互相压字、滚不到底）。现在进入详情页时这组卡
  整组收起（`#settings-page-skills:has(> #skill-manage-view:not([hidden]))
  > #skill-extras`，返回即复现；右面板借用两视图时这组仍留在设置页，不跟着消失），
  技能页的容器盒改按内容取高（`flex: 1 0 auto`，不再把内容溢出到盒外靠「溢出也算
  滚动区」勉强滚到底）。顺带给设置搜索的跳转补了视图对齐：命中详情页的卡就进详情
  页、命中总览的卡就退回总览，不再滚到 `display:none` 的空处。护栏见
  `test_skills_manage_view_hides_overview_extras`。

- **首帧主题脚本的 CSP 哈希漂移**：`index.html` 里那段内联脚本（首帧定主题 /
  界面缩放）改过内容但 `server/app.py` 里钉的 sha256 没跟着改，CSP 会静默拦掉
  它——整页打开时第一帧落回默认外观（深色用户会看见一次白闪），控制台只有一条
  容易忽略的报错。现已同步哈希，并加机械护栏
  （`test_first_paint_script_hash_matches_csp`：哈希与 CSP 字面量不一致即失败）。
  同时修掉终端面板的一个显隐竞态：xterm 画布是异步创建的（要先拉库），建好时
  会盖在当时已经切过去的标签上——切到 Agent 镜像后被终端 1「抢回」显示，看起来
  像点了没反应。

- **审计低危集中扫尾（L11-L19、L23、L25、L31）**：①无 BOM 的 UTF-16/32 文本不再被
  误判为「确凿 gb18030」（按 UTF-16 码元形态甄别，走拒绝写路径）；POSIX 权限保留
  分支去掉 umask 进程级探测（新建文件保持 0600）；`write_document` 覆盖 CSV 沿用
  原编码与行尾，不再静默转码。②飞书凭据同步失败后停止无限退避重连（改凭据
  重启即恢复）；web_fetch 清洗对端注入的 `x-skysheep-*` 伪状态头（SSRF 防护
  原样未动）；SECURITY.md 补记 mcp.json 鉴权头明文取舍。③后台子代理派生失败
  路径收口幽灵记录与运行中心条目、immediate 派生的 queued 标志如实上报、
  隔离任务取消清理经 spawn_bg 强引用。④`ensure_remote_project` 并发首用撞
  UNIQUE 改重查返回已有行；迁移补列失败不再虚标 user_version（下次启动重试）。
  ⑤对抗设计文档补「发现转团队工单」小节、团队设计文档行号引用改符号名。

- **盘符相对路径直接拒绝（审计 L03）**：`write_file("C:config.toml")` 这类
  「盘符有、根没有」的路径在 pathlib join 时会重置驱动器、落到引擎进程在该盘
  的当前目录——确认卡看着像普通相对文件名，落点却在别处。现在解析期直接拒绝
  并提示改用绝对路径或普通相对路径（门与 restrict 边界本就 fail-closed，此次
  收口的是落点歧义）。
- **pytest 启用 --strict-markers（审计 L32）**：marker 拼错从警告变为直接报错，
  e2e / slow / eval 的分层契约不再可能被静默破坏。

- **远程口径扫尾（审计 L06/L08）**：`advanced.get` 的 `home`/`logs_dir`/`working_dir`
  与 `hooks.get` 的 `config_path` 对远程连接改回空串（M7/_p 同口径，本机原样）——
  「装在哪」不再随设置页外泄给局域网/Tailscale 设备；`permission.queue` 命中的
  未决请求登记进连接的应答许可表——断线重连/刷新后经 queue 重建的确认卡从此
  答得动（此前 respond 只认本连接收到过事件的 request_id，重建的卡片点了没反应）。
- **检查点回滚的部分失败语义（审计 L10）**：单文件恢复失败（Windows 上被其他
  程序占用很常见）不再中断整轮回滚留下新旧混合盘面，目录删除失败不再静默吞错
  后虚报「已恢复」——逐文件收集为 `failed` 清单随结果返回，模型的系统提示与
  前端结果都如实列出未恢复项。

- **文档锚点与引用格式扫尾**（第五批评审扫尾）：设计文档 §15.5 两个代码锚点随代码增行
  漂移——「cron 会话只落 user+assistant 摘要对」仍引 `automation.py:1424-1427`（实际
  :1441-1444）、「message_sink 全量落 team_messages」仍引 `automation.py:1375`（接线实际
  :1364），按当前 HEAD 校准；15.1 表引的 `test_frontend_wiring.py:645` 同因漂移
  （test_team_kanban_board_wiring 现在 :623），表内改准行号，「口径对齐」条目里的同一行号
  引用改按测试名（不再随测试增行漂移）；「口径对齐」条目的「（评审④①②③④）」混排编号
  无法解析（④①/④② 已被两个代码修复提交占用），改为可追溯提交号（四处措辞见 54871fb、
  15.5 新增见 ac5d484）。纯文档，零代码改动。

- **团队室窄面板两处 CSS 扫尾**（真实浏览器视觉验收）：①~400px 窄右面板下页签头部
  `.tc-head .tc-sub` 副标题被按钮行挤成 ~54px 宽的逐字竖条、按钮折两行——副标题基础
  规则 `flex: 1` 的假想尺寸是 0，折行判定永远轮不到它；给团队室副标题 200px 的
  flex-basis 参与折行（摆得下留在标题行随空间伸展，塞不下整条折行独占一行），头部
  按钮 `white-space: nowrap` 禁止文字内折（要折在按钮之间折），视口 ≤860px 的副标题
  整行档在其后声明、行为不变。②同一面板下三分区右栏 220px 里工单板三列每列仅
  ~68px，「转待验收」按钮竖排折行——工单板自身设为命名容器（`container: trboard /
  inline-size`，板面宽度只随右栏轨道走、与频道宽度解耦），板面摆不开三列（<260px；
  三列各保住一个 62px 宽的「转待验收」按钮约需 232px）时看板退单列堆叠，列高约束
  同步放开；容器查询不可用时维持三列（与接力页同款兜底）。wiring 锚定见
  `test_frontend_wiring.py` 的 `test_team_room_narrow_panel_wiring`。

- **team.room 的 team_id 轴注释撤掉废弃口径**（第五批评审②）：`server/backend.py`
  team_room 的 team_id 轴注释仍写「非本会话的团队一律拒绝」——这是 15.2/15.3.3 已撤掉
  的废弃口径，且与下方自身实现矛盾（完全未知 / 未落库的 team_id 回空不拒绝）。注释改为
  与 15.2 三态口径逐字一致（活动命中或落库行归属本会话任一放行、库内外来行两证皆无报
  TeamError、完全未知未落库 id 照 team.log 回空不拒绝），设计文档 §15 引用的三处
  backend.py 行号锚随注释增行同步 +3 校准。纯注释与文档，零行为改动。

- **常驻复用取会话侧板面加 team_id 归属校验**（第五批评审①）：`_resident_wake_board`
  第 2 优先级「该会话最后一份团队 meta 的 tasks」（`store.last_team_board_tasks`）不校验
  meta.team_id 是否等于登记的 resident.team_id——队伍 A 已收队但常驻未解除、用户同会话
  用同模板重建队伍 B 时，定时触发命中 A 登记、活动团队 team_id 不匹配跳过后落到会话
  meta，而最后一份 meta 是 B 的板面，会把 B 的板面回放进 A 的频道并在收尾回写固化成
  A 的恢复源。现在 `last_team_board_tasks` 加可选 team_id 归属校验（meta.team 的
  team_id 与传参不一致回 []），不匹配的会话侧板面不再喂给唤醒装配，降级到注册表快照
  （旧但自洽，与「会话不存在」同一兜底）；回归测试 `test_team_resident.py` 的
  `test_resident_wake_board_skips_foreign_team_meta`（异队 meta 降级 + store 层直证），
  既有优先级用例的 meta 补上 team_id。

- **团队室未读 badge 三处扫尾**：§15.4 持久化改动引入的回归与死角
  （`static/app-teamroom.js`）。①后台计数被「必须有已挂载团队卡」前提关闭——
  空态与错误态不挂卡、后台起队提前返回也不挂卡，此态下 `team_message` 定稿的
  后台分支永不抬水位、进页签即把已见推到 latest 整表清零，页签开着停在空态时
  后台推进的团队消息未读整体丢失（早期内存计数制对后台定稿一律计数，属回归）：
  现在后台分支按 team_id+seq 直接对水位记账，只过会话匹配（`trBgRoomMatches`）
  不过挂卡前提，别会话 seq 是另一条数轴照旧不混计。②团队在页签眼前起动时
  `trTeamId` 被重置成空串且不做校准——眼前分支的已见推盘是空操作、`trLatestSeq`
  停在 0，用户看着消息进来再切走，第一条后台定稿按 seq−0 算成全量未读：现在
  起队即探一次 team.room 校准 `trTeamId`/`trLatestSeq`（事件不带 team_id，探针
  回包带代次守卫——期间又起队或页签装载的权威校准接手时迟到回包作废；水位
  只进不退），眼前看过的消息即时推已见水位，切走后 badge 只剩真没看的；常驻
  团队复用同队 id 续频道的场景同样不再把上轮已见的重计成未读。③已见水位
  镜像每页面只拉一次、保存按整键替换——`--browser` 多页签并存时后写页签的
  整表会把先写页签刚推进的 `team_last_seen` 条目回退：现在落盘前重读服务端
  现值、读-改-写只并本队键（别队条目原样保留、本队别人已推得更远就不动盘），
  同页写入链上串行不并发互踩，镜像未拉到也照推（合并写不依赖整表）；镜像
  改为页签每次装载重拉，别的页签推进过的水位不再被旧镜像算成本页未读。
  wiring 锚定见 `test_frontend_wiring.py` 的 `test_team_room_badge_backlog_wiring`。

- **团队室工单板被页签互斥规则吞掉**：团队室卡长期带着 view-channel（固定
  _view="channel"：频道常显、顺带关掉未读圆点），页签卡的互斥规则
  `.teamcard.view-channel .tc-board { display: none }`（三个类，特异性 0,3,0）压过
  团队室自己的 `.teamroom-card .tc-board { display: block }`（0,2,0），工单板恒
  display:none——三分区 grid 仍为右栏保留 clamp(220px, 42%, 320px) 的空列，频道被
  挤窄，团队室节注释里「互斥显示在团队室不成立」只是口头声明、选择器没兑现。现在
  互斥规则写成 `:not(.teamroom-card)` 把团队室卡排除出作用域（互斥本就是页签卡
  「工单 / 频道」切页的语义，对团队室卡本不该命中），板面显隐由团队室节单独决定；
  页签卡行为不变，wiring 锚定改锁新选择器并在团队室侧补锚。

- **团队室规格（§15）与实现的口径对齐**：四处设计文档措辞照代码现状校准（见 54871fb）。
  §15 新增「与定时团队的边界」（15.5，见 ac5d484）：定时团队编排器不经 _team_create 装配、从不注册
  self._teams，cron 会话的团队室按 §15.4 显示「本会话没有进行中的团队」，观战本期走工厂
  产线，频道史经 message_sink 落库但团队室内不可达，接口缝标注团队室二期方向（team.room
  显式 team_id 跨会话只读回放）；15.2 / 15.3.3 的 team_id 归属统一成 team_log 实际三态
  口径（活动命中 / 落库行归属本会话任一放行、外来行两证皆无报错、未知未落库 id 回空不
  拒绝），不再写「一律拒绝」；15.4 中断空态补「中断记录无时间戳，仅显原因」；15.1
  TEAM_TASK_OPS 接线锚定行号改准（test_frontend_wiring.py 的 test_team_kanban_board_wiring）。纯文档，零代码改动。

- **团队室未读 badge 照设计 §15.4 落地**：此前是内存事件计数（trUnread），team.room
  专门带回的 latest_seq 前端从未引用——刷新/断线重连空档的消息不计数、计数不落盘，
  应用重启后「已看/未看」也失忆，与提交说明「badge 照设计 §15.4」不符。现在
  last_seen_seq 按 team_id 随 ui.save 既有通道持久化（后端新偏好键 team_last_seen：
  {team_id: last_seen_seq}，条目封顶与逐条清洗、textio 原子写），badge =
  latest_seq − last_seen_seq：进页签把已见水位推到服务端 latest（进室即清零），页签
  在后台只抬水位——team_message 定稿的 seq 补两次探针之间的空档，且只认页签对准
  会话的频道（别会话的 seq 是另一条数轴，不再混计）；页签在眼前时眼看过的消息即时
  推水位，切去别页签后不把刚看过的算未读；重启后已看水位原样恢复。

- **团队室「从模板建队」先回对话的死引用**：空态按钮调用的 backToChatFirst 是命令面板
  paletteBaseItems 的局部函数，全局查无此名，typeof 守卫让它静默跳过。改为调用全局存在
  的 backToChat（配合 pageViewOpen 守卫，与命令面板协作命令「先回对话再开」同款语义），
  全页视图（设置/工厂）开着时建队浮层不再锚错位置。

- **已结束队伍可解除常驻**：终态团队卡随收口隐藏常驻按钮、team.resident_clear 又要求
  活动团队，已结束队伍的常驻登记再无解除路径、只能手改 team_resident.json（评审③）。
  现在 ended 团队卡保留「解除常驻」入口——收口前登记还在的直接换解除态，回放/中断
  重建的卡按 team_id 探询（新增只读 WS 方法 team.resident_get，仅本机）在册才亮；
  team.resident_clear 放开显式传 team_id 的按册解除（不要求活动团队，缺省仍对偶
  resident_set 认活动团队，未登记照旧报错）。

- **常驻复用取会话侧最新板面**：复用装配此前只认注册表快照副本，登记后到第一次定时
  唤醒之间的团队卡交互改板（team.task_add / team.task_update 与交互轮落库的会话 meta）
  不进复用输入，唤醒按旧快照回放、收尾回写又把缩水板面固化为下次恢复源（评审②）。
  现在取板优先级：该队会话的本进程活动团队板面 > 会话最后一份团队 meta 的工单板
  （store 新增 last_team_board_tasks）> 注册表快照（会话已不存在 / 无团队 meta 的兜底，
  定时建队的登记沿既有口径）。

- **常驻登记绑回建队模板**：经产品界面登记的常驻条目 template 恒为空串、定时团队触发
  复用经 UI 不可达（评审①）。建队来源模板名接进登记链路：前端「从模板创建」把模板名
  随建队轮的 chat.send（新参数 team_template）记进团队快照与 meta，团队卡登记常驻
  （team.resident_set）不传 template 也按建队来源绑定（显式 template 仍优先，其后是
  原登记条目旧值）；非空绑定照旧要求模板真实存在。

### 新增

- **常驻团队（跨会话生命周期）**：团队从「随会话生灭」升为可跨会话常驻（四期候选第三条
  的最小闭环）。团队卡新增「常驻」开关——设为常驻后队伍登记进 `~/.skysheep/team_resident.json`
  （team_id 唯一键，工单板快照与频道 seq 水位随条目落盘，textio 原子写），再点解除；
  新增 WS 方法 team.resident_set / team.resident_clear（写全局册仅本机，与模板册同姿态，
  绑定模板名须真实存在）。定时团队任务触发时优先复用同模板同项目登记过的常驻队伍：
  原 team_id 续频道（seq 水位取注册表与库内行号的最大者，team_messages 的 (team_id, seq)
  不冲突）、工单板按快照原 id 回放（自增工单号越过历史号；指派不在当前名册 / 状态未知 /
  坏引用的条目逐条跳过）、唤醒时发一条 system 频道宣告（第 N 次复用），收尾把板面 /
  水位 / 唤醒计数回写注册表；成员装配路径（_resolve_team_members / _build_member_provider /
  TeamOrchestrator）与防失控上限照旧，轮被取消时保留上一轮快照（陈旧但自洽）。定时触发
  不隐式登记常驻——是否常驻由用户在团队卡上显式声明；未绑模板的登记只展示不参与定时
  匹配。

- **团队室（独立页签）**：右面板新增「团队室」页签（团队模式设计 §15 落地），把聊天流内
  团队卡的三块内容提升为成员带 · 频道消息流 · 工单板三分区同屏的大屏工作面，与团队卡
  同源渲染、双向即时同步——渲染全部复用既有 tc* 系函数（五团队事件在喂卡的同时喂页签，
  不存在第二份渲染逻辑）。新增只读 WS 方法 team.room 聚合探针（team.get 同源快照 +
  latest_seq + 工单/成员统计一次带回；非本机连接照走 _team_scoped_params 会话收敛，
  team_id 轴与 team.log 同口径、为常驻团队预留，零新增写路径）；频道全量回放复用
  team.log 两级容错。入口跟团队走（团队卡「在团队室打开」按钮 + 协作菜单「团队室」项，
  不进「＋」菜单常驻）；空态降级照 §15.4——无团队引导建队/回到对话发起、中断团队
  「只读回放频道」、终态只读（头部无收队/交付、工单板无操作按钮）、team.room 拉不到
  退页签内错误行 + 重试；页签在后台时只累计未读 badge、进页签即清零。

- **团队室设计节**：docs/团队模式设计.md 新增 §15「团队室（独立页签）——四期可实施规格」，把四期候选第一条升格为可实施规格（沿 §14 定时团队先例）：右面板新页签三分区同屏（频道消息流 / 工单板 / 成员带），渲染与操作全部复用团队卡既有 tc* 系函数；方法面复用为主、新增一个只读聚合探针 team.room（签名、落点、安全口径与测试落点已给，非本机连接照走 _team_scoped_params 会话收敛，零新增写路径）；为 T3.2 常驻团队预留 team_id 查询主轴与事件/归属校验扩展点；空态（无团队引导建队、中断团队只读回放、终态只读、回放两级容错）逐项定义；两个开放问题（频道未读摘要化、AI 总管兼领工单）给出倾向并标注待议。§7.2、§11 加交叉引用，§12 待登记术语表补「团队室」词条。纯设计文档，零代码改动。

- **工厂画团队产线**：工厂观战视图认得出定时团队（mode=team）——目录行挂「团队」
  徽标；副题随状态切换——在跑显示「在跑 …」、连错显示「连错 N」，其余时候显示
  「模板「名字」 · N 名队员 · AI 总管」（模板为用户总管时显示「用户总管」），
  产线抽屉的类型分流为
  「团队产线」并单列模板 / 成员 / 总管三行（模板建任务后被删时照实标注
  「模板已删除」，与触发期的悬空处理同一口径），机台顶角挂一面小旗作身份标记
  （旗面只在厂区有包裹在流时轻摆，与传送带流向高光同受 S.flowingProjects 厂区级
  动效闸门与「减少动态效果」双闸控制），机台名牌加「团队 ·」前缀；样板厂补一条
  团队演示线。纯呈现不做调度：factory.state 对 cron 产线透传 cron 行既有的
  is_team / team_template 两键，并按启动时装载的团队模板册现查成员规模与总管形态
  （team_meta 只读字段），不为可视化新增任何引擎接口；演示线只在内存，运行、
  排期与权限口径零改动。

- **定时团队**：定时任务支持团队形态（`mode="team"`）——到点按「团队模板」建队、AI
  总管自动闭环跑一轮、交付《交付说明》后按定时任务既有路径收尾（CAS 认领 / 硬超时 /
  结果回写 / 渠道推送 / 运行账本 / 并发上限全沿用，团队侧零新增放行：预授权工具勾选即
  队员白名单档，名单外一律自动拒绝）。建任务时新增任务形态与模板引用（只收引用不收
  内联名册），无人值守必须引用 AI 总管模板——cron.add / cron.update 入口校验，模板
  悬空在触发期报 error；新增 WS 方法 cron.team_check 供表单期即时校验；总管空闲自动
  补发续跑指令（[team] cron_resume_limit，默认 1、0 = 空闲即收队），仍空闲收队并记
  未尽事项；交付说明全文落 <项目>/.skysheep/reports/cron-team-*.md（避开频道报告滚动
  清理），轮次耗尽等设计内停机不做错误化、终态注记进结果与通知；系统计划任务入口
  （skysheep cron run）一期对团队任务报错拒绝；事件流形状与无人值守消费面补进
  docs/无头运行协议.md（「定时团队的事件流」小节）。

- **无头事件流协议**：`skysheep run --output stream` 把运行全程的统一事件流逐行以
  NDJSON 输出（与 GUI/WS 消费同一套 AgentEvent，字段见 `engine/src/skysheep/events.py`），
  末行 `kind="result"` 汇总会话、stop_reason 与 token 用量；按 UTF-8 字节写出并即时冲刷，
  含 emoji 的回答不再受 Windows 控制台 GBK 编码影响。脚本 / CI / 外部程序接入引擎
  有了标准入口，协议索引见 `docs/无头运行协议.md`。

- **协作成本看板**：用量页新增「协作成本」卡，按普通 / 圆桌 / 团队 / 对抗四种协作形态
  分列今日与近 30 天的 token 消耗（会话形态按消息里的协作标记判定，判不出的归普通）；
  支持填价目把 token 折算成估算费用（元 / 百万 tokens，输入 / 输出 / 缓存命中三档），
  价目存 config.toml 的 [usage_pricing]，默认全 0 = 不计价、界面只展示 token，按服务
  覆盖走 [usage_pricing.providers.*]。新增 WS 方法 usage.collab_report（只读报表，
  远端可查）与 usage.pricing_set（写配置，仅桌面本机）。

- **命令面板**：Ctrl K 呼出全局命令面板，按关键字搜索直达常用动作：新建 / 切换会话、
  右面板各页、设置分区、主题切换、协作模式（圆桌 / 团队 / 对抗）等；方向键选择、
  回车执行。原 Ctrl+K 的模型切换菜单让位，模型菜单仍从输入区徽章打开。

- **权限请求推渠道（P21 完成）**：设置 · 渠道新增「权限请求推送到渠道」开关
  （默认关，`[channels] permission_push`，WS `channel.set_permission_push` 仅本机）。
  打开后桌面会话里出现确认卡时，向所有目标渠道推一条提醒（飞书 interactive 卡，
  不支持的渠道降级文本）：会话名、操作说明、影响范围、发起方，末尾写明「请回到
  SkySheep 窗口确认；超时未回复按拒绝处理」。**只提醒、不审批**——卡片里没有
  放行/拒绝按钮，唯一操作是 `skysheep://focus` 唤回，`PermissionGate` 语义零改动。
  推送走 fire-and-forget 旁路，慢渠道（飞书子进程 / webhook）不会推迟确认卡出现；
  开关关时既不推送也不留日志。

- **电脑控制操作回放（P13）**：设置 · 内置工具新增「操作回放（宏）」——把 Agent 在
  某个会话里做过的一套鼠标 / 键盘 / 窗口 / 写剪贴板动作录成宏（同名覆盖，最多
  60 步、保留 50 个），之后一键重放。**只录可重放动作**：截屏、窗口枚举、读剪贴板
  不录；录制来源是会话历史里 Agent 自己做过、用户逐次放行过的调用，不监听用户
  键击。重放必须二次确认：第一次调用只回人读预览（第几步、什么动作、参数摘要），
  带 `confirm=true` 才真跑；进度逐条广播（`macro_progress` / `macro_finished`）、
  随时可停（`macro.stop`）、单步失败即停不继续注入。电脑控制开关关着时拒绝重放
  （宏不是绕过开关的后门）。新增 WS 方法 `macro.list`（各端可读）/ `macro.get` /
  `macro.save` / `macro.delete` / `macro.replay` / `macro.stop`（后五个仅本机），
  前端新增 `app-macros.js`（已登记 no_store 与 SW 预缓存清单）。

- **迁移包 v2（P24 剩余半边）**：两条补齐——①**超大库不再被拒**：包体超过 64MB
  时导出改「落盘模式」，包写到 `~/.skysheep/migrations/`（保留最近 5 个）并回传
  路径，界面给出文件位置；导入新增 `path` 参数直接读本机磁盘上的包（不做 base64
  中转，几百 MB 也走得动），设置页对应加了「按路径导入」输入框。②**技能还原可选
  口径**：`skills_mode=merge`（默认，叠加覆盖、本机多出的文件保留）或 `replace`
  （同名技能整目录替换——本机那份先移到 `backups/skills-<时间戳>/` 存档再整目录
  拷入，写盘失败按 moved 清单原样搬回），设置页勾选框「同名技能整目录替换」。
  不安全/未知的 `skills_mode` 一律拒绝，导入侧条目白名单与 manifest 比对不变。

- **Tailscale 一键配置向导（P22 剩余半边）**：设置 · 远程控制新增「检测 / 一键配置」——
  remote.tailscale_probe（仅本机）读四件事：客户端装没装、守护进程连没连上
  （tailscale status --json 的 BackendState）、有没有拿到 100.x 地址、远程访问开没开；
  结果为四步清单（安装 → 登录 → 等地址 → 开开关并重启），每步标 ✓/○ 并附一句
  「下一步该做什么」。只做诊断与引导，不自动装软件、不改网络配置；一切就绪且未开启时
  直接提示去开那个开关。

### 修复

- **定时团队评审遗留的测试补缺**：恢复被 8288c2b 顺手覆盖删掉的
  `test_force_bypasses_claim_for_not_due_task` 专用回归（force 手动立即运行
  不认领、不受到点判定拦），并按团队模式设计 §14.7 给扫描循环 skipped 去重
  记账补 `mode="team"` 用例——团队长跑期间每轮扫描只记一枚「跳过」，到点
  批次推进再记下一条，与单会话轮同口径。
- **无头协议文档的 team_started 名册样例**：「定时团队的事件流」节选里 `roster`
  行缺 `persona` 字段，与 `TeamStarted.roster` 的实际形状不符（`core/team.py`
  `_roster_dicts()` 恒定产出 `{index, name, provider, model, persona}` 五键，
  events.py 字段注释同口径）；照实补齐，未动代码。
- **定时团队装配期的 provider 泄漏**：无人值守建队时，`create_team` 或更早的
  编排器构造一旦 raise，成员解析与总管构建已建出的 provider（各自带 httpx 连接池）
  不会被收尾释放——对照交互式路径对团队轮的释放口径，现把「成员解析 → 总管构建 →
  编排器构造 → 建队」整段装配纳入释放保护，任何一步失败（含被取消）都就地释放
  后原样上抛，失败本身仍按定时任务既有路径收尾。
- **定时团队空名册的静默顶替**：团队模板 `members` 为空列表时，触发期装配经
  `_resolve_team_members([])` 落进缺省分支——那里按当前已配置服务自动解析（圆桌
  同款），等于用圆桌名册顶替模板名册建队，违背「名册只来自模板」契约；现改为
  装配失败按任务失败收尾（报「团队模板没有队员」，不烧轮次）。模板条目不做成员
  数校验是设计明文（团队模式设计 §14.1，空名册模板可服务交互式建队的自动解析），
  资格缺口由表单期 `cron.team_check`（成员非空）与触发期失败收尾共同兜住。
- **工厂在途包裹的建模与动画**：路上飞的包裹原来是正面平贴的方块，停在月台 / 排队的
  却是立体三面体，同屏两种建模语言——现在在途与回放包裹共用同一套立体箱建模；
  位置从「16px 一格取整」改为沿路径连续插值，拉近不再一顿一顿跳格；挑高由恒定值
  改为随行程缓降，包裹贴着带面滑进机台而不是悬空飘。实时包裹同时并入动态画序
  （与工头 / 叉车 / 货车同一条合并通道），路过调度厅身后时被厅体正确挡住，
  不再糊在厅的正立面上；回放包裹的路径插值补上了视口投影（漏投会让回放包裹
  全画到画布角落乱窜），到位包裹的呼吸抖动也改回屏幕像素口径。
- **工厂包裹跨快照的旧几何**：世界重建（快照应用 / 机台数变化）后，在跑包裹只回填
  了运行不回填产线，会沿重建前的旧路径飞到这条运行结束；现在连产线一起回填，
  包裹始终走在当前场景的传送带上。
- **圆桌用量合计死字段（审计 SEC-L22）**：`RoundtableOutcome` 上的成员用量合计字段
  （`input_tokens` / `output_tokens`）全仓库无消费方——入账实际走按成员逐条的
  `usage_rows`，而维护它的 `_settle_usage` docstring 声称「逐轮取 max，防跳过成员
  重复算」、实现却是 sum，属带误导注释的死代码；现把函数与字段一并删除，用量只记
  逐成员累计行与主席名下，并补「辩论轮跳过成员不重复计费」回归测试。
- **用量统计的快聊过滤恒假（审计 SEC-L24）**：`usage_stats` 按项目过滤的 SQL 用
  `s.project_id = ?` 绑定，传 None（快聊——store 注释明确是合法过滤目标）时
  `= NULL` 恒假、静默返回空统计；两处项目条件改为 `IS ?`（与 relay_list_tasks
  同一写法），并补快聊过滤回归测试。
- **浏览器数据清除的根级残留（审计 SEC-L30）**：profile 尚无 EBWebView 内层时
  （首次清除的典型形态），「清除全部浏览器数据」改名让位的是整个 profile 目录，
  产物落根级 `webview.old-<stamp>`，而启动前的后台清理只扫 `webview/` 内层的
  `*.old-*`，根级孤儿目录永久留存；`_purge_old_dirs` 现按 PROFILE_DIRS 名单
  （字面前缀，不做 `webview*` 通配）同样扫描根级，并补无内层场景回归测试。
- **pipeline any 语义用例的负载稳健性（N5 F-1）**：机器极端饥饿下 B 节点自行
  失败时，下游按「全依赖终态且无一完成」判死是 any 的正确行为——用例改为显式
  等 B 与下游都终态再按 B 的实际终态分支断言，失败信息附各节点 status 与
  `last_error`（此前翻车只能考古；产品代码未动）。

- **审计低危三项（L01 / L02 / L04）**：①L01 口径澄清——「完全访问」档按设计连
  引擎主目录写入一起放行（用户显式选择的「一切放行」），把 gate 里「永远逐次
  确认」的措辞收窄为「白名单 / 自动允许写入 / 无人值守名单 / 渠道名单四路拦得住」，
  SECURITY.md 新增该条边界说明；②L02 预授权名单补写入边界——无人值守与渠道的
  `allowed_tools` 放行写类工具时要求落点可确认在工作目录内（与交互侧「自动允许
  写入」档同口径），越界/无项目一律回落确认（无人值守即 DENY，渠道开审批则推卡）；
  ③L04 递归删除守卫补执行期二次判定——authorize 到执行之间目标被建成目录时，
  `move_file(overwrite)` 不再静默 rmtree：Agent 把「按删除确认过的落点」记进
  `ToolContext.approved_deletes`，工具执行前复核不通过就拒绝并让模型重试（重试会
  重新走确认），一棵树都不删。

- **审计低危三项（L20 / L21 / L26）**：①L20 任务簿落盘改按 id 合并——主项目与
  切项目时懒建的 TaskManager 共享 `subagent_tasks.json`，旧实现每次整份覆盖，
  B 项目一落盘就把 A 项目的终态记录抹掉；现在「读回 → 按 id 合并（同 id 以本
  实例为准）→ 裁到保留窗口 → 原子写」成段进行，进程内加锁串行。②L21 频道簿
  恒按 seq 排序——成员轮/总管轮开始时预占编号、轮末才定稿，期间用户插话拿更大
  编号先入簿，旧实现 append 使活内存（定稿序）与 `team_messages` 回放（seq 序）
  两套顺序；现在 `Channel.post` 按 seq 插入，未读游标与回放对齐，插话「按开始
  时间排序」的语义写进注释。③L26 跨进程写者租约——命令行会话 / headless run /
  `cron run` 整段持 `~/.skysheep/db-writer.lock`（OS 级锁，进程崩溃自动释放），
  备份/恢复预检探一次即拒（「有另一个 SkySheep 进程正在写会话库」），替换窗口里
  别的进程的提交不再随旧 inode 丢掉。

- **审计低危 L16（代码半边）：mcp.json 鉴权头加密落盘**：新增 `mcp/headers.py`，
  `save_servers` 写盘前把 `headers` 值按 DPAPI 加密（`dpapi:` 前缀，与
  config.toml 同一机制、已是密文的幂等跳过），`load_mcp_configs` 连接前解密；
  解不开的原样透传（服务端 401，用户重填）。非 Windows / DPAPI 不可用时原样
  明文，与 config.toml 的取舍一致。SECURITY.md 该条改为如实描述现状
  （存量明文要等下次保存才迁移；stdio 的 `env` 仍明文）。

- **测试并行化进 CI（N5 剩余半边）**：单测 job 改 `pytest -n 2 --dist loadgroup`
  （windows-latest 双核，本机实测并行 3.75×），`--cov` 与覆盖率门槛照旧；CI 单测
  时长从约 14 分钟压到 8 分钟量级。e2e job 保持串行（真实 socket，并行收益小、
  互扰风险大）。

- **运行周报（P10 剩余半边）**：日报卡下新增「每周运行周报」——独立开关 / 周几 /
  时刻 / 模板，与日报共用 `daily_report.json`（防重发键各记各的）。数据源换成运行
  账本 `automation_runs`（cron_tasks 每任务只留最后一次，数不出一周）：最近 7 天
  （含今天）的运行总数、按产线类型的分布、成功/失败/跳过计数、失败原因 Top 3、
  最忙的一天；一次最多统计 500 条，取满时报告如实标注。周几/时刻填错当场报错，
  手改状态文件的越界值回落周一 09:00。

- **并行跑（pytest-xdist）下的三处顺序敏感用例加固**：CI 单测改 `-n 2` 后暴露的
  三个「串行时永远绿、并行时看调度」的用例——`test_obs` 整模块钉
  `xdist_group("obs_logs")`（`skysheep.obs` 是进程级共享 logger，同 worker 内的
  换装顺序变化会让窗口抓空）；`test_isolated_tasks` 的 worktree 清理断言改有界轮询
  （`git worktree remove` 子进程在负载下变慢属正常抖动，超窗口仍在才红）；
  `test_pipeline_attach_running_background_task` 改按 prompt 分流（原来后台任务与
  审查节点共用一份顺序脚本，后台多走一轮就把审查那份吃掉 → 假失败）。全量 `-n 4`
  连跑复验：3475 过 / 17 跳过 / 0 失败（3 条环境性用例本机无法判定：符号链接被落成
  普通副本、schtasks 被安全策略拉黑，基线提交上同样失败）。

- **窄屏（390×844）巡检与两处修补（P23）**：新增 `docs/窄屏巡检.md` 与
  `.shotenv/narrow-probe.js`（隔离服务 + 390×844 真机视口，逐页量 `scrollWidth`
  与所有右缘越界元素），16 个页面（聊天 + 设置 15 页）全部无横向溢出。查出并修掉
  两处「看得见点不到」：①设置 · 子代理的列表行右侧「策略下拉 ×2 + 编辑」约 361px，
  把整行推出右缘 16px——窄屏下改行内换行、操作组独占一行；②设置 · 关于的安装 /
  数据目录长路径右端被裁——`.about .copyable-path` 允许任意处断行。

- **对抗报告「与历史对比」（P3 剩余半边）**：对抗卡（实时/回放）新增按钮——把这次
  审查和同一会话上一次对比：发现总数与裁决档位（成立/部分成立/推翻/待定）的增减、
  新增了几条、哪几条消失了（上次的问题被修掉）、仍在几条；结果就在卡片下方一行，
  悬停看新增/消失的具体标题。新增只读方法 `adversarial.compare`（来源校验与
  `adversarial.export` 同口径，只读库内两条 meta）；认指纹按「位置 + 描述首行」，
  两次独立流水线的 id 不同也能对上同一个问题。

### 变更

- **Microsoft Store 上架评估（P32）**：docs/分发上架指南.md 新增 §5——结论是
  技术可行、非短期项：Store 免费代签省掉自购证书，但要新增 MSIX 打包链与
  Partner Center 账号（个人 $19 一次性）、隐私政策 URL，且 Store 接管自动更新
  与应用内更新器冲突需做「Store 版不自更」探测。排签名落地（§3）之后，此前
  不投入。

- **并发稳定性压测（P30）**：新增 `test_concurrency_stress.py` 四条确定性
  压力用例——子代理后台满员（上限 2 派 10：FIFO 排队消化、叫醒注记按完成序
  注入、任务簿落盘与内存终态一致无幽灵）、写租约 8 方竞争串行化与超时接管
  收尾（恰一接管变体、前任迟到 release 归还不留残留）、3 会话多团队并发交付
  （AI/用户总管混编，team_id 隔离三方扫描零串场），及多会话并发落库。全部
  asyncio.wait_for 包段防死锁，连跑 5 次全绿（约 0.5 秒/次）。

- **团队/对抗关键路径 e2e（P29）**：新增真实 socket 端到端用例组
  `test_ws_e2e_collab.py`——团队「建队→派工→收报→验收→交付→team.room 探针」
  全链路与对抗「四阶段事件→落库回放→与圆桌/团队同轮互斥」各一条，断言事件
  帧、工单状态机与消息归属；协作行为 eval 基线另批。

- **测试并行化 opt-in（N5 X-1/X-2）**：pytest-xdist 进 dev 依赖（`uv sync` 即装），
  `pytest -n 4 --dist loadgroup` 实测全量 11 分钟→2.5~3 分钟（默认不加 `-n`，
  串行口径不变，pyproject 注释写明 opt-in 用法）。前置清掉两处进程级共享态：
  配置 DPAPI 迁移的 run-once 标志（`_migration_attempted`）在测试里 autouse 钉
  「已迁移」（逐用例还原，断言零改动）；test_obs 的 handler 槽位改逐条留原始
  消息、按「消息体+标记」认领，杂散记录不再污染解析。生产代码零改动。

- **桌面启动省约 400ms（N2 P2）**：`cli/app.py` 的 prompt_toolkit / rich /
  markdown_it（REPL 栈）改为真正用到时才导入，`console` 改惰性单例（横幅、
  浏览器兜底、运行摘要等打印路径不变）；`import skysheep.cli.app` 模块数
  813→578、墙钟约 1.1s→0.6s。REPL 与桌面路径行为不变。

## [2.6.2] - 2026-10-26

### 修复

- **工厂待发告示牌**：调度厅右侧待发包裹改为小型常驻告示牌，场景中只显示标识与状态灯，
  点击后在居中弹窗查看任务、倒计时、等待调度或暂无待发；
  样板厂不再提前启动尚未到点的待发任务，演示完成后顺延下次排期，避免告示信息反复消失或过期后永久空白。
- **工厂场景：装运与巡检运动约束**：重新安排装卸通道、停车位与道闸的空间关系，
  巡检路线避开实际机台占地；修正货车侧滑、叉车取放货错位和作业阶段凭空出现的问题。
  新增多产线布局的路径与占地回归，避免只验证动画阶段却漏掉实体碰撞。
  装卸设施与活动路线进一步限制在所属厂区坪内，不占用 3×3 外围其他项目建筑群的位置。
- **工厂看板：演示态「需留意」灯糊成深色竖条**：演示置灰规则把 `background` 一并打在
  计数数字上，数字与色板同色自隐，外观变成一截黑竖条。现在置灰只改色（圆点填灰、
  数字文字变灰），演示态圆点也不再闪烁——置灰的语义是「别当真」，不该继续吸引注意。
- **工厂看板：大窗口全景取景裁掉台地前缘**：全景缩放顶到 1.45 上限的大窗口上，取景仍按
  厂区坪居中，余量全堆成顶部大片空天，台地前缘的油罐 / 公路 / 前沿设施被底边拦腰裁断。
  现在垂直取景在前缘装得下时把它并入取景框（天空仍按 11% 封顶、底部保 16px 安全边），
  装不下时允许 zoom 最多回缩一成换完整前缘；窗口小、机台优先时维持只框厂区坪，
  前缘沿底边自然出画（原行为）。
- **审计 P0：测试数据隔离**（SEC-H01/M20）：测试根目录统一为每个用例设置临时
  `SKYSHEEP_HOME`，同时覆盖普通测试与行为评测；更新下载测试在后端构造前再显式隔离，
  防止测试意外读取真实配置、改写真实会话库或启动用户配置的 MCP 服务。
- **审计 P0：移动覆盖与检查点保护**（SEC-M02/M09）：覆盖式移动的确认预览列出真实
  落点将被替换的文件或递归删除的目录内容，并标明覆盖语义；检查点只把文件确实不存在
  记作「改前不存在」，读取失败或目录扫描不完整时拒绝移动、覆盖和删除，保留 Windows
  目录读取的兼容处理，避免回滚误删原有文件。
- **审计 P0：记忆整理编码安全**（SEC-M06）：整理前探测原始字节，编码不确定或二进制
  文件不整理；备份保留原始字节，写回沿用原编码、BOM 与行尾符，冲突检测也改为字节比对，
  防止 GB18030 项目指令被乱码覆盖且备份同时损坏。
- **审计 P0：面板保存与设置导入原子写**（SEC-M07）：文件面板、设置导入与失败回滚统一
  走同目录临时文件加原子替换，替换失败保留旧文件，沿用原有 mtime 冲突检查与导入顺序。
  Windows 下目标被独占且不允许替换时会安全地报保存失败；进程被强制终止可能留下临时文件，
  不自动清扫用户工作目录，以免误删用户自己的文件。
- **审计二批：命令白名单前缀绕过**（SEC-M01）：以环境变量赋值开头的命令按「首个真实
  命令词」判定任意执行面与解释器旗标，规则生成与历史规则匹配同口径，提炼不出可信命令词
  一律 exact；超长输入扫描封顶 fail closed。
- **审计二批：远程会话归属收口**（SEC-M03/M04/M05）：团队方法、检查点查询/回滚改按连接
  绑定会话授权（未绑定 fail closed，本机语义不变）；远程事件过滤从黑名单改白名单，定时
  任务/流水线等无归属引擎事件不再跨项目直达远端。
- **审计二批：跨项目分屏检查点**（SEC-M08）：检查点查询/回滚按会话所属项目的快照库解析，
  分屏会话的「撤销本轮改动」可用了；同名序号按授权会话消歧。
- **审计二批：检查点记录移出事件循环**（SEC-M10）：改前内容读取入工作线程并跳过超过
  快照上限的大文件，大文件/大目录操作不再冻结全部会话的流式 UI。
- **审计二批：出网代理族**（SEC-M11/M12/M13/M19）：socks5 代理恢复「校验后建连」的
  DNS 钉连语义，代理解析场景如实标注并修正 SECURITY.md 错误论断；远程 MCP 钉连解析
  失败改 fail closed（回环目标钉死回环批次，本机服务不受影响）；自签 CA 在直连与代理
  路径全部生效；模型对话路径接入 no_proxy 绕行与本地地址直连，服务级代理三态（缺省=
  跟随全局 / 空串=强制直连 / 非空=专属代理）在设置页可表达、可保存、可往返。
- **审计二批：MCP 配置容错**（SEC-M14）：mcpServers 段写错类型（数组/字符串等）改为
  可读告警并按空配置降级，不再炸启动。
- **审计二批：子代理取消回收**（SEC-M15）：停止后台子代理时收割已流出的部分报告落盘，
  与圆桌/团队的取消保留语义对齐。
- **审计二批：数据库多语句写事务**（SEC-M16）：删除项目/会话、记忆摘要替换、流水线写入、
  消息截断与追加等改走独立连接 BEGIN IMMEDIATE 事务（失败全有全无），并发提交不再把
  中间状态落盘，FTS 与主表不再漂移；顺带修复取消时孤儿事务占死写锁的饿死问题。
- **审计二批：定时任务双触发**（SEC-M17）：应用内扫描与系统计划任务执行前按库级 CAS
  认领（next_run_at 旧值比对），两个触发源只有一个执行，无人值守不再双跑。
- **审计二批：静态资源缓存清单**（SEC-M18/L29）：六个拆分设置页模块与工厂新模块补进
  no_store 与 Service Worker 预缓存，升级后不再出现新旧前端混跑；新增「index.html
  script 清单 ⊆ no_store ⊆ SW 预缓存」机械对齐断言防复发。

### 新增

- **工厂场景交互**：出货扩展为货车进场、等候、叉车搬运装货与驶离的连续流程；
  工头小羊沿场院巡检并停靠查看，点击可挥手；机台、车辆和人物增加悬停高亮与中文信息牌。
  所有活动仅作场景表现，不修改任务状态或产出统计；沿用低帧率刷新，减少动效时保留静态状态。
- **工厂四期：从「运维台」退回「可视化生产场景」**：工厂的主语是场景，不是又一份报表。
  - **痕迹（今天干了多少，场院上有形状）**：新增 `refreshProjectStats()` 单一口径
    （`S.stats[pid] = {done, rework, busy, lines}`，绘制层一律读 `FX.statFor`）。成品托盘
    按「6 箱一垛（2 列 × 3 层）、最多 2 垛、满垛插绿旗」码起来，攒满一垛就有一辆货车
    从出货道闸开出画面（`S.trips`，纯表现，不参与任何判定）；失败与被拦的轮次堆进场院
    角上的「返工区」红箱（封顶 6，空着时也画黄漆场地）。机台在跑时作业窗亮暖色、料口
    灯带走动、排气管冒气；30 分钟内到点的产线在机台前挂一个沙漏（越近上格沙越少，
    最后 5 分钟外圈闪）。
  - **厂区是有心情的**：新增 `refreshFactoryMood()`（`working / trouble / stopped / idle`），
    道闸抬落与染红、工头小羊在场院里踱步或退回门房、烟囱浓度与转黑，全部读这一个值——
    以前各写各的判定，会出现「门抬着、人不动、烟也不冒」的拼接感。
  - **回放今天**：工具栏「回放」拉 `factory.runs { view: "tokens_today" }`，把今天跑过的
    每一轮按顺序重演。**按轮次排队演**而不是按真实时间轴等比压缩（几十秒的运行摊到十几
    小时里只会闪一下）：每轮一个档期 0.9–2.6 秒、总时长上限 60 秒，进度条写这轮真实的
    开始钟点与「第 k/N 轮」；回放期间实时包裹停画，Esc /「回到此刻」退出。
  - **不缩放也要看清**：场景仍禁缩放，改在建模与取景上放大——厂区坪半宽 104→92、每线
    增量 10.5→9.5、机台 18×9×12.5→23×12×15.5、包裹 5→7；**取景只框所有厂区坪的包围盒**
    （`world.focus`，项目越少镜头越近，不再是一块空地中间几个小方块）；**布景压后**——
    厂区建筑整体往雾色拉 16%（`dimPal`），机台 / 包裹 / 成品 / 返工箱保持全饱和，两层
    颜色一分就知道哪里在干活。机台另加作业窗、2 格色带与一根排气管给出轮廓。
  - 回归：`test_factory_panel_logic`（`statFor` 取数与封顶口径）、
    `test_factory_ui_wiring`（痕迹接线 / 回放常量 / 心情四态）。

### 变更

- **工厂待发月台的包裹改立体建模**：待发 / 排队包裹原来是悬空的平面方块（接地影子
  比箱体还窄、完全被自身盖住），与全场景的等距三面体建模不搭。现在与成品垛的货箱
  共用同一套 `drawIsoBoxAt` 建模：贴地影子 + 三面箱体 + 顶面高光，最近一枚（马上
  开跑的）给成品顶面并画面单；两排包裹立在各自层线上，倒计时 / 等待标签改挂在自己
  包裹下方，层距按实体高度重排（排队 35 / 待发 56）。
- **工厂顶栏「需留意」灯与「演示」徽标改直角边框**：原来是胶囊圆角，与顶栏其余
  矩形控件不统一，按观感反馈改为方形（圆点仍为圆形）。
- **工厂的运维面板全部退回自动化页与会话侧**：撤掉顶栏六格计数条（运行中 / 排队 /
  需留意 / 今日做成 / 今日 token / 对话在跑），只留一盏「需留意」灯；撤掉厂区头的批量
  派工与批量暂停、面板里的「＋ 新建产线」表单与空厂区建线 CTA、抽屉首屏的体检数字
  （折进「更多：产线体检」）。目录默认折叠、厂区少于 8 个时筛选条不出现，宽度还给场景。
  **派工保留**：点机台或点目录里的产线，一次一条。原「对话在跑」一格的入口挪进工厂设置。

- **工厂场景动效与细节打磨**：晴天的云层低速漂移、日月轻呼吸，夜间光池微微起伏；活动运行的产线才会在所属厂区输送带上出现低密度流向高光，真实呈现调度厅到厂区的货物流动，待机厂区不会被误画成运行中。监控侧栏用状态色边线区分运行、失败与停工，厂区组之间补轻分隔，工具条与详情抽屉增加轻量纸面质感和一次性入场反馈。所有新增循环动效尊重 `prefers-reduced-motion`，外壳配色仍跟随六套主题，窄屏布局与自动化状态/调度语义不变。回归覆盖动效减弱分支、厂区状态接线与主题变量约束。

- **工厂计数直达与异常处理**：运行中、排队、今日做成、今日 token 支持点击与键盘查看明细，今日口径由服务端统一计算；运行列表防止旧请求覆盖新筛选。编排产线和运行可跨项目直达详情并定位工位，有拦截问题提供处理入口；定时产线历史按类型隔离，避免节点同编号混入。编排自动推进不再误记为手动，用户明确重跑按节点记录来源，会话忙退避后仍保留。

- **工厂停滞可视化：运行卡住了，画面上看得出来**：以前「这条运行挂住了」这条语义
  只存在于左面板的计时数字里——要用户自己拿「已跑 47 分」减去 `run_timeout_minutes`
  才发现。现在分三档直接画出来，**不叠任何数字**（具体多久仍在抽屉里）：
  **停滞**（`STALE_S` 300 秒没有任何进度更新，与 `liveStale` 同口径）= 包裹原地
  打转 + 箱体压暗 + 头顶一个 3×5 像素问号；**接近超时**（已跑超过额度 × `0.8`）=
  箱体转锈色发烫 + 机台顶冒烟；**已超时** = 箱体焦黑 + 机台冒浓黑烟。判定用进度
  事件的 `at` 优先于 `started_at`——长跑但一直在出活的运行不该被判成停滞；
  `run_timeout_minutes = 0`（不限）时超时两档永不触发，但停滞照常生效。机台侧
  同步：停滞时状态灯从绿转警示黄（「在跑但不健康」，与失败的红、正常的绿都不同），
  灯晕不闪——卡住的不该有「还在动」的观感。打转、问号浮动、冒烟在
  `prefers-reduced-motion` 下全部静止。回归在 `test_factory_ui_wiring.py`
  （三档判定顺序 / 出活的长跑不误判 / 不限超时时停滞仍生效 / 三档表现 /
  reduced-motion 降级 / 机台灯与烟）。

- **工厂排队包裹按等待时长分级**：以前排队只是月台出口三枚一样抖的警示色包裹，
  抖动幅度与颜色都不携带信息。现在后端 `factory.state` 多给一份 `waiting` 明细
  （额度之外真正在等的那几条，含 `due_at`，按到点时间升序，上限 20 条，不含任务
  指令与预授权），前端按每条自己等了多久分三档：**1 分钟内静止、1–3 分钟轻抖、
  3 分钟以上快抖 + 转红**。用分段而不是连续插值——10fps 的像素场景里连续变化读
  不出差别。等最久的那一枚额外挂「等 N 分」标签，只标一枚（整排带字会把月台糊成
  一排，而最久的那条才是要处理的）。只有计数没有明细时（旧快照 / 编排节点排队）
  退回按计数画、标签不出现，不编造等待时长；`due_at` 缺失或为 0 时等待时长记 0，
  不算出负数。点排队包裹打开该产线抽屉、不派工（它已经在等，再派只会被
  `already_running` 挡回来）。回归在 `test_factory_ui_wiring.py`（三档阈值与判定
  顺序 / 无明细不编造 / 标签指向最久的那条 / 点击不派工）与
  `test_factory_api.py`（`waiting` 进契约）。

- **工厂调度厅泊位 + 装配线流向**：两处都把「画面里缺的那半句解释」补上。
  **泊位**把 `max_parallel_runs` 这个抽象额度画成看得见的车位：厅基座南沿一排凹槽，
  空闲是暗槽 + 灰灯，占用是亮起的凹槽 + 脉动绿灯；数量随配置变、上限 6 个，额度
  口径与后端 `max(1, int(...))` 同一条（0 / 负数夹到 1，而不是当成「不限」用 `||`
  回落默认——那样会和后端的排队计数对不上）。有运行时厅名旁边报「额度 used/cap」。
  待发月台借此排成由厅向外的三层：泊位 23 → 排队包裹 33 → 待发包裹 44，排队紧贴
  泊位外侧才读得出「额度占满、这些在等」。**装配线流向**取代了原来的三颗灯珠：
  带面按上游 `done` 逐段变亮，任一工位 `error` / `cancelled` 时它之后的整段带面
  画成红色断口、断口前堆一小撮料，下游工位挂红色虚线表示「等料」；每个工位上方站
  一个小料箱，`done` 是成品箱、`running` 是抖动的料箱、`ready` 是空的待料框、
  `blocked` 只有暗灯。工位上限 6 个（`PIPELINE_MAX_NODES`），超出仍回抽屉列出。
  回归在 `test_factory_ui_wiring.py`（绘制接在模型之前 / 额度口径 / 三层不重叠 /
  断口与等料 / 三灯珠写法已移除）。

- **工厂待发月台（未来排期可视化）**：场景以前只表达「此刻」——包裹凭空从调度厅
  冒出来，看不到还没开始的那一段。现在调度厅前沿摆一排静止包裹，代表未来 30 分钟内
  会到点的定时产线，越近越靠前、颜色越暖，最近三枚标倒计时（大于 1 分钟给分、60 秒内
  精确到秒），超出 7 枚的折叠成「待发 +N」。到点但没抢到并发额度的运行画在月台出口，
  用警示色与轻微抖动表示卡住——计数条上那个「排队 N」第一次有了空间上的对应物。
  四种情况不进月台：在跑、停工（项目目录不可用）、超窗、已过期。eta 用本机时间现算，
  不用快照里的 `state.now`（两次拉取之间会冻住）。排布由绘制层算一次、交给标签层复用，
  标签另加了 `placeLabelAt` 走屏幕坐标——倒计时彼此只隔一格，走 `placeLabel` 的
  名牌互压检测会被第一枚全部压掉。点待发包裹只打开该产线的抽屉、不派工：还没到点的
  那一轮不该因为一次误触提前跑起来。回归在 `test_factory_ui_wiring.py`（计算层与四种
  排除 / 绘制在在途包裹之前 / 排布复用 / 点击不派工）。

- **工厂厂区级异常信号**：「哪座厂区出事了」以前只有左面板的「连错 N」和机台上那盏
  几十像素的小灯能表达，45° 全景下根本扫不到。现在把判定提到厂区一级，分两层画：
  场坪外缘一圈脉冲光晕（画在模型之前，只从坪沿透出来、不盖机台），场院后沿立一根
  警报灯柱（画在模型之后，不会被任何前景挡住，全景下也能一眼定位）。等级口径：
  停工（项目目录不存在）= 4，连续失败达 `alert_after_failures` 阈值 = 3，上次失败 = 2，
  空产出 / 有工具被门控拦下（`partial`）= 1；同一厂区按等级最高的那条产线算——「有拦截」
  被「失败」压住是刻意的，前者提示补预授权、后者在烧时间。停工是结构性状态不是正在
  发生的事，画成静止红环 + 封锁带、灯头半透明常亮，不参与闪烁；`prefers-reduced-motion`
  下脉冲幅度归零，退化为静止描边。判定每帧算一次、两层绘制共用同一份结果，避免出现
  「地面红灯、灯柱黄灯」的错位。回归在 `test_factory_ui_wiring.py`
  （判定函数 / 两层接线与前后顺序 / 停工不闪 / 阈值读配置）。

- **西侧物资场补位**：台地左角外侧、后勤仓库与料场之间那块空沙地新增一组物资 / 检修场——
  平顶库房、双坡工棚、备件储罐、小办公室、管廊、卡车与小龙门吊，外圈后勤带不再空一块。
  整组摊开约 100×60：主库房、前后工棚、储罐、龙门吊与两辆卡车分置四角，场坪收成 76×50，
  右侧设备直接落在沙地上，不再挤在一角。整组向右上收进台地左角，既让开前沿道路，也避开
  上方大仓库；按近景配色绘制（不标 bg），细节、窗光与门灯在夜里能看清。整组照常按
  `facilityAnchor` 随项目变多外移；`gantry` 同时补上接地影分支。回归由场景
  探针的通用绘制 / 接地影 / 取景包围盒覆盖。

- **料场补场院内容与夜间照明**：料场左侧补两堆露天煤、地磅（黄黑秤台 + 双端警示条 +
  计量立杆）、三辆排队卡车和一间磅房；地磅组摆在煤棚左侧，避免等距投影下被棚顶挡住。
  夜间所有路灯加地面光池，料场两盏冷白投光、棚口 / 磅房 / 大门暖光，筒仓与提升机塔
  留冷色高光，卡车亮前后灯。新增 `coalPile` / `weighbridge` / `floodlight` 三种模型与
  `drawLightPools` 地面光池层（先于主体绘制，避免灯光盖住建筑），调色板补 `oreLight` /
  `glowCool`。回归在 `test_factory_scene_models.py`（场院内容 / 通用绘制 / 接地影）与
  `test_factory_ui_wiring.py`（绘制分派 / 光池接线）两处。

- **料场三排再放宽一档**：筒仓行沿纵深后退（44 → 62）、三只仓的仓距 16 → 24、提升机塔与
  末仓之间多留 9 单位，围栏同步外扩。等距投影下后排的高体量会向上压住中排，原来的间距让
  煤棚与筒仓群糊成一坨；拉开后中排与后排之间露出沙地，塔、仓、棚各自可辨。

- **料场改成顺着公路排、最高的筒仓群退到最远一排，并按「三排 + 围栏」重组**：前场料场原来
  把「纵深」当成世界 y 轴，而这条前缘公路是斜的（台地前缘那两条边），于是整排与马路不平行、
  最高的筒仓群反而压在最靠路的一侧，一眼看不出是个什么建筑群。现在整组改用「沿公路 (u) /
  纵深 (v)」两条轴表达：贴路一排是卡车 / 料箱 / 油桶与两端灯杆，中排是拱顶煤棚（进深收薄、
  开口朝公路），最外一排是筒仓群 + 提升机塔（料场最高的地标，三只仓沿公路排开），排与排之间
  留出空档；运煤线从塔顶斜落到煤棚脊，把后排与中排连成一整套。另加一道**矮围栏**（外侧三面
  围合、靠公路一侧留出入口、门口立一根高门柱）把三排圈成一组——底面仍是沙地，不铺场坪。
  为此新增 `fence` 模型（沿 path 立柱 + 两道横杆），`coalShed` 与 `siloBattery` 带上 `axis`
  （沿公路方向的世界单位向量）：绘制、接地影、取景包围盒与 `alignYardToRoad` 的「最靠路
  那面墙」实测都按轴系算，轴对齐零件走原口径、不受影响；罐区不动。回归在
  `test_factory_scene_models.py`：料场主体的轴必须等于公路方向、筒仓群的贴路垂距明显大于
  煤棚，且料场必须有围栏。

- **工厂场景补两组厂外建筑（前场料场 / 罐区，六种新模型）**：全景里最容易空着的就是九宫格前缘
  那片沙地，这一轮用两组近景建筑把它填起来，六种模型都按既有「盒体 / 圆柱 / 传送带」同一套
  等距语言手绘，不引入新素材。**西侧料场**：拱顶煤棚（高柱 + 平檐双坡屋盖，前侧全开，棚下压着
  露出来的煤堆——檐口比煤堆高约一个坪深，料才不会被屋盖整个盖住）、筒仓群（三只带支腿锥斗的
  筒仓 + 斗式提升机塔，塔顶机房与仓顶用一条输送管连通）、一条从塔顶落到煤棚的运煤线，配卡车、
  料箱、油桶与灯杆。**东侧罐区**：湿式气柜（三节套筒互相套着升降，外套导架、外梯与中间检修
  平台）、循环水池（下沉水面、池壁、溢流堰与两侧栏杆，夜里水面反灯）、装车台（四柱顶棚、两根
  鹤管、计量牌）、火炬塔（细高塔身 + 燃烧头 + 三只引火管，昼夜都有火苗与烟柱，夜里最显眼），
  配泵房、短管廊与罐车。两组与后场两翼同一套锚点机制（项目变多时整组外移、组内相对位置不变），
  但**不标 `bg`**：`bg` 会被雾化调色板压成远景色，摆近景会发灰——`utilityGroup` 因此多了个
  `near` 实参。五种新模型另有接地影分支（水池是下沉的，反过来不该有方形影）。回归在
  `test_factory_scene_models.py`（全局几何 / 假 Canvas 逐件绘制 / 整组外移 / 形状参数）与
  `test_factory_ui_wiring.py`（绘制分派 / 阴影分支 / near 标记）两处。

- **工厂前场两组再收一手：去掉最下面那条路、贴合主干道、拆掉底部平台**：上一版给两组各铺了一块
  混凝土场坪、还横了一条前场连接道，实拍下来场坪像「白色底板」把建筑托在半空、连接道像一条
  跑道横在场地前方。现在：**场坪整块去掉**，两组直接落在沙地上（模型基准高度一并归零）；两条
  场内道南端只多出十来单位，不再是通往沙地的断头路；最下面那条连接道**删除**，全图只留「两条
  场内道 × 主干道」两处十字。贴近关系也改成**实测**：整组建完量一次「最靠路那面墙沿外法线到
  公路中线的距离」，再把整组挪到 `ROAD_CLEARANCE`（14 单位 = 一条排水沟），改建筑布局不用回来
  手改常数——回到手算常数那种写法一旦布局微调就会静默失准。

- **前场两组重排成「两排 + 两端灯杆」**：原来建筑之间空一大截、小物件全挤在一角、灯杆插在杂物堆
  里，一眼看着就散。现在两组都按同一套结构摆：贴路那一排是主体（料场：煤棚 + 筒仓群，间距就是
  那条运煤线的跨度，塔顶正好落到棚脊；罐区：气柜 + 循环水池 + 泵房/管廊），南面一排是装卸与
  配套（料场：卡车停在棚口、料箱油桶靠着筒仓；罐区：装车台 + 罐车整块挪到生产排前缘以南——
  棚子在 h=15 处张开，压到气柜或水池底上就看着粘在一起），灯杆改站南面两角收边（原来贴着
  建筑放会被屋盖和塔身挡掉）。装车台也顺手收小一档（22×11），不再是一块压场的白板。

- **场内道整条删除（前场只剩园区主干道）**：两条竖直穿过场地、跨过主干道的场内道，在全景里像
  两根立在沙地上的长杆，跟旁边的小建筑不成比例，实拍一眼就被挑出来。连同只服务它的那套东西
  一起撤掉：`kind="road"` 模型、`drawRoadModel`、`drawLayer` 里的 0.5 中间层、阴影分支的
  `kind !== "road"` 例外。主干道（V 形 + 两端延长）与「两组贴路边」的实测对齐保持不变；
  回归里加一条「前场不许再出现 road 模型」，防止它自己长回来。

- **工厂场景补前场路网，两组厂外建筑改贴路边（并修倾斜度）**：第一版两组摆在沙地中间、场坪
  用的是 2.86:1 的扁菱形（全场景是 2:1），所以看着「和别的图不是同一个角度」。现在场坪统一
  **2:1**，位置也不再写死坐标，而是**按当前台地尺寸算出公路外侧一点**（公路走向就是台地前缘
  两条边，台地随项目变多长大时两组跟着挪），并标 `plateauAligned` 短路掉按环数的二次位移——
  坪内缘与公路之间只留一条排水沟的宽度。道路这一侧：主干道两端顺走向各延长 150 单位出图，
  两条**场内道**从园区一侧斜跨主干道、穿过场坪（走两组建筑之间的空档，罐区那条正好从装车台
  顶棚下穿过）到坪前，再由一条**前场连接道**横穿两条场内道——三处十字就是「交错感」的来源。
  场内道做成 `kind="road"` 的模型并**单独占一层**（铺装之上、立体件之下）：上一版把它们画在
  所有模型之后，结果路面横在建筑上像一根架空梁；路面标线也去掉接地影与深色描边（会看成圆管）。

- **工厂昼夜与现实天气**：工厂场景的昼夜不再跟主题明暗走——06:00–18:00 取昼盘、其余取夜盘；
  开启现实天气后改为按当地日出日落（`is_day`）判断。设置里新增「天气城市」：只把城市名交给
  Open-Meteo 地理编码取经纬度，再按坐标取当前天气码 / 气温 / 日出日落，免密钥、30 分钟缓存、
  不做 IP 定位；关闭时一次网络请求都不发。WMO 天气码映射到晴 / 多云 / 阴 / 雾 / 毛毛雨 / 雨 /
  雪 / 雷雨，场景分别画低垂灰云、整体压暗、雾层、雨丝、雪片与雷闪；HUD 右侧多一枚可点击的
  天气胶囊（显示城市 / 天气 / 气温，失败显示不可用）。请求失败时沿用上一份可用快照，
  不让场景突然放晴。新增 `factory.weather`（本地专属）与 `[factory] weather_location`，
  回归在 `tests/test_weather.py`（解析 / 缓存 / 失败降级）与工厂 UI 接线测试。

- **工厂（跨项目自动化，三期：判定可信 / 无人值守兜底 / 操作闭环 / 视野扩展）**：二期之后工厂
  已经能看到「在跑什么」，但**看到的东西不敢全信、看到之后也动不了手**。这一轮补四件事。
  **判定可信**：`automation_runs` 增 `denied_count` / `error_kind` / `outcome` /
  `outcome_source` 四列——无人值守下 `HeadlessGate` 对未预授权的写操作是静默 DENY，拒绝事件
  以前被整个丢掉，「成功率」于是天然接近 100%。现在 `make_progress_emit` 认
  `permission_resolved` 的 deny 决策，把次数与工具名记进运行行（运行详情显示「被拦 3 次」，
  机台标签与面板进度上也带「被拦 N」），批次视图按 `denied_count` 自动把 `done` 降级为
  **partial（有拦截）**：跑完了不等于做成了。失败再按关键词归一成 5 类
  （权限被拒 / 模型或网络 / 目录或文件 / 步数或预算 / 超时），抽屉里一眼看出该去勾工具还是
  去修目录。运行详情多「这轮算过 / 不算 / 撤销判定」三个按钮（新增 `factory.run_mark`，
  同样本机专属），人工判定优先于自动判定，成功率的分母分子都跟着它走。
  **无人值守兜底**：`run_cron_task_core` 加单次运行硬超时（`[factory] run_timeout_minutes`，
  默认 60 分钟，0 = 不限），超时按失败收尾并释放占用位——没有它，一条挂在模型流式 / 网络上的
  运行会永远显示「运行中」，之后每 20 秒只能记一条「上一轮未结束」；扫描循环加全局并发闸
  （`max_parallel_runs`，默认 3，与编排节点的 `PIPELINE_GLOBAL_CAP` 同口径），超出的到点任务
  留在队列里等下一轮，计数条的「排队」改成「定时等待 + 编排待运行」合计（以前恒为 0）；
  连续失败达阈值（`alert_after_failures`，默认 3）推一条聚合告警，同一条产线每天最多一条，
  桌面通知总发、渠道推送沿用该任务的 `notify_channel` 开关。**操作闭环**：「全部运行」升级成
  状态 / 厂区筛选 + 分页（后端早就支持 `status` / `project_id` / `offset`，前端以前只拉 60 条
  平铺），行内可直接「打开产出」；运行详情与产线详情都加「去编辑」——切到该厂区、打开右侧
  自动化标签并把任务行滚进视野高亮（`openAutomationFor`），不用再自己返回对话 → 切项目 →
  开面板 → 找任务；编排节点的产出全文（`<项目>/.skysheep/pipeline-results/node-<id>.md`）
  现在点得开。**视野扩展**：计数条多一格「对话在跑」，点开是只读快照——把 `core/runs.py` 的
  RunCenter 在跑的对话轮与后台子代理列出来，带「去会话」；超过 5 分钟没有更新的标红为
  「疑似卡住」。工厂至此覆盖「定时任务 + 编排 + 对话轮 + 子代理」四类 Agent 活动。
  顺带修掉三处观战口径缺口：厂区目录不存在时**不再照常派工**（以前 `due_cron_tasks` 不看目录、
  `_cron_execution_context` 还会回退到当前项目，等于把 A 项目的 prompt 跑进 B 项目目录）——
  现在到点先校验目录，不可用就记一条 `error`（归因 path）并照常排下一轮，与工厂挂的「停工」牌
  同一个结论；「需留意」计数不再被 50 条列表截断（计数用去重全集，列表仍给前 50 条并注明）；
  「全部运行」里属于已删任务的运行不再渲染成空名字；工厂里点「打开会话」以前把 12 位十六进制
  会话 id 过了一次 `Number()`，实际一直是坏的，现已按字符串传递。

- **工厂（跨项目自动化，二期：叫停 / 工序 / 体检 / 成本 / 需留意消化 / 面板筛选与批量操作）**：一期把自动化摆进了厂区，
  但只能看「在跑」和计时——看不出这一轮在干什么、跑歪了也停不下来、事后也说不清哪条线在退化。
  这一轮补上四件事。**叫停**：在跑登记表从 id 集合改成 `id → asyncio.Task`，抽屉里多一个「叫停」
  （带确认），只中止这一轮——启用状态与排期不变，落 `cancelled` 终态，不算失败、不进「需留意」，
  也不拉低成功率；只有后台派工的句柄允许取消（取消一个正在等回执的请求任务会连带掐掉 WS 回执），
  所以 `cron.run_now` 那种同步执行的句柄会明确回一句「无法从工厂叫停」，不假装成功。
  **工序进度**：无头运行原本把事件流整个丢掉（`pass`），现在只把「当前工具名 + 已执行步数」
  压成 1 次/秒的进度事件（`factory_run` / `phase=progress`，只带运行 id，不带名字与结果），
  显示在机台上方、左侧监控面板（「在跑 fs.write」）与抽屉的「在跑」一行；超过 30 秒没有新事件
  就当作没有，不显示过期工具名。**产线体检与成本**：抽屉里给出近 7 天成功率、平均 / P95 / 最慢
  耗时、连续失败次数与最近 20 次状态色条（成功率分母只算真尝试，排除运行中 / 跳过 / 叫停；
  连续失败按 outcome 口径：error / interrupted / empty 与人工判负都算，遇到 ok / partial 清零），
  `automation_runs` 增 `in/out/cached_tokens` 三列，收尾时按
  「会话 + 本次时间窗」从 `usage_log` 汇总，运行详情多一行「用量」，顶部计数条多一格「今日 token」。
  **需留意可消化**：新增 `factory_acks` 表按产线记一个时间戳，抽屉里逐条或「全部知道了」，
  标记之后的新失败会重新浮上来；停工与孤儿属于结构性问题，修好即消失，不给这个按钮。
  另外修掉两处「观战窗与真实状态脱节」的旧账：`cron_updated` / `pipeline_updated` 此前没有接进
  工厂，导致跑完后的「下次运行」还是旧值、在自动化页新建 / 暂停的产线要重开视图才看得到——
  现在收到这两个事件就做 200ms 防抖的整份快照重拉；「需留意」的 24h 扫描也不再被「最近 500 条」
  截断，改按 7 天窗口一次取回（体检与需留意共用同一份样本）。`factory.run_now` 改为后台派工、
  请求立刻回执，不再让「立即运行」按钮一直转。新增 `factory.cancel` / `factory.ack` 两个方法，
  与前六个一样本机专属。**观战窗可读性收尾**：左侧监控面板顶部加一条筛选——`全部 / 在跑 /
  需留意 / 停工` 四个模式加关键词搜索（匹配厂区名或产线名，命中厂区名时整座厂区放行；空结果
  给「清除筛选」出口；筛选只作用于面板，场景始终画全部厂区），厂区变多以后不用再从头翻；
  厂区头加两个批量按钮（`▶` 把这座厂区里待命的产线各跑一次、`⏸` 暂停这座厂区启用中的产线），
  都要先确认、单次派工最多 5 条（超出部分在确认框里说明不派）、串行执行并回报「几条已派 /
  几条未派」，样板厂一律禁用；面板支持 `↑ ↓ / Home / End` 逐行移动焦点、`Enter` 打开，
  键盘也能走完整个面板（焦点在产线行上时面板照常刷新，不会把焦点抽走）；样板厂播放期间
  顶部计数条整体灰掉并挂「演示」标记，避免把演示数字当成真的。

- **工厂（跨项目自动化，一期）**：左侧导航新增第三个顶层视图「工厂」，与「对话」「设置」并列，
  把全部项目的定时任务与编排摆进一座等距三维厂区——沙地与远处沙丘铺底，石台钢塔的调度厅
  居中，每个项目一座带围栏场院、灰钢厂房、锈色筒仓、处理机组与高架传送带的厂区（按侧栏
  项目顺序排列），每条自动化一条产线，每一次真实运行是一枚沿传送带行进的包裹，成功后
  成品码上托盘，点开直达本次运行的会话或产出文件；建筑/筒仓/传送带都是三维模型，三面
  受光、按深度排序、带地面投影，烟囱冒烟、处理机组溅火星；日间是黄金时刻的沙漠工业区，
  夜间是钢蓝暮色配暖黄窗光。项目建筑群分为八类：双烟囱重工铸造厂、长仓集装箱物流区、
  高塔低翼加工区、错落联排制造坊、双机房散热阵列、玻璃退台研发园、双跨装配大厅与
  多罐管廊精炼站；主附楼位置、数量、体量和地面设备分别设计，不再共用右筒仓加左集装箱
  的固定组合，保持统一工业材质。整片厂区采用贴地园区，不绘厚岩壁；已移除两条装饰铁路，
  远处保留储罐、仓库、输电塔与雾化天际线。双冷却塔立在外围混凝土机组坪上，带收腰曲面、
  开口塔喉、爬梯与蒸汽，泵房与短管廊把机组接回地面，另增变电站、水塔和维修库。
  世界改为 3×3 网格：调度厅居中、项目占外层八格（格线不画），超过 8 个继续向外扩圈；
  公用设备贴近外沿，左上新增后勤楼、检修车间与物资库建筑群，右上新增能源厂房、泵房、
  双储罐及短管廊，随外围扩圈整组移动，不占项目格或虚构任务。远景高架传送桥做雾化，不压在厂区上方。厂区保持「后场建筑、前场任务」
  分区，筒仓、烟囱、庭院、冷却柜与装卸区按厂型选配，真实机台与成品托盘保留。建筑占地
  收在菱形坪内，调度厅与项目入口直线连接，再接前场枢纽，短支线停在机台身后。
  锯齿屋顶沿厂房
  顶面共边建模；墙面补勒脚、分缝、腰线、双面窗、卷帘门、雨棚、屋顶机组、爬梯护笼与
  出料管；场院坪补环缝、坪缘石、角柱、安全黄线、通道、轮胎痕、地井格栅与入口斑马线，
  前后加围栏。调度厅补台阶、控制室玻璃带、玻璃冠竖梃、四角灯柱与旗杆。铺装先绘制、
  长传送带按短段参与深度排序；名牌按「调度厅 > 项目 > 机台」避让，机台名只在比全景
  更近时出现。像素缓冲从 1/3 提至 1/2 以保留结构细节；日位改到左上，与受光/投影方向
  一致；远景工业带缩小后移并隔一层阶梯薄雾；夜间补室内窗光、传送带边灯与月亮，台面
  按月光提亮一档。台面尺寸按厂区坪反推、后缘压在地平线下，全景取景计入塔体高度；
  保留远景沙丘与薄云，修正岩石调色板缺失与远景输电塔悬空。
  大型公用设备只作场景设施，不虚构项目供货或运行状态。顶部四个计数（运行中 / 排队 /
  需留意 / 今日完成）配真实时钟；左侧常驻监控面板按厂区分组，逐条列出产线状态灯、
  触发方式与下次时间，点一行镜头飞到对应厂区；底部工具栏提供全景、缩放、名牌开关与
  「全部任务」；点包裹看运行详情，点机台看最近 20 次运行与「立即运行 / 暂停」，
  都在右侧抽屉；窄屏（≤860px）不画场景，只留信息等价的列表；系统开了「减少动态效果」时
  场景退化为静态快照。暂停的产线挂停工牌、不再到点派工，同一任务上一轮没跑完又到点
  会记一条「跳过」并计入「需留意」。**运行历史**：新增 `automation_runs` 运行账本，
  每次运行（定时到点、手动派工、编排节点）都留一行，含触发方式、起止时间、耗时、
  结果摘要与错误（编排节点自动重试的每一轮也各记一行，同一工位可能连出多枚包裹）；
  应用强退重启后，残留的运行统一标为「中断」，不重复派工。历史默认
  保留最近 2000 条 / 30 天并自动清理，进行中的行不会被清掉。**派工与安全**：立即运行、
  暂停 / 启用、给指定厂区新建轻量定时产线，都只决定「哪个已登记的任务运行」——执行
  仍按目标项目自己的工作目录、白名单与权限门，不新增命令执行路径。六个 `factory.*`
  方法（`state` / `runs` / `run_now` / `toggle` / `line_add` / `save`）只在本机可用，
  远程 / 手机连接调用一律被拒，打开工厂只显示「工厂仅在本机可用」。没有真实产线时
  播放「样板厂」演示，数据只在内存、明确标注、永不写库。配置落 `config.toml` 的
  `[factory]`：工厂入口开关、样板厂、昼夜天色、运行历史保留条数与天数、同屏包裹数
  （默认 60，超出折叠为「+N」）。一期不联网。

- **设置 · 归档管理**：新增独立设置页，归档从「侧栏弹窗只能看当前项目」升级为全局
  管理——已归档会话按项目分组折叠展示（快聊单列一组），支持搜索、按更新/创建时间或
  标题排序、按项目筛选；组内单发恢复/删除，组菜单整组恢复/删除，顶部「全部删除」
  一键清空（删除均需确认，只碰已归档的会话）。**自动归档旧会话**：开关 + 保留时长
  （3/7/14/30/90 天，默认关、14 天），后端每小时巡检一轮，把最后活动超期的会话
  自动收进归档；置顶、正在运行与当前打开的会话不受影响，单轮限量 200 个防一次性
  打满广播；自动归档只改标记不删数据、也不触发记忆提炼（静默家务不花模型调用），
  随时可在本页恢复。配置落 `config.toml` 的 `[archive]`，远程客户端不可调用管理面
  方法（与数据保留策略同姿态）。

- **设置 · 浏览器控制**：新增独立设置页，把浏览器这套能力与其运行环境收在一页。
  **启用浏览器控制**（决定 `browser` / `web_page` 是否注册给 Agent，从「技能与工具」
  页搬来）；**忽略证书校验**——内置浏览器不再校验证书，自签证书的本地站点能直接打开；
  只影响浏览器本身（应用窗口与右侧预览面板重启后生效、无头浏览器下一次动作生效），
  网页抓取与模型请求仍认「高级 · 网络」的自签 CA；**浏览器数据**两档清除——
  「清除缓存」只删 HTTP / 代码 / GPU / Service Worker 缓存，保留 Cookie 与站点数据，
  「清除全部」连 Cookie、站点数据与本地存储一起删（那份 profile 正被运行中的应用
  使用、无法在使用中删除，所以登记为待办、在下次启动时于窗口创建之前落地；桌面壳与
  `skysheep app` 两个入口都执行）。忽略证书校验落 `config.toml` 的
  `browser_ignore_cert`，改开关与清数据仅本机可调用。

- **工厂昼夜有日出日落过渡，不再两档硬切**：昼光系数（0..1）取代布尔昼夜——
  以日出 / 日落为中心各 ±40 分钟过渡带，带内昼盘与夜盘逐字段插值（天空、地面、
  钢构、窗光等全部调色板字段），开现实天气时过渡带跟随当地日出日落时刻，只有
  `is_day` 布尔时仍硬切。插值结果按 1% 量化缓存（不每帧重建对象），静态地面层
  的缓存 key 同步升级为调色板引用（过渡带每个档位各一份）。回归：panel 探针新增
  昼光系数行为断言（九个关键时刻的系数值），静态层缓存断言同步更新。

### 变更

- **界面设计规范系统化收口（纸墨身份与布局骨架不变）**：字号 21 种裸值归并到 6 档令牌
  （`--fs-cap/sm/md/base/title/display`，全文 621 处引用），新增间距阶梯 `--sp-1..6` 与
  跨组件 z-index 分层 `--z-*`（21 个裸值收编）；组件区硬编码颜色全部进主题变量
  （搜索高亮 `--mark-*`、警示横条 `--alert-*`、diff 增删色 `--diff-*`、开关滑块、二维码底、
  图上压层芯片），搜索高亮与重启横幅的三主题补丁块删除——今后新增主题不必再满文件找漏。
  录入控件（表单 / 弹窗 / 搜索框 / 下拉）统一一套皮与同一种 focus 蓝环（单一分组规则统管），
  `role="button"` 行卡片补齐键盘焦点环；Mods 弹窗背衬并入通用弹窗语言。

- **响应式断点成体系，移动端升为一等公民**：孤立断点归并为 520 / 860 / 1100 三档
  （协作卡与 Hooks 的窄屏降级统一到 860）；新增平板档——侧栏与右面板各收窄一档、
  右面板启动默认收起且不回写桌面偏好；手机端补齐设置页折行整宽搜索、触控目标
  （导航 36px / 列表 32px）、刘海屏 `safe-area-inset` 让位、小屏弹窗近全屏与右面板
  抽屉铺满；新增抽屉边缘滑动手势（纯表现层，与 ☰ / 顶栏开关同一通道，老内核静默降级）。
  浮层菜单统一 `ui-pop-in` 入场动画，设置页加载占位由灰字改为骨架屏闪动条。

- **冷却塔机组坪删除**：上一版的旋转机组坪仍然读不成平地，整块撤掉；两座冷却塔、泵房和
  管廊直接落在沙地上（z0 归零），不再有底盘与边界 / 台地的对齐问题，`rotPad` 绘制与接地影
  一并移除；泵房与短管廊退到塔组左后方，接回左塔，和塔身、能源区都拉开。

- **料场围栏校准为顺两条马路的 U 形**：靠公路一侧完全敞开；后侧一条长栅栏沿东南—西北
  （与近侧公路平行），左右两条翼栅沿东北—西南（与另一条马路平行）。原先横在缺口里的门柱
  栅栏撤掉，不再把出入口当成第四道围栏。场内三排同步改用同一 L/R 坐标系重排：后排筒仓、
  中排煤棚与煤堆、前排地磅与排队车都收进围栏，排队朝公路出口收口。

- **全场景建筑细节强化**：共享盒体渲染器补了平顶檐口厚度、女儿墙内线、天窗、第二台屋顶
  机组 / 跨顶管线与远景检修口；锯齿屋顶加压脊线、檐口线和两道檩条；高厂房（h ≥ 40）
  多一排窗。所有盒体建筑补落水管，高体量右立面补检修爬梯；大门加门槛压条与夜间门灯，
  非远景建筑门口在地面投一圈暖光池。煤棚屋面加檩条、两块天窗和脊部通风帽；筒仓在放大
  后画仓身检修梯，提升机塔补塔身外梯、塔脚控制箱和顶部障碍灯。西侧物资场改成近景配色，
  细节不再被远景雾压灰。回归由场景探针的通用绘制 / 颜色 / 取景包围盒覆盖。

- **工厂工具栏补回「全景」按钮**：镜头仍是固定 45°——滚轮不改比例、鼠标拖动不平移，进厂区
  聚焦只在「全景」与「这一个厂区」两档之间走。但聚焦后只剩 Esc 能退回全景，第一次进工厂的
  用户很容易卡在放大的厂区里；现在工具栏恢复「全景」按钮，与 Esc 同一出口，滚轮仍不改比例。
  `factoryEscape`、设计稿 §15.5 与 `index.html` 里的注释同步改写；工具栏最终是
  「全景 / 名牌 / 全部运行」。

- **侧栏「工厂」入口上移成「工厂看板」**：它原本混在七个功能菜单项里，现在提到「新建会话」
  正下方，与它共用同一身主操作皮（同样的纸面卡片 + 蓝色图标），名字改为**工厂看板**。收起
  侧栏的窄栏里一并挪出图标条，改排在「＋ 新建会话」之后——两处渲染面保持同一套顺序，
  只是工厂看板从此不参与那段功能菜单的顺序比对（`test_side_nav_order_matches_rail` 相应
  改成「功能菜单两处一致 + 主操作位两处都在」两条断言）。动作分发没动：`#btn-factory` 仍
  走 app.js 里那唯一一处 onclick，工厂设置里的入口开关照旧同时管住展开态与窄栏两个入口。

- **依赖升级清掉 pip-audit 告警**：`pillow` 12.3.0 → 13.0.0（8 项 CVE，均修在 13.0.0）、
  `certifi` 2026.7.22 → 2026.10.19（PYSEC-2026-4320）。CI 的 `pip-audit (locked deps)`
  从 10-21 12:28（`dc4243f`）起转红就是这两条，与代码改动无关——漏洞库更新后锁文件里的旧版本
  被扫出；锁升级后本地跑 CI 同款命令（`uv export …` + `uvx pip-audit -r … --strict`）已无已知
  漏洞。Pillow 跨大版本只升级依赖、未改调用代码：源码里没有用到 13.0 移除的旧 API，
  截图 / 文档 / 图片工具相关的 150 项用例与全量 2977 项均通过。

- **依赖升级清掉 pip-audit 告警（第二轮）**：`pypdf` 6.19.0 → 6.21.2（11 项 CVE，
  CVE-2026-113786 / 113789–113795 / 115572 / 115580 / 115585，最高修在 6.21.2）、
  `opentelemetry-api` 1.44.0 → 1.45.1（CVE-2026-114603，修在 1.45.1，经 `mcp` 传入）。
  CI 的 `pip-audit (locked deps)` 在 10-24 的推送（`4595829`）转红就是这两条，依旧与代码
  改动无关——漏洞库更新后锁文件里的旧版本被扫出；锁升级后本地复跑 CI 同款命令
  （`uv export …` + `uvx pip-audit -r … --strict`）已无已知漏洞。两者均为纯依赖升级、
  未改调用代码，全量 `-m "not e2e"` 3097 项均通过。

- **两份 README 重写**：中英 README 参照 proma-ai/Proma 的骨架整体重排——开篇先给能力一览
  （协作 / 执行 / 自动化 / 扩展 / 桌面 五组）与独立的「设计理念」一节（三栏布局不是装饰、
  项目与会话与记忆与技能的分区注入、每一步看得见管得住撤得回、为什么要多模型协作）；
  「多模型协作」先给一张五维对比表（谁在说话 / 适合的活 / 怎么收敛 / 成本控制 / 权限边界）
  再逐个模式展开，接力明确为独立工作台而非第四种协作模式；功能详解按能力分小节并配截图，
  每节讲「为什么这么设计 + 怎么用」（消息与文件改动、模型与用量、定时任务与日程、
  记忆与归档、扩展三入口）；「和终端 Agent 有什么不同」改为七维对比表；「开发与贡献」
  由泛泛的欢迎语改为具体提交约定（加功能的四处落点、新工具必须声明 safety 与 MCP 四注解、
  文本走 textio、流式新增事件要同步 `_MERGEABLE_DELTA_KINDS` 并保证三条路径 flush）。
  同时补齐此前只在设置页与设计文档里出现的能力——Mods 扩展、全局出网（代理 / 绕行名单 /
  自签 CA）、会话归档管理与浏览器控制页；内置工具数由 28 更正为 30（子代理 `spawn_agent` /
  `check_task` / `wait_task` 三件套另计），英文版右侧面板由十页签更正为十一。
  官网落地页首屏未改动（口径与新版 README 一致；后续只在「定时自动化」场景文案里补了工厂看板），
  文末 Star History 未加；同时补齐 6 张界面截图
  （圆桌 / 团队 / 对抗 / 项目记忆 / MCP / 技能），随后又补了工厂看板截图；两份 README 各 13 张图。
- **浏览器控制开关从「技能与工具」搬到新的「浏览器控制」页**：工具页只留「电脑控制」
  开关与内置工具清单（它管的是「Agent 能用哪些工具」），浏览器这套的运行环境设置
  （证书、浏览器数据）都在新页，开关与它们放在一起。

- **右侧面板标签管理**：标签可拖动排序、右键菜单（重命名 / 清空 / 关闭 / 关闭其它）。
  标签栏改为**始终均分压缩、不再横向滚动**：不足 92px/个藏图标只留字，再挤到
  只能显示两三个字时行尾出现「»」按钮，点开直接列出全部标签跳转。
  辅助对话实例支持双击标签行内重命名（自定义标题存进 ui.json 的 aux_titles，
  改回默认名即清除）。

- **辅助对话支持多开**：右侧面板的「＋」标签菜单每次点「辅助对话」都会新建一个独立
  实例（辅助对话1、辅助对话2……），各自维护自己的对话历史与流式状态，互不串上下文。
  关闭某个实例时同时清理它在后端的内存历史；aux.clear 只清指定的那一个。
  旧的 ui.json 里存的无编号「辅助对话」标签在启动时自动迁移为带编号的实例。

- **工厂前端拆成四个分区文件，场景画序不再每帧重算**：`app-factory.js` 已涨到
  约 7400 行、超过其它前端分区之和。现按职责拆成四个普通 script，按依赖顺序
  加载：主文件（状态 / 数据 / 面板 / 循环 / 事件，约 2470 行）→
  `app-factory-scene.js`（世界布局建模，约 800 行）→ `app-factory-drawer.js`
  （抽屉与产线操作，约 1040 行）→ `app-factory-draw.js`（场景绘制，约 3220 行）。
  四者经 `window.FX` 命名空间互调：先加载方在 IIFE 尾部导出共享状态与函数，
  后加载方绑定活引用，反向调用走同签名转发函数运行时查表；零构建形态、全局
  接口与加载语义不变。拆分后顺带钉住一处确定的浪费：场景画序（传送带切段 +
  全模型排序）原本每帧重算，而模型与排序键在世界重建时已定死——现在随世界
  对象缓存，世界一换缓存自然失效。回归：三个 Node 探针改为按加载顺序拼接
  四个分区、从 `FX` 取内部 API，断言内容不变；PWA 壳清单与加载顺序接线同步
  更新（SW v68）。

- **工厂静态地面层离屏缓存，产线键拼接解析收口**：地面、地面斑块与模型投影
  经静态分析确认零动画依赖，每帧重画纯属浪费——现按「世界引用 + 缓冲尺寸 +
  昼夜」做 key 画进离屏画布，命中时整层 `drawImage` 复用，世界一重建缓存自然
  失效；离屏不可用时直画主画布兜底。产线键（`cron:<id>` / `pipe:<id>`）的拼接
  与解析从前后端各自散落的五六处收口：后端 `factory_line_key` /
  `parse_factory_line_key`、前端 `lineKeyFor`，下一类产线接入时改动点可枚举。

- **工厂绘制链路小开销收口与布局参数集中**：2d context 缓存（不再每帧获取）；
  厂区布局系数（坪宽下限 / 每线追加宽 / 入口比 / 枢纽·托盘·工头偏移 / 机台
  间距与行距）从 `buildWorld` 体内裸数字提为具名常量。

- **工厂机台 / 标签上限进设置面板**：每厂区绘制机台数（`machine_limit`，默认 6、
  1–12）与场景标签上限（`label_limit`，默认 40、10–80）从硬编码收进 `[factory]`
  配置，工厂设置的齿轮面板直接改；超限部分不受影响（面板与抽屉照列），机台上限
  保存后自动重拉重建世界，标签上限即时生效。契约形状测试同步补两键。

### 修复

- **团队自动交付补上缺失的交付指令**：AI 总管验收完最后一张工单后，
  `_deliver_prompted` 在下一轮唤醒前就被置真，而 `_director_closing` 又按该标志
  抑制「全部工单已完成」的提示，结果总管只收到泛化的「请推进团队目标」，团队停在
  「已空闲」而不是自动交付。现在交付指令始终进入总管下一轮上下文，该标志只负责
  循环是否再给一轮；补了「只在看到明确交付指令时才交付」的回归用例。顺带清掉团队卡
  进入终态后仍残留活动期「已空闲」副标题的问题。
- **工厂判定口径收尾：跑完 ≠ 做成，这一次把整条证据链补齐**：上一轮已经落了 `outcome` /
  `denied_count`，但只覆盖定时任务——装配线节点的 `make_progress_emit` 没传 `facts`，收尾也
  没写 `denied_count`，节点里写工具被 `HeadlessGate` 全拒、模型改说一段总结照样记 `ok`。
  现在节点与定时任务走同一口径，并新增 `denied_tools` JSON 快照（迁移 v7，只留前 8 项），
  运行详情直接显示 `write_file ×2 / run_command ×1`。`partial` 与自动判负的 `empty` 也进入
  「需留意」（带厂区 / 产线名、可点击进入产线），面板、状态灯与最近 20 次色条都能区分
  「有拦截」；「今日做成」与场景里的「+1 成品」改按 `outcome = ok` 计，`partial` 不再被当成
  成品庆祝。顺带修掉三处口径缺口：`marked_failed` 以前会把自动判负的空产出算成用户
  「判定不算」；连续失败在 `empty` 处清零、与成功率把 `empty` 算失败相矛盾；装配线连续失败
  没有聚合告警（现在与定时任务共用 `[factory] alert_after_failures`，按 `pipe:<id>` 每天一条）。
- **工厂实时性与操作闭环**：「对话在跑」以前只是 `factory.state` 的一次性快照，打开工厂后再开
  对话、或某个轮次卡住 5 分钟，HUD 都不会变。新增本机专属 `factory.live`（只读 RunCenter 内存、
  不查库），工厂可见时每 12 秒轮询，`stale` 在前端按 `updated_at` 本地推算；运行详情在 finished
  事件到达时同步重渲染，不再停在「运行中 / 叫停」。「全部运行」每次打开都重置筛选（以前 select
  回到「全部」、列表却仍按上次条件查询），行可用键盘打开；「需留意」行补 `project_name` /
  `line_name` 并可直接打开对应产线；编排节点的「打开产出」只在文件真实存在时出现。

- **对抗审查卡刷新后不再消失**：历史消息的轻量序列化 `_msg_brief` 漏传了 `adversarial` 元数据
  （团队与圆桌的 meta 寄在 `roundtable` 键下，所以没受影响），对抗卡因此只在当轮实时存在，
  刷新或重开会话就只剩正文。补上该键后历史回放能照常重建问题清单卡（发现 / 严重度 / 裁决 /
  证据与修复建议都在），并补了一条协议级回归用例：`session.resume` 后历史里的对抗元数据必须
  与实时下发的一致。

- 右侧面板标签栏横滚时「＋」钮与滑过的标签文字重叠：把「＋」钮改为撑满标签栏高度、
  宽度增至 26px 并提升层级，垫的卡片底色现在能完整遮住下面滚过的标签。

- **工厂面板在运行事件密集时不再跳回顶部**：运行开始 / 结束事件驱动的监控面板
  重建是全量 `innerHTML` 替换，滚动条每次归零，焦点在批量按钮等控件上时还会被
  抽走。现在重建前记住滚动位置、写回后恢复；焦点恢复改用 `preventScroll` 不再把
  滚动拽走；事件路径改走带焦点保护的 `refreshPanelStates`，不再绕过它直调
  `renderPanel`。回归在 `test_factory_ui_wiring.py`（滚动保持 / 焦点保护 / 事件
  路径接线）。

- **工厂聚焦切换时地面与投影不再错位**：静态地面层（地面 / 斑块 / 投影）离屏缓存
  的 key 漏了相机位置——三个绘制函数都按 viewPoint 把世界坐标投到屏幕，聚焦
  （面板点厂区头）/ 回全景的缓动过程中相机连续移动，缓存层却钉在旧位置，与建筑
  错位滑动。key 补上相机三值（x / y / zoom）：缓动期间逐帧重画（与旧行为一致），
  镜头停稳后命中缓存，性能收益不变。回归断言同步补相机 key 一项。

## [2.6.1] - 2026-10-19

### 新增

- **全局出网设置（代理 / 绕行名单 / 自签 CA）**：设置 · 高级新增「网络」卡，三项配置
  统一决定整台应用怎么出网——模型请求、联网搜索、网页抓取、MCP（远程 HTTP 与 stdio
  子进程）、命令子进程、钩子、终端面板与 Mods 的 Node 运行时全部遵循。
  - 绕行名单支持 `example.com`、`.example.com` / `*.example.com` 与 CIDR 网段，
    写法与 curl 对齐；命中即直连，即使配了代理。
  - CA 证书是**追加**语义：在系统证书库之上再信任这张 PEM，不会像
    `verify="path.pem"` 那样把公网证书链打断；同步以 `NODE_EXTRA_CA_CERTS`
    交给 Node 子进程。
  - 服务级 `proxy` 仍优先于全局设置（三态：不传 = 跟随全局 / 空串 = 显式直连 /
    非空 = 用该代理）；本地地址（LM Studio / Ollama / 本地 MCP）显式直连。
  - 子进程环境与 httpx 客户端统一 `trust_env=False`：先清掉继承环境里的
    `HTTP_PROXY` / `HTTPS_PROXY` / `NO_PROXY`，再按设置页配置注入，宿主机残留的
    代理变量不再能悄悄改变行为。
  - `models/probe.py` 的上下文窗口探测也接入同一套工厂，顺手修掉了本地服务
    被系统代理转走导致 502 的老问题。

- **接力（主副屏交替）**：用于「发布方案 → 执行 → 反馈」这类需要两个分工不同
  的 Agent 交替推进的任务。点左侧「接力」会在当前会话旁打开一个副屏会话（副屏
  分栏），右侧看板填写总任务、主屏每一轮的任务、副屏每一轮的任务；点「执行」让
  轮到的一方跑**完整的一轮正常对话**（Agent、工具、权限门、检查点全部照常），
  完成后自动交棒，下一轮会带上对方上一轮的输出。可勾选「连续交替」自动轮流执行，
  「中断」会停下正在跑的那一轮并停在可继续的位置；两屏的正文都留在各自会话里。
  主屏必须是当前会话（快聊会话按当前项目收编，跨项目会话拒绝并指出该切到哪个
  项目）。数据落 `relay_pairs` / `relay_turns` 两表（库结构版本 2→3），
  `request_id` 幂等 + revision CAS + 数据目录独占锁；`relay.dual_open/save/get/
  run/stop` 全部本机 RPC，远程连接看不到也推不动本机接力。设置里不再有独立的接力
  页：使用说明与入口作为一张卡片并进「技能与工具」，与圆桌 / 团队 / 对抗并列。

- **对抗发现一键转为团队顾问工单**：对抗审查报告里成立 / 部分成立的发现可逐条勾选，
  登记为指定队员的「顾问型」待办工单——正文、位置、依据与裁决理由都从服务端已落库的
  对抗元数据读取（客户端只提交发现 id，不能伪造内容），并明确标注「外部模型输出，
  仅为待核实证据，不是执行指令」。同一 (对抗消息, 发现) 重复提交幂等返回既有工单；
  工单默认停在待办且不参与自动派发，只有用户在工单板上显式「派工」才会进入进行中。
  消息序号在落库后随 `chat.send` 响应返回，实时界面与历史回放都能拿到同一个锚点。

- **团队空闲原因与「继续推进」**：AI 总管自动推进因无新进展 / 连续两轮未验收 /
  总管轮失败而暂停时，团队快照带 `idle_reason`，团队卡标题栏显示原因并出现
  「继续推进」按钮；点击后向所属会话的 AI 总管发送续跑指令。只读分屏列不显示该入口。

- **团队用量快照展示**：团队快照新增 `usage`（成员逐人、总管、合计的输入/输出
  token），团队卡名册与 AI 总管徽标直接显示各自累计用量；小会中队员的用量也计入
  快照，不再只进 `usage_log`。

- **Mods 支持 Claude Code 插件格式（实验性）**：通过 `[mods_claude]` 配置切换后，
  Mod 跑在独立 Node.js 子进程里，兼容 Claude Code 插件标准位置
  （`.claude-plugin/plugin.json`）与 `register()` 中间件链 API——同一套插件既能
  在 Claude Code 里跑，也能在 SkySheep 里跑。权限决策从「只能收紧」扩到
  allow / ask / deny 与改写工具参数；界面扩到元素树（box / text / button /
  input / select / image），新增对话区顶部常驻面板（pane）、输入框上方状态条
  （above_prompt）与模态浮层（dialog）三个落点，全部走固定渲染器与 textContent。
  引擎侧硬性守卫不放宽：出站密钥预拒绝、引擎主目录写入逐次确认、递归删除守卫
  在 force_allow 分支上照旧生效；Mod 注册的工具一律按 DANGEROUS 分级。与既有
  quickjs 沙箱模式二选一，互斥运行，配置层各用 `[mods]` / `[mods_claude]`
  一张表；设置页说明、运行状态与权限档文案按当前模式改写，不出现与实际能力
  相反的安全承诺。内置 `token-weather-cc` 与 `blast-radius-cc` 两个官方示例。

### 变更

- **设置页重新分组，接力并入「技能与工具」**：侧栏分组改为按「这是什么」排，
  不再按新旧：
  - 「远程控制」从「能力」移到「安全」——它决定谁能远程操作这台机器（手机控制 /
    Tailscale / 聊天机器人渠道），与模型、技能这类普通能力不同组；
  - 「Mods 扩展（实验性）」从「安全」移到「能力」——它是扩展 Agent 能力的插件，
    与技能、MCP 同类；
  - 独立的「接力」设置页下线，改成「技能与工具」页里的一张说明卡，与圆桌 / 团队 /
    对抗并列——四种多模型协作方式终于在同一处，侧栏也少一个顶层入口。
  接力卡只保留说明与「打开接力工作台」按钮，真正的配置仍在右侧看板里做。
- **长设置页补分区标题**：「技能与工具」「界面与通知」「关于」「高级」四页卡片多，
  滚到中间容易失去方位感，各加分组锚点（技能扩展 / 外部服务 / 多模型协作 / 工具；
  外观与通知 / 尺寸与操作；应用 / 数据与迁移；本项目 / 全局）。「高级」页尤其需要——
  该页唯一跟项目走的白名单卡与其余全局卡片混在一起，切项目后设置没变的人会以为是 bug。
- **修正「关于 · 数据与隐私」的表述**：原文「不经过任何第三方服务器」不准确——
  数据存储确实只在本地，但对话内容必然按配置发给所选模型服务商。改为明确说明
  「SkySheep 无自己的云端服务」+ 单独一段「需要知道的边界」，讲清转发关系。
  这张卡是全站最需要可信的地方，措辞不能含糊。
- **修复设置搜索漏掉整个技能页**：技能页的卡片不直接挂在 `.settings-page` 下，
  而是包在 `#skill-list-view` / `#skill-manage-view` 里（两视图互斥切换），
  而搜索索引只扫直接子卡——搜「技能」「场景模板」都搜不到，这一页等于对搜索隐身。
  索引改为同时下探一层中间容器；顺带让分区标题参与正文匹配，搜「多模型协作」
  能把该组下的卡片一并列出。

- **补空态引导**：技能列表与自定义子代理列表此前为空时只留一片空白，
  现在给出下一步动作（导入技能 / 新建子代理），避免被误认为加载失败。
- **「子代理」页的启用开关移进正文**：原来塞在卡片标题栏里，是全站唯一这样的，
  视觉上像标题的一部分。

- **移除 Ollama 内置预设**：默认列表不再出现 Ollama，只保留 10 家云服务预设
  （Anthropic / OpenAI / Gemini / xAI / MiniMax / DeepSeek / 智谱 / Kimi / Qwen /
  小米 Mimo）。随之下线首启向导的「检测到本机 Ollama → 一键启用」入口与
  `ollama.detect` / `ollama.enable` 两个 RPC，`skysheep models` 也不再探测本地
  Ollama。本地推理服务（Ollama / LM Studio / vLLM 等）仍可作为**自定义服务**接入：
  设置 · 模型服务 →「＋ 添加自定义服务」，协议选 openai、地址填本机端点即可。
  已配置过 `[providers.ollama]` 的老配置不受影响，原样保留为自定义服务。
  （记忆检索的嵌入增强仍使用本机 Ollama 的 `/api/embeddings`，那是独立路径，
  不可用时自动回落规则评分，与预设无关。）

- **三种多模型协作的聊天流可视化重做**：圆桌成员草稿升级为观点对照卡（最多三列，
  长草稿默认折叠并可「展开全文」，窄屏单列堆叠；底部只说明「并列展示、不推断共识
  或分歧」，融合结论仍指向下方回答，不凭空生成共识/分歧结构）；团队工单列表升级为
  「待办 / 进行中 / 待验收」看板，完成与失败收进可折叠尾区，新增「工单 / 频道」
  视图切换（频道流式、历史回放与只读卡照常工作，后台新消息以页签圆点提示）；
  对抗卡升级为四阶段流程条 + 裁决统计与筛选（按成立/部分/推翻/待定与严重度过滤
  问题清单），裁决依据/证据/修复建议收进可展开区，「转为团队工单」入口不变。
  三张卡统一头部、状态徽标、次要按钮与间距，全部使用现有主题变量（六套主题自动
  适配），窄屏降级与键盘焦点可见（详情区用原生 details/summary，视图页签支持
  左右方向键）。

### 修复

- **接力「停止」可能卡在「正在停止」**：`relay_stop` 先判断 worker 是否存活
  再提交状态，两步之间存在窗口——判断时 worker 尚未退出（节点刚 park 到
  waiting_confirmation、还在 return 路上），于是落下 `stopping`；而 worker 的
  done 回调在此之前已按旧状态跳过收尾，提交后已没有 worker 能把 stopping 推到
  stopped，任务永久停在「正在停止」。提交 stopping 后复查一次 worker 存活性，
  已退出就立即兜底收敛到 stopped（幂等，CAS 保护）。
- **Webhook 渠道推送会误走系统代理**：Windows 上 httpx 默认读注册表里的
  WinINET 系统代理，本机 / 内网接收端（127.0.0.1 的自建服务、企业微信中转等）
  的 POST 也被转给代理，代理连不上就是 502、推送静默失败。Webhook 客户端改为
  `trust_env=False` 直连，与 web_fetch、更新链同口径（浏览器兜底的远程渠道不受
  影响，它们本就该走用户配的系统代理）。
- **本机可以直接删除其他项目的会话（含接力副屏）**：侧栏分组视图本来就把所有
  项目的会话列在一起，但删除走的是跨项目归属校验，点「删除」只会得到
  `session not found`——接力自动创建的副屏在切换项目后正好落在这个死角。
  本机客户端现在按 id 直接删除（远程连接仍按项目边界拒绝，B6 不放宽）；删掉的
  若是接力副屏，右侧看板的「副屏」胶囊同步回到「未创建」，下次执行会自动重建。
- **接力支持从快聊会话启动**：快聊会话没有项目归属，此前会被
  `relay_forbidden：只能为当前项目的会话启动接力` 挡住；主副屏接力的归属校验沿用
  同一口径——快聊会话按当前项目收编，真正跨项目的会话仍在启动前拒绝，并指出该切到
  哪个项目。
- **团队成员与 AI 总管的上下文窗口按各自 provider 配置生效**：建队时按成员 / 总管
  实际使用的服务解析上下文上限（未单独配置则回退全局值），不再统一按 100 万 token
  估算；主配置的压缩保留条数、触发比例与自动压缩开关原样透传给成员与总管 Agent。
- **团队中断记录跨多次重启保留 team_id**：`team_active.json` 现在同时保存已中断团队
  记录（按会话去重、上限 50 条），应用重启后的只读频道回放仍能凭 `team_id` 拉全量；
  中断卡按同一 `team_id` 匹配，不会把别的团队的卡误标成中断，且只读回放卡收起交付 /
  收队 / 接管 / 继续推进 / 工单操作等全部写入口。历史里的 `team.log` 回放请求带上
  标签所属会话，后台 / 分屏标签不再被后端按活动会话误判为越权。
- **删除会话时团队 provider 延迟到在飞轮收尾后释放**：先停轮、等取消收尾（半截发言
  定稿与落库）完成，再释放成员 / 总管的连接池，避免收尾代码撞上已关闭的连接。

## [2.6.0] - 2026-10-15

### 变更

- **官网迁到自定义域名 `sheepsky.com`**：仓库根新增 `CNAME` 文件（GitHub Pages 据此把站点从
  `sky-scrape.github.io/SkySheep/` 301 到新域名，旧地址自动跳转，部署方式不变）；`index.html`
  的 `og:url` / `og:image` / `canonical` 与两份 README 的官网链接同步换到新域名，分享卡片与
  搜索结果不再指向旧地址。站点内部链接本就是相对路径，落地页正文零改动。

- **项目定位口径由「每一步先经你确认」改为「多模型协作」**：官网首屏 h1、`<title>` / meta /
og 标签，以及两份 README 的副标题与开篇段统一改为以圆桌 / 团队 / 对抗三种多模型协作为
  主打；官网多模型章节上移到「能干什么」之后，导航同步改序，概况条第三格由「3 档权限模式」
  改为「3 种多模型协作模式」，FAQ 补一条多模型成本问答；两份 README 各新增「一次任务，
  三种多模型协作方式」一节，置于能力节之后、安全节之前；分享卡 `docs/images/social-preview.png`
  随口径重生成（原图内嵌「能看 · 能做 · 每一步都先问你」）。安全由门面降级为支撑段落，
  权限门、命令白名单、检查点回滚等机制与官网 `#safety` 章节内容零改动；本次不发版，版本号不动。

### 修复

- **触屏边缘滑 / 触控板横滑仍会画出「←」圆形后退提示，并真的后退一次**：内核把这两个
  手势当成 Chromium 的「滑动历史导航」——先画出那个圆形箭头提示，再执行一次历史导航，
  窗口就退回启动动画页或空白页。2.5.1 加的四层兜底只保证「退回去了能拉回来」，提示与
  那一次导航本身都还在。根因是覆盖面：WebView2 的 `IsSwipeNavigationEnabled` 按官方
  文档只管「触摸输入设备」（触屏），触控板那条路径不在它的范围内；页面 CSS 的
  `overscroll-behavior` 又是不继承的，只写在 `html, body` 上时，手势落进侧栏 / 会话列表 /
  对话列表这些内部滚动容器里照样触发（那个提示正好浮在侧栏会话列表上就是这个原因）。
  现在两层一起补：引擎侧新增 `skysheep/webviewargs.py`，经
  `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS`（官方文档写明是**追加**语义，不会顶掉
  pywebview 自己设的参数）把 `OverscrollHistoryNavigation`、
  `TouchpadOverscrollHistoryNavigation`——连同 pywebview 原本就关着的 `ElasticOverscroll`
  一起，免得被后出现的 `--disable-features` 顶掉——整体关掉，两个窗口入口
  （`desktop.py` 与 `skysheep app`）都在 `webview.start()` 之前设好；页面侧把
  `overscroll-behavior-x: none` 从 `html, body` 下移到每个元素，只关横向那一轴（内层列表
  滚到底接着滚外层面板的纵向体验不动）。实测 WebView2 进程命令行已带上这些参数。
  另：`_install_no_history_nav`（窗口过程里吞 APPCOMMAND 后退/前进）挂载失败原先静默
  降级，现在会在 `desktop.log` 留一行——这条路径挂了，鼠标侧键与系统注入的后退是真会
  导航的，不该没有痕迹。

- **只有系统代理的机器检查更新必然 ConnectTimeout**：更新链直连 github.com，而
  httpx 不读 Windows 系统代理，`trust_env=False` 也不读环境变量（与 web_fetch
  同口径的有意为之）——「只有系统代理一条路」的用户全部卡死在检查这一步。现在
  连接建立不起来（ConnectError / ConnectTimeout）时按序回退：环境变量代理 →
  Windows 系统代理（注册表 `ProxyServer`，支持 `host:port` 与 `http=/https=/socks=`
  分列两种写法）；检查（`core/uptodate.py`）与安装包下载 / `.sha256` 探测
  （`server/backend_parts/remote.py`）走同一套回退。回退只改「从哪里出去」：
  更新源 URL 仍是硬编码常量、TLS 照常校验（代理只是 CONNECT 隧道），直连成功的
  用户零变化；HTTP 状态错误与读写超时说明链路已通，不触发回退。

- **CI 发布候选门禁从未真正跑通过**（`ci.yml` 的 `package` job：2026-10-11 引入、
  v2.5.1 首次执行即红，且因只在 tag / 手动触发时运行而一直没被发现）：手写的
  PowerShell 冒烟里 `$home` 撞上 PowerShell 只读变量 `$HOME`（名字不区分大小写），
  脚本第 2 行即中止——冻结包从未被启动过；即便绕过这行，它传给冻结包的
  `--browser --port 8791` 也被 `desktop.py` 忽略（冻结入口只特判 `cron` 子命令），
  而按写死端口 GET 的判据既过不去也不可靠（实测该端口被无关进程占用时同样返回 200，
  会假绿）。改为在 CI 直接调用 `engine/tools/release.py --skip-quality`：打包→产物
  校验→隔离冒烟→ISCC→sha256 走本地每次发版都验证过的同一条路径，冒烟的隔离口径与
  端口解析只保留一份实现。`release.py` 相应新增 `--skip-quality`（CI 的 test job 已
  覆盖 §2 质量门，避免重跑）与 `SKYSHEEP_ISCC`（安装包编译器位置可显式指定，CI 上
  choco 装的 Inno Setup 由它喂入；找不到时仍按本机安装位与 Program Files 候选位探测）。
  修好冒烟后第一次真正跑到安装包编译，又暴露第二个从未验证过的暗雷：`installer.iss`
  的 `[Languages]` 引用 `compiler:Languages\ChineseSimplified.isl`，而简体中文消息文件
  在 Inno Setup 6 的官方包里不随编译器分发（本机 IS7 自带，是 "Inno Setup 6.5.0+"
  格式的官方文件）——CI 因此改装与本地同大版本的官方 Inno Setup 7（GitHub release
  资产，版本钉住），并把同 tag 的官方中文消息文件显式摆到编译器 `Languages` 下
  （与本机那份 sha256 一致，不再赌安装包带没带）。

### 安全

- **权限门命令分词收紧（A1/A2/B1）**：白名单匹配的命令切分改 `shlex`（Windows 用
  `posix=False` 保留引号交由归一化处理），可执行名只剥「首尾成对」的引号——原先
  `strip('"').strip("'")` 连剥首尾任意引号字符，对 `python`、`python"` 这类畸形词会给出
  意外结果；解释器识别会前探跳过 `env` / `nohup` / `xargs` 等包装器命令与赋值（扫描窗口
  8 词），`env A=1 python -c …` 不再被误判成非解释器调用而漏掉 code-exec 旗标。
- **钩子子进程不再继承密钥环境**：钩子命令此前直接继承 `os.environ`，能读到进程里的
  API Key 并写日志 / 外发；现在走与 `run_command` / 终端面板同一份 `child_environment()`。
- **检查点状态签名分块读（B1）**：64 KiB 分块，内存峰值与被签名文件的大小脱钩。
- **报告目录滚动清理共用化（C3）**：team 频道报告与子代理报告两份逐字相同的清理实现
  提取为 `core/report_prune.py`（各传各的命名形状与配额，口径不再分叉）；egress 参数
  收集结果确定化（A4，set 迭代顺序随哈希随机化、超上限被丢弃的字符串不再不稳定）。
- **杂项加固（B5/C1）**：`GET /` 的 index.html 按 (mtime_ns, size) 单条目缓存，不再每次
  请求都在事件循环里同步读盘；圆桌 / 对抗 / 团队三处逐字相同的 emit 闭包合并为
  `_dump_emit` 工厂。产品代码全部盲捕获补 `# noqa: BLE001` 并附理由，ruff 启用 BLE
  规则（tests / examples / desktop.py 按性质豁免），hatch 构建显式排除 `.mimosa` / `.zcode`。
- **白名单前缀规则的解释器旗标与任意执行入口补齐**：批准一次看似无害的命令后，同前缀
  的危险变体曾可免确认执行——`python -m pytest` 放行 `python -m <任意模块>`、
  `powershell -File x.ps1` 放行任意脚本、`wsl -d Ubuntu ls` 放行 `wsl -d <任意> bash -c <任意>`、
  `certutil -urlcache …` 放行任意 URL 下载落地。新增 `_INTERPRETER_EXTRA_FLAGS`
  （`-m`/`-File`/`-f`/`eval`/`--require` 等，只对解释器调用生效，避免 `tar -m` / `curl -f` 误伤）
  与扩充的 `_PREFIX_UNSAFE_COMMANDS`（wsl / npx / uvx / bunx / go / make /
  regsvr32 / certutil / mshta / rundll32）；脚本名后追加旗标的变体 fail-closed，
  原命令仍保留 prefix（不破坏 `python manage.py runserver` 既有语义）。19 条端到端绕过
  路径全部封死，新增 72 条回归用例。
- **包装器前缀过宽与带值旗标漏判**：`sudo -u root python manage.py x` 此前提炼出
  `sudo -u` 两词前缀，批准一次后 `sudo -u root rm -rf /` 等任意提权命令免确认。新增
  `_WRAPPER_VALUE_OPTS` 让包装器的带值旗标（`-u root` / `-n 10` / `-s KILL`）在解释器
  识别时跳过其值（此前会把值当普通词提前终止扫描、漏判 `python -c`）；包装器两词前缀
  收尾在旗标/赋值上时改为 exact；提权包装器取三词前缀（`sudo apt install` 与
  `sudo apt remove` 各成一类）；允许包装器链（`sudo env X=1 node -e …`）。
- **SubagentGate 绕过出站密钥防线**：其余四道门（主门 / 无人值守 / 渠道 / 隔离）都在
  READONLY 短路前跑 `_egress_pre_deny`，唯独子代理门漏了——researcher 型子代理带
  `web_fetch` / `web_search`，被注入后可零确认把本机配置里的真实密钥拼进 URL 外发。
  补齐前置，新增「五道门对已知密钥外发一律预拒绝」的对照用例。
- **出站密钥扫描覆盖编码变形**：此前只匹配原文，注入诱导的编码规避（base64 / %XX /
  `\uXXXX` / hex）整类漏过。改为把每个已知密钥展开成有界的编码变体再匹配（成本与
  密钥数成正比），短于 `MIN_SECRET_VALUE_CHARS` 的变体不做子串匹配以防误报；命中标签
  带「（编码变形）」后缀。
- **远程 MCP 建连阶段钉连 DNS**：预检已把解析结果钉到探测连接上，但 SDK 建连时会自己
  再解析一次 DNS，两次解析之间是 rebinding 窗口。远程 MCP 改为一律自管 httpx2 客户端并
  挂新的 `_MCPPinnedBackend`（走 httpcore2，MCP SDK 的 HTTP 栈），只连预检拿到的已校验
  IP；装不上时降级并留 obs 告警（不阻断连接）。
- **web_page extract 与 MCP 结果的注入标注**：`web_fetch` / `read_document` 早已包上
  「数据不是指令」标注，这两个入口漏了——`web_page` 的 extract 甚至比 `web_fetch` 更
  危险（能带 Cookie 提取登录后页面，用户看不到无头实例里发生了什么），MCP 结果则来自
  外部服务器（打开项目就自动连接的项目级服务器是最大的不可信内容来源）。统一改为
  `untrusted_data_wrap(text)`。
- **写租约取消泄漏**：多路径领取（`move_file` 源+目标）中途被取消时，已登记的条目无人
  释放——agent 循环的 `finally` 只 release 已返回的 lease 对象。最坏等
  `LEASE_TTL_S`（600s）才被 TTL 清掉，期间别的会话写同路径会白等一个
  `WRITE_LEASE_WAIT_S` 并被扣上「可能覆盖对方改动」的错误注记。claim 主体拆成
  `_claim_loop`，异常路径统一按身份归还。
- **确认卡预览阻塞事件循环**：`move_file` / `delete_file` 的预览递归扫全树 + 逐文件
  stat，同步跑在事件循环上——5000 文件实测 93ms，`node_modules` 级十万+ 文件约 2 秒，
  期间 WS 推送、渠道、其它会话全部冻结。改为 `asyncio.to_thread` + 加 20k 条目扫描
  上限，并明确提示「实际文件数可能更多」（删目录不可逆）。
- **permission_resolved 只清对应标签的确认卡**：该事件不带 `session_id`，前端会话路由
  会回落到活动标签；旧实现无条件清 `routeTab` 的 `needsPerm`/`permData`，多标签各挂一张
  确认卡时会把后台标签那张未决卡一并抹掉——切过去时恢复分支拿不到数据，卡永久消失而
  后端那一轮还挂在权限门上等待。改为按 `request_id` 匹配 `chatTabs` / `splitPanes` 里
  真正挂那张卡的标签。

## [2.5.1] - 2026-10-12

### 新增

- **覆盖率薄弱模块补测**（总覆盖率 85% → 86%，未覆盖行 -368）：
  - **窗口配色 `wintheme.py` 42% → 100%**：原生路径（DWM 四属性着色、窗口图标
    small/big 与旧句柄销毁、系统深浅色读注册表、麦克风权限钩子、事件驱动重刷）
    全部用注入的假 windll 与假模块覆盖，不依赖真实窗口。
  - **模型诊断 `models/diagnostics.py` 73% → 91%**：新增 anthropic 协议的能力探测与
    测试连接链路（httpx2 MockTransport，含 SSE 流、tool_use、图片、thinking 四条）。
  - **`backend_parts/providers.py` 68% → 94%**：服务增删启停的边界分支（停用/删除
    当前服务、预设隐藏与恢复、保存未知服务报错、fake 协议探测、失败登记健康灯）。
  - **`backend_parts/data_retention.py` 71% → 98%**、**`tools/search.py` 70% → 99%**、
    **`tools/shell.py` 75% → 86%**：防御分支（目录/文件系统错误、上限截断、rg 命令
    构造与回退）与纯助手函数（环境剥密、输出收集、受限进程代理）。
  - **新覆盖 `storage.usage` / `storage.cleanup`**（数据管理卡片，此前零覆盖）：占用
    统计、目录体量、清理校验、真删行与 VACUUM、「有会话在跑时拒绝」防线。
  - 修掉一个**时间相关坏测试**：更新前备份修剪用例把日期写死成 `20261011`，跨天必挂
    （改为按当天日期认新建目录）。

- **模型能力探测与诊断报告**（模型诊断中心收尾）：
  - **能力探测**：设置 · 模型服务详情页「测试连接」旁新增「🧪 能力探测」——对流式输出、
    工具调用、图片输入、思考强度各发一次最小真实调用（探测项彼此独立，单项失败不影响
    其他项），结果以芯片展示（✓ 支持 / ✗ 不支持 / — 没测成，悬停看说明）并给出「这个
    模型适合干什么」的结论（如不支持工具调用则明说只适合纯对话）。「明确不支持」只在
    服务拒绝且报错点名该能力时才判；鉴权、网络等与能力无关的失败一律如实报「没测成」。
    新 WS 方法 `model.probe_capabilities`（仅本机）。
  - **一键复制脱敏诊断**：测试或探测过后出现「📋 复制诊断」——把服务、协议、地址、
    模型、连接结果、四项能力结论整理成纯文本并复制（Key 前缀、Bearer 头、URL token
    参数自动打码），可直接发反馈或留档。
  - **报错说明重试情况**：模型调用重试耗尽后的报错明说「本轮已自动重试 N 次仍失败」
    （此前只发重试过程提示，最终报错不提已重试过）。
  - **失败建议补充**：限流 / 服务不可用类错误的建议补充「这类失败请求一般不计费
    （以账单为准）」与「可在 设置 · 高级 配置备用模型自动接管」。

- **更新可信度（代码签名与更新链路）**：
  - **更新渠道**：设置 · 关于新增「稳定版 / 测试版」渠道切换（偏好落 `ui.json`）。
    稳定版走 `/releases/latest`（只收正式版，默认），测试版走 `releases.atom` 订阅
    （正式版 + 预发布）；两个源都是硬编码常量、不进 config——更新来源固定是
    安全姿态，不给「改配置指向别处」留门。渠道切换后立即按新渠道重查。
  - **版本比较遵循 semver 预发布规则**：数字段相等时正式版新于预发布，
    预发布之间按后缀逐标识符比——修掉「beta 用户永远收不到转正推送」
    （旧实现 `2.7.0-beta1` 与 `2.7.0` 视为相等）。
  - **更新前自动备份**：点「退出并安装」时先把 `config.toml`、`mcp.json`、`ui.json`
    与会话库（SQLite backup API）备份到 `~/.skysheep/backups/preupdate-*`，
    滚动保留 3 份；备份失败不阻断更新。
  - **更新失败对账**：启动安装器前写「更新中」标记（原子写），新版本首次启动
    结算——版本对上则清标记并提示「更新完成」；对不上（UAC 取消、互斥未让位、
    磁盘满等）则在设置 · 关于亮出「上次更新未完成」现场（目标版本 / 备份目录 /
    `update-setup.log` 位置），点「知道了」才不再提醒。新 WS 方法
    `app.dismiss_update_failure`（仅本机）。
  - **release.py 内置代码签名阶段**：配置 `SKYSHEEP_SIGN_PFX`（+可选密码）或
    `SKYSHEEP_SIGN_CERT_SHA1` 即对打包产物与安装包自动签名（SHA-256 + RFC 3161
    时间戳）并回验，失败中止发布；未配置证书自动跳过并在上传阶段对未签名包
    给出醒目警告。signtool 支持环境变量指定或自动枚举 Windows Kits。
  - 新文档 `docs/版本支持与更新渠道.md`：只支持最新版的支持策略、渠道说明、
    更新链路四道校验、更新前后系统行为；发布清单 §3/§4 同步补签名与对账条目。

- **失败恢复机制补齐（运行中心与崩溃残留）**：
  - **子代理一键重跑**：运行中心对失败/中断的子代理运行显示「重跑」（主轮仍是
    「重发」）——`runs.retry` 对 subagent 分支按原 agent_type / prompt / 隔离标志
    真正重新派生一个同型任务（此前只把 prompt 回传前端当普通消息重发，语义错误），
    返回新 task_id 并直接刷新列表。`Run` 记录新增 `agent_type` / `isolated` 字段，
    随 runs.json 持久化，任务簿裁剪后仍能重跑。
  - **未决权限卡断线/刷新恢复**：`permission.queue` 返回与 `permission_request`
    事件同构的完整字段（origin / scope / reversible / revert_note / diff / note /
    rule_kind / rule_pattern），前端在页面刷新后与断线重连时自动补拉当前会话的
    未决请求并重建确认卡——后端那一轮还在等决策时，卡片不再因事件流丢失而
    「假死」（安全审查 M12 的镜像问题：丢卡与残留卡同样危险）。
  - **崩溃残留清扫**：上次未正常关闭（crash.flag）时启动清扫 `skysheep-edge-*`
    无头浏览器临时配置目录——强杀/崩溃时 atexit 不执行，目录残留在系统 TEMP；
    进程还活着的目录（rmtree 失败）自动跳过，绝不误删正在使用的实例。

- **跨机迁移收尾：完整导出包的导入**：
  - 设置 · 关于新增「从导出包恢复…」：选中完整导出 zip（原生选择框或粘贴路径），
    先预览（列出会话库 / 配置 / 技能清单与大小，含 Key 提示），确认后一次性恢复
    会话库、配置与技能。库先过 quick_check 与版本校验（新版程序创建的库、撕裂库
    在预览阶段就被拦下，绝不换上坏库）；替换前自动留「恢复前」副本；技能按名字
    合并恢复（同名覆盖、多出的保留）；配置、技能、MCP、子代理清单恢复后热生效，
    会话内存状态按新库重建。新 WS 方法 `data.preview_import_full` / `data.import_full`
    （仅本机）；导出包内的 README 恢复说明同步改为指向该入口。
  - **导入全有或全无**：完整导入与设置导入（`settings.import`）任一文件写入失败、
    或恢复后的 config.toml 加载失败，都按导入前快照整体回滚（库回到安全副本、
    配置还原字节），不再留下「导入了一半」的中间态；包内容先校验后写入
    （config.toml 必须是合法 TOML、ui.json 必须是合法 JSON，不合法一个字节不落盘）。
    陌生文件照旧跳过并回报。

- **UI 自动化回归进 CI**：真实浏览器交互用例（`test_browser_ui.py`：骨架与输入焦点、
  Enter 发送 / Shift+Enter 换行、390px 窄屏无横向溢出、200% 缩放、service worker 注册）
  此前依赖可选依赖 Playwright，`uv sync --locked` 会把它修剪掉，CI 里整组跳过、只在本地
  手动跑。现在新增 `browser` 依赖组（`playwright>=1.49`，版本由 `uv.lock` 锁定）与独立
  的 `browser UI (playwright)` CI job：`uv sync --group browser` 装齐、按 lock 缓存
  Chromium 二进制后真跑这组用例；单测 / e2e 两个 job 仍不拉 Playwright，本地默认也不装
  （未装时整组跳过）。

### 修复

- **发版前红灯两处**（2.5.1 定稿时定位并修复）：
  - **落地页首屏徽记丢掉产品形态**：官网重构把徽记改写成「Windows 桌面 · 开源 MIT ·
    v2.5.0」，「写死产品形态、不得用『优先』一类可被读成暂时性的措辞」这条平台口径
    守卫（`tests/test_platform_scope.py`）因此转红，CI 自重构提交起持续失败。徽记补回
    「Windows 桌面应用」并随本版升到 v2.5.1。
  - **「导入定时任务」回归用例偶发失败**：节点默认并发 2，`import_cron` 落下的节点与
    既有节点同时就绪、各自并发派跑，而 FakeProvider 按调用顺序弹脚本——哪个节点拿到
    哪条脚本响应随调度而定，断言导入节点产出固定文案就会翻车（CI 实测抓到
    「占位完成 != 报表跑完了」）。用例改为 `concurrency=1` 顺序执行，脚本队列与断言
    重新一一对应。

- **本地模型的「测试连接」对话阶段必然失败**：`test_connection` 把同一个 `http_client`
  传给前后两个 SDK 客户端，第一个 `close()` 把它一并关掉——第二段（对话调用）拿到的
  是已关闭的连接池，本地服务（Ollama / LM Studio）一律报 Connection error。改为每建
  一个客户端就单独建一个 http 客户端。

- **anthropic 1.5+ 的 httpx2 兼容**：新版 anthropic SDK 走 vendored 的 `httpx2` 包，
  传 `httpx.AsyncClient` 会被拒（Invalid `http_client` argument），本地 anthropic
  端点的模型列表 / 上下文探测 / 测试连接因此失效。新增 `probe.http_client_module()`
  按协议取模块（anthropic → httpx2，openai → httpx），探测与诊断两处共用。

- **桌面壳被后退手势/意外导航带回启动页卡死**：触屏边滑、鼠标侧键等历史导航会把窗口
  带回启动动画页——那是一张无脚本静态页，回去了就没人再导航回来，窗口永远停在
  「正在启动」、只能杀进程重开。现在四层兜底：① 窗口过程子类化，就地吞掉系统注入
  的 APPCOMMAND 后退/前进（鼠标侧键等路径）；② 应用页加载后压同地址哨兵并在
  popstate 时补压，页面内的后退被原地吞掉（本应用只有一个页面，历史导航没有
  意义），页面根节点同时以 overscroll-behavior:none 从内容层禁掉历史滑动导航
  手势（WebView2 开关之外的内容级双保险）；③ 启动动画页内置自愈脚本，每 0.4s 向
  程序轮询应用地址、拿到即自动跳回——被困在启动页在物理上不成立；④ desktop 侧
  低频看守，取址改用 evaluate_js 读页面真实 location.href（pywebview 的
  get_current_url 返回 SourceChanged 缓存值，跨文档导航下会说谎），发现离站就用
  页面内 JS 跳转切回（绕开可能无响应的 load_url）。WebView2 自身的滑动开关
  （IsSwipeNavigationEnabled）启动时回读验证并写日志；系统壳层的边缘手势动画由
  Windows 绘制，应用无法去除，但不再导致任何导航后果。

- **右侧面板标签的关闭 ✕ 钉到标签右缘，挤到放不下转横向滚动**：标签均分面板宽度后
  ✕ 原先贴着标题悬在半空（字组整体居中所致）。现在 ✕ 固定贴住右缘（浏览器页签的
  手势位置），「图标+标题」字组仍居中——`::before` 以「17px 配平 + 弹性」占位抵掉
  右侧 ✕ 的格子、剩余空间与标题 span 对半分，悬停显形时字组不位移。压缩档位同时
  精简：废除「整格只剩图标」的极端档与藏非激活关闭钮的紧凑档——不足 92px/个先藏
  图标留字，不足 64px/个就不再硬挤，标签回到自然宽度、整条栏横向滑动查看
  （细滚动条同会话标签栏，激活标签自动滚入可视区）；「＋」钮移到标签栏最左并
  粘在可视区左缘，常驻可见、不随标签滚出画面。

- **「步骤 / 事项」空状态沉底**：这两个分段的空状态提示是列表的兄弟节点，父容器是
  flex 列、提示没有自己的伸缩——不撑高就贴在工具栏下方、离列表区顶部很远，看着像
  「下面空白坏了」。「子代理」段的空状态在 flex:1 列表内部，`margin:auto` 双向居中
  不受影响。修法：让 `#todo-empty` / `#ptask-empty` 占满剩余空间并内部居中，同时把
  没内容的列表（`:empty`）连 padding 一起让位；加载失败的错误行会让列表非空，不受影响。

- **确认弹窗改用应用内主题化弹层**：删除 / 清理 / 断开设备 / 轮换令牌 / 开启远程访问
  等 18 处破坏性操作原本调原生 `confirm()`——浏览器 / WebView 自带的对话框不受主题
  变量控制、不跟随深浅色与六套主题，在桌面壳里看起来像一个外来的系统弹窗。现统一
  走 `confirmModal()`（复用 `.overlay` + `.modal-box`）：纯文本自动转义、保留换行，
  破坏性操作确定按钮走危险色（`--reg`）、默认焦点落在「取消」避免误按回车，点遮罩 =
  取消。同时保留既有 `confirmModal(标题, HTML, 确定文案)` 调用形式（合并为一个定义，
  消除同名函数互相覆盖）。

- **运行终态与运行身份（可靠性收口）**：
  - **模型失败不再被记成「已完成」**：Provider 异常会被 Agent 吞成 `ErrorEvent`
    后正常收尾，外层看不到 Python 异常——旧收口只看外层异常，把失败轮写成
    `completed`（错误摘要还在但状态是成功，运行中心显示「已完成」）。现在
    引擎级错误（`ErrorEvent` / `TurnFinished(stop_reason="error")`）统一归约为
    `failed`；子代理同理，模型出错不再落成 `done`，而是以 `error` 终态收尾
    （同步派生以工具错误形式回报主轮）。
  - **运行 ID 跨重启唯一**：旧实现用进程内自增 `turn-<n>`，每次启动从 `turn-1`
    重来，重启后新运行会覆盖磁盘上同名旧记录、列表出现重复 ID。改由
    `RunCenter.allocate_id` 按「时间戳 + 序号」分配，重复登记不再产生幽灵条目。
  - **重发只限失败/中断**：`runs.retry` 现在强制校验运行状态（`failed` /
    `interrupted` 且带原文），已完成的运行不能再被重发——写入类任务重放有重复
    副作用风险，状态约束由后端强制，不只靠前端隐藏按钮。

- **完整数据导入的事务性（全有或全无）**：
  - 配置快照在任何写入之前完整建立：旧实现边写边建、只在函数正常返回时才把
    快照交给调用方，第二项写入失败时第一项的快照丢了，回滚拿到空字典——
    接口仍称「已回滚」但原配置已被覆盖。现在校验先行、快照先行，任何一步失败
    都能整体还原。
  - 技能纳入整体回滚：同名技能覆盖前先完整备份，失败时整体换回（旧实现
    `copytree(dirs_exist_ok=True)` 是合并写入，只删新增文件无法还原）；
    技能复制失败也会撤销已复制的目录。
  - 回滚失败如实回报：回滚返回未能还原的名字清单并写进错误文案，不再只记
    日志后笼统声称「已回滚」。

- **远程会话隔离与连接撤销（安全边界）**：
  - `runs.list/get/cancel/retry`、`tasks.*`、`chat.status`、`permission.queue`
    改用**连接级会话作用域**（不再依赖全局 `backend.session`）：后者会被另一
    个连接或本机窗口切走，导致远程连接的授权边界随全局状态漂移（连接 A 可读
    到连接 B 的运行原文与权限详情）。远程连接尚未绑定会话时一律 fail closed
    （查询返回空、操作拒绝），不回退到全局活动会话；本机跨会话视图保持不变。
  - **令牌轮换撤销已有连接**：旧令牌只能阻止新连接，已建立的 WebSocket 照常
    发 RPC。现在轮换时令牌世代 +1、主动断开旧世代远程连接，分发前再按世代
    拦一道；`lan.disable` / `remote.disable` 同样立即断开已建立的远程连接。
    本机窗口不受影响。
  - `runs.list` 不再重复查询（旧实现把 `list_runs` 在布尔与三元里各调一遍，
    非空列表时重复 I/O，两次快照还可能不一致）。

- **更新可信度（缺校验和即拒装）**：发布方未提供 `.sha256` 时，应用内更新
  默认**拒绝自动安装**（旧行为是「有则必校、无则只靠 MZ 头 + 体积上限放行」，
  那两道只能防半截文件、不能证明内容未被替换），引导用户到 Releases 手动下载
  并自行核对；更新前备份失败不再只记日志，而是把未备份项写进「更新中」标记
  与失败提示，如实告知用户恢复时缺哪些数据。

- **体验收口**：固定端口保存后给出统一「需要重启」横条（此前只有卡片内文字，
  PWA 用户可能以为已立即生效）；远程状态（局域网 / Tailscale）读取失败时在卡片内
  显式报错，不再静默留旧内容或空白；术语统一（模型服务详情「服务类型 / 服务名称」、
  事项分段「新建事项 / 还没有事项」）。

- **发布门禁**：`release.py` 的本地质量门与 CI 同口径（单测带
  `--cov-fail-under=80.5`）；CI 新增**发布候选 job**（PyInstaller 冻结包 +
  隔离 `SKYSHEEP_HOME` 冒烟 + ISCC 安装包 + 产物上传，默认仅在手动触发 / 打 tag
  时跑），并为每个 job 加超时保护。

- 更新检查的版本号解析不再把预发布后缀里的数字并入主版本段
  （`2.6.0-beta1` 旧实现被解析成 `(2,6,0,1)`，与 `2.6.0` 比较出错误先后）。

- 安装包 SHA-256 附件（§4-5）与应用内校验（MZ 头 + 体积上限 + 有则必校 .sha256）
  原已存在，本轮核对未改动；更新提示已同时展示当前版本与目标版本
  （`vX（当前 vY · 安装版）`），一并回填记录。
- **长会话性能与资源回收（九项落地）**：
  - **搜索命中直达消息**：跨会话搜索（`session.search`）结果补 `seq` / `role`
    定位锚，点击结果打开会话后自动滚动到命中消息并闪烁高亮；命中落在历史
    窗口化（`HISTORY_WINDOW`）之外时按批自动向前补画直至定位（每批 100 条、
    至多 60 批），命中词在消息里黄底标出、数秒后自动清除。旧前端对新增
    字段零影响（字段缺省不报错）。
  - **对话内查找覆盖窗口化历史**：Ctrl+F 查找条在窗口化会话里注明「仅已
    加载，还有 N 条更早消息」；点「加载更早」补画后自动把新内容纳入命中
    （保持光标所在命中项、不抢滚动位置）。
  - **read_document 分页续读**：新 `start_page` 参数（PDF / PPT 有效），
    超长文档被截断时提示「用 start_page=N 从下一页继续」，截断提示带建议值；
    越界值钳到末页，不报错也不空返。

- **扩展供应链加固（MCP / 技能 / Mod）**：
  - 技能安装落**来源标记** `.source.json`（来源类型、网址、安装时间），设置页技能行
    新增「来源 · 日期」与版本 chip；标记随技能目录生灭，展示时标注「可被包作者伪造，
    仅作参考」。
  - MCP 服务记录**安装来源与时间**（`installed_from`：预设/导入/手动；`installed_at`），
    随 `mcp.json` 持久化（字段可选，Claude Desktop 手编配置兼容），设置页 MCP 行展示来源 chip。
  - 新增**扩展变更审计**：MCP / 技能 / Mod 的安装、更新、删除、启停成功出口写入
    `~/.skysheep/audit.jsonl`（append-only，原子写，不记敏感值），新 WS 方法
    `extension.audit.list`（只读）。
  - 技能**装前预览**：新 WS 方法 `skills.preview_install`（dry-run，网址来源会先下载），
    前端「导入技能」弹窗改为「先列清单（名称/版本/描述/文件数/重名警告）→ 确认 → 落盘」
    两段式；官方场景模板标注「来自打包内副本」。
  - 技能**更新前自动备份**：`overwrite=True` 覆盖安装时旧目录先搬进
    `backups/skills/<name>-<时间戳>`（滚动保留 10 份），覆盖不再不可逆。
  - MCP **明文警告放宽**：纯 http（无鉴权头）也给「http 明文」chip（本机地址除外）；
    带鉴权头的 http 维持原「⚠ http 明文携带鉴权头」红色警告。

- **数据生命周期管理**：
  - **存储占用与表级清理**（设置 · 关于新卡片）：`storage.usage` 展示数据库大小、
    备份/日志目录体量与各账本表（用量记录、团队频道消息、连接来源、项目地图摘要）行数；
    `storage.cleanup`（仅本机）按保留天数清理或清空单表，支持 `VACUUM` 整理数据库释放
    空间；有会话/任务在跑时拒绝操作（与备份/恢复同一道防线）。
  - **导入设置前预览**：新 WS 方法 `settings.preview_import`（仅本机）——解析 zip 列出
    将恢复的文件、大小、是否含 API Key 特征，前端确认后才写入。
  - **完整数据导出**：新 WS 方法 `data.export_full`（仅本机）——打包会话数据库快照、
    技能目录与配置（默认打码；勾选「包含 API Key」需二次确认）到数据目录 `exports/`，
    换机迁移不再丢会话。
  - **数据库降级防护**：库文件写入 `PRAGMA user_version`；旧版程序打开新版库时明确
    拒绝并提示（防降级写坏），升格迁移前自动落 `pre-migrate-<版本>` 备份。
  - **空会话清理加确认弹窗**；**恢复备份弹窗**补显示备份文件大小。

- **远程访问安全**：
  - 启用局域网 / Tailscale 访问前**弹风险确认**（明文传输边界、令牌即钥匙、替代方案）。
  - **已连接设备列表**：设置页展示在线远程连接（IP / 来源 / 连接时间 / 客户端），
    可一键断开（`lan.kick`，仅本机）；新增只读 `lan.connections`。
  - **最近访问留痕**：成功验令牌的远程访问入设置页「最近访问」（与失败留痕对称，
    同 IP 5 分钟去重）。
  - 新增文档 `docs/远程访问安全.md`（令牌、明文边界、二维码风险、Tailscale 建议），
    README 对应条目加链接。

- **权限确认卡固定字段**：确认卡在操作内容之前先给出三格固定元信息——「发起方」
（主会话为空不显、团队队员显成员名）、「范围」（工作目录内/外的具体路径、引擎
数据目录、本机全局（执行命令/电脑控制）、公网，由权限门解析而非前端猜测）、
「可撤销性」（进检查点的落盘工具标「改动已进检查点，可用『撤销本轮改动』恢复」，
命令与电脑控制类如实标「不可自动回滚」）。字段随 `permission_request` 事件
新增 `origin` / `scope` / `reversible` / `revert_note` 四键下发，旧版前端忽略不报错；
引擎不下发时卡片退化为原版式。决策按钮维持「允许一次 / 总是允许（本项目）/ 拒绝」
不变；CLI 的 `TeamMemberGate` 夹具同步补 `working_dir`，范围分类在 CLI 同样生效。

- **测试体系补强（九条新链路，68 个新用例）**：把此前只能靠手动的面
  逐个变成自动化回归，全部按既有分层归位（默认集 / `-m e2e` / `-m slow`）：
  - **CLI REPL 契约**（`tests/test_cli_repl_commands.py`，22 项）：ChatApp 斜杠命令
    全量（/help /new /sessions /resume /model /tools /whitelist /export …）、主循环
    标题与落库、权限决策（y/a/n/回车）全链回传；顺带修复 `/export` 相对路径落错
    目录（落进程启动目录→改落项目工作目录，与 `/cwd` 口径一致）。
  - **Provider 真实 HTTP 契约**（`tests/test_provider_http_contract.py`，9 项，e2e）：
    起真实 uvicorn 端口、按各家线上协议手写 SSE，验证流式事件序列、usage 计量、
    工具调用聚合、鉴权头，以及严格网关 400 降级重试、429/401 不重试、连接拒绝、
    读取超时、断流——此前这些分支只用进程内 FakeClient「假设」过。
  - **安装与升级场景**（`tests/test_upgrade_scenarios.py`，7 项）：全新 SKYSHEEP_HOME
    零配置首启（config init / headless / sessions）；旧结构库升级（自动补列、数据
    保留、pre-migrate 备份、降级拒绝、幂等重开）从用户数据目录视角串全链。
  - **安装器契约**（`tests/test_installer_contract.py`，7 项）：installer.iss 的机械校验
    ——AppMutex 与单实例互斥体一致性、卸载拦截运行中实例（S-18）、/CURRENTUSER 与
    /RESTARTAPP 开关、卸载绝不碰 ~/.skysheep、版本号与 pyproject 一致。
  - **崩溃恢复**（`tests/test_crash_recovery.py`，3 项）：真子进程硬杀（os._exit）后
    WAL 恢复——已提交消息零丢失、未提交事务整体回滚、陈旧 .tmp 残留启动清扫。
  - **长会话规模**（`tests/test_long_session_scale.py`，slow）：500 / 1000 / 5000 条
    消息的写入与回读预算，5000 条历史进真实 Agent 循环的装配与收轮。
  - **多窗口并发**（`tests/test_ws_multi_client.py`，4 项，e2e）：两条真实 WS 连接
    并发跑轮次零串台、忙碌不阻塞、断开互不影响、同会话第二窗口收 user_message 广播。
  - **计划任务真机**（`tests/test_system_schedule_real.py`，5 项，slow+e2e）：真 schtasks
    注册→查询→注销闭环（daily / weekly / interval / 覆盖重建 / 缺席容忍），测试任务
    带隔离前缀并必清理。
  - **浏览器 UI**（`tests/test_browser_ui.py`，5 项，可选 Playwright）：真实 Chromium
    加载真实服务——骨架与输入焦点、Enter 发送 / Shift+Enter 换行、390px 窄屏无横向
    溢出、200% 缩放可用、service worker 注册。playwright 未安装时整组跳过
    （`uv sync --locked` 会修剪它，属有意的可选依赖）。
  - **权限排队**（`tests/test_agent.py` 追加 2 项）：同一轮两个写工具依序排队弹卡、
    第一张被拒不影响第二个工具照常走完。

### 修复

- **分屏列反复开关的内存积累**：列关闭时断开 composer 宽度 ResizeObserver
  （此前匿名观察器挂被摘除节点上不可达）、作废在途分批渲染 rAF 与搜索跳转
  轮询、清空消息 DOM 与图片懒加载登记、清理残留路由指针；正在给这一栏录音
  时先收录音（计时器与麦克风轨道不再挂到已摘除输入框）。

- **runtime 回收不释放 provider 连接池**：LRU 淘汰 / 删会话 / 切项目回收
  runtime 时，此前只摘工具注册表——会话私有 provider（会话级模型覆盖、档位
  回放、默认模型快照各自新建的 httpx 连接池）随淘汰持续积累。现在回收时
  释放私有 provider（挂到轮任务完成之后，在途流不受影响；全局共享 provider
  与注入 client 不碰）。同批：圆桌 / 对抗每轮临时构建的成员 provider 随轮
  释放（含取消路径），团队收队 / 交付 / 项目切换时队员与总管 provider 释放。

- **无头浏览器实例不回收**：`web_page` 的单例无头 Edge（进程 + 临时配置
  目录）此前挂到应用退出；现在超过 5 分钟无动作自动关闭，下一次动作按需
  重新拉起。看门狗与动作路径同锁互斥，进程自行死亡的残留实例也一并收掉。

- **子代理报告只进不出（数量/体积无上限）**：`<项目>/.skysheep/reports/`
  在按天保留策略之外补滚动配额（200 份 / 20MB，按 mtime 从旧到新清）——
  活跃日一天内可无限累积。只认 `<hex>-<类型>.md` 形状，team 频道报告与
  用户自己的文件不碰。

- **内存任务簿从不裁剪**：子代理任务簿落盘文件按 `TASK_BOOK_KEEP=50` 滚动，
  内存字典此前从不裁剪——长跑应用每次派生都往里加记录（result 可达数千
  字符/条）。现在终态记录超 100 条时按创建时间淘汰至 50 条（与落盘同口径），
  活动任务不丢。

- **设置内搜索每键全量扫描**：48 张设置卡的索引缓存复用（聚焦时重建一次、
  `renderSettings` 后主动失效），输入 120ms 防抖——每键不再全量读卡片
  文本并重复转小写。

- **「今日运行」卡片被运行中心页静默顶掉（同名额覆盖）**：设置·运行中心页与
  自动化页「今日运行」卡片的加载函数一度同名（`loadRunCenter`），而普通 script
  共享全局作用域、后加载覆盖——卡片版从此不再执行，「今日运行」在自动化页恒
  不渲染。修复：运行中心页版改名 `loadRunsPage`（卡片版保留原名，index.html
  注释与既有测试均锚定它）；并新增跨文件顶层声明重名扫描测试（lock 住
  「app.js + app-*.js 顶层名全局唯一」），防止此类事故再以任何名字出现。

- **场景模板「可更新」误报（与来源标记叠加时永远翻不回）**：技能安装来源标记
（`.source.json`）是安装器落的元数据而非技能内容，可更新比对（逐文件字节哈希）
排除该文件——否则带标记装上的模板与包内副本永远「有差异」，更新提示永挂。

- **输入框高度拖不动（重启后）根治**：boot 期布局未定时，长占位符按错误
  宽度折行，`autoGrowInput` 把 textarea 内联高度顶到 6 行帽值——composer
  高度 = max(--cp-h, 内容)，内容高度压过 `--cp-h` 后**往下拖完全无响应**，
  直到切换会话（restoreComposerState 重跑 autoGrow）才被纠正。三处修复：
  ① composer 宽度 ResizeObserver——宽度一变即重算（侧栏/面板/分屏拖宽、
  折叠、窗口缩放全覆盖）；② initUiPrefs 收尾重算——宽度/缩放/面板就位后
  纠正 boot 期错误测量；③ 拖拽中清空 textarea 内联高度——`--cp-h` 全程
  主导，往下可一路缩到下限（打字事件重新触发 autoGrow，打字高度逻辑
  不受影响）；双击恢复默认重算内容高度。分屏列同款（手柄 afterApply +
  列 composer 宽度观察器）；sw.js 缓存版本递增。

- **场景模板与欢迎页示例显示中文名**：`skills.gallery` 透传清单里的
  `display_name`（2.5.0 漏带该字段，欢迎页示例与设置页场景模板卡只能显示
  budget-tracker 一类原始 ID，显示不出「记账与预算表」等中文名；前端取数
  逻辑不变，字段补上即生效）。

### 变更

- **官网 UI 全面重构：继承桌面端「纸墨」设计语言**。旧落地页是一套通用蓝色
  SaaS 视觉，与产品界面（暖纸底 × 硬墨描边 × 铅字压印投影 × 半调网点）气质割裂；
  现直接取 `app.css` 纸墨/夜墨两组真实变量重写，官网与应用观感同源，深浅主题
  分别对应纸墨与夜墨，首帧内联脚本定调避免深色偏好下闪白。页面结构：首屏主张
  「它替你动手，但每一步先问你」；事实条（24 工具 / 10+ 模型预设 / 3 档权限 /
  20 技能包）；六张任务场景卡（文件整理、代码库、定时自动化、多模型会诊、电脑
  控制、远程）各附一句示例任务；安全节以 CSS 复刻确认卡示意（diff 预览 + 三档
  权限说明）；圆桌 / 团队 / 对抗三种协作形态以 WAI-ARIA 标签页切换（支持方向键），
  各附流程示意与防失控说明；界面画廊四张真实截图（含一轮真实 `write_file` 工具
  调用实摄——确认卡 diff、工具耗时、检查点回滚横幅同框，取自 SKYSHEEP_HOME 隔离
  实例 + FakeProvider 编排，权限门真实挂起；png 转 webp 128KB）；上手两条路
  （安装包 / 源码）与终端命令块；六条高频 FAQ（数据边界、定时任务前提、回滚
  范围、平台支持、SmartScreen、与终端 Agent 差异）。清掉旧版死链与无动作按钮，
  页脚全链指向真实仓库资源；云朵小羊 webp 与替换后的画廊图随包入库。继续保持
  单文件、零依赖、零外部字体与 GitHub Pages 根目录发布。移动端导航收为可横滑
  条带（此前 820px 以下整条消失）；修掉窄屏 `min-width:auto` 撑破视口、半透明
  页眉无毛玻璃兜底正文透出等布局缺陷；300–1920px 十四档宽度零横向溢出，滚动
  入场尊重 `prefers-reduced-motion`。文案明确本机存储与云端模型请求的区别、
  文件检查点回滚范围和自动化运行前提。

- **平台支持口径定调：Windows 是唯一受支持平台，跨平台不再是近期承诺**。此前
  README 中英把「macOS / Linux 支持」与代码签名分发并列为「后续方向」，贡献指南
  说「macOS/Linux 作为兜底路径保留」，落地页徽记写「Windows 优先」——读者会理解成
  「Windows 先做，跨平台紧跟其后」，持续吸引「什么时候支持 Mac」的期望。实际上
  安装包、桌面壳（pywebview / WebView2）、单实例互斥、窗口几何与 DWM 标题栏主题化
  都是 Windows 实现，安全模型（DPAPI 按账户加密凭据、受限令牌与低完整性沙箱、
  `taskkill` 进程树回收、`schtasks` 定时导出）也建立在 Windows 设施上。
  现在统一表述为：**Windows 是唯一受支持平台**（10 / 11 x64）；macOS / Linux 上的
  `--browser` 模式能跑起引擎与网页界面，是开发者兜底路径、不在支持承诺内；
  跨平台支持要等 Windows 桌面体验达到稳定标准后再单独评估，在此之前不为跨平台
  过早抽象安全模型、窗口管理与安装流程。
  落点：两份 README 的「和终端 Agent 有什么不同」段末与「路线图与非目标」、
  `CONTRIBUTING.md` 环境搭建、`SECURITY.md` 支持的版本、`index.html` 首屏徽记与
  快速开始、`docs/版本支持与更新渠道.md` 新增「平台支持」一节；`docs/发布清单.md`
  §5 补一致性自查项；新增 `engine/tests/test_platform_scope.py`（46 项）把被禁句式
  与「后续方向不得列跨平台」锁成机械检查。README 徽记由「Windows 优先」改为
  「Windows」，安装节补 Windows 10 / 11 x64 的适用范围。

- **任务类名词收敛**：界面入口只保留「任务 / 自动化 / 协作」三个词；「任务」页
  分段按钮由「子代理任务 / 任务清单 / 项目任务」改为短名「子代理 / 步骤 / 事项」，
  「自动化」页分段按钮由「定时任务 / 任务编排」改为短名「定时 / 编排」。侧栏与
  窄栏按钮 title、分段说明行、空态文案、/todos 输出、编排弹窗标题、Webhook 说明
  同步收敛；「定时任务」「任务编排」「任务清单」「项目任务」保留为引擎与文档概念名，
  事件推送文案（通知、日报、渠道推送）不变。界面叫法唯一来源 `docs/界面术语表.md`
  已同步更新。

- **README 移除竞品逐项对照表**：中英 README 的「🆚 产品对比」（对照 Claude Code /
  OpenAI Codex CLI / ZCode 的 29 行能力表）删除，改为「🧭 产品定位」短文——讲清与
  终端 Agent 的形态差异，不再以「别人有所以我们也要有」的对照驱动路线图；
  `docs/发布清单.md` 的对应自查项同步更新。
- **README 改为任务导向主线**：中英 README 重排，不再以「拥有多少能力」作主要卖点——
  新增「🎯 它能帮你做什么」打头（整理文件与文档 / 项目里干活 / 定时自动化 / 多模型会诊 /
  电脑操作 / 远程触达六类具体任务），接「🔒 为什么可以放心让它动手」（确认制 / 白名单 /
  按轮回滚 / 数据本机 / 出错恢复五条），再「🧭 和终端 Agent 有什么不同」（看得见 / 管得住 /
  够得着 / 多模型原生体验，并如实注明「何时终端 Agent 更顺手」）；原「✨ 特色功能」与
  「🧩 功能列表」整体降为安装节后的折叠「📋 功能总览」参考区（内容不变，顺手修掉身份
  预设句的重复措辞与英文版过时的 `uv pip install pyinstaller` 说明）；安全机制顶层
  由 4 条并重排为 5 条（出错恢复单列），细粒度机制 5 条不变。`docs/发布清单.md`
  §5 一致性自查项同步改写；路线图「✅ 当前版本」标记行未动（check_versions 校验通过）。

- **单体文件继续按职责分区拆分（第三轮）**：backend.py 再拆出 `SystemMixin`
  （`server/backend_parts/advanced.py`）——高级设置 / 钩子设置 / 本地目录与诊断 /
  首启激活四个相邻职责区共 17 个方法整段搬入，方法体逐字保留（7930 行 → 7495 行）；
  app.js 把设置·技能页整块（总览摘要 / 独立技能页 / 使用范围勾选 / 场景模板 /
  技能指令预览，14 个声明）搬入 `app-skills.js`（与其既有的技能导入/删除同域，
  16223 行）。两处仍为零构建普通 script、按钮接线留主文件原位、纯搬迁不改行为。

- **单体文件继续按职责分区拆分（第四轮）**：backend.py 拆出 `ProvidersMixin`
  （`server/backend_parts/providers.py`）——模型服务管理与诊断整段（设置页服务
  清单 / 增删改与启停 / 模型与上下文探针 / 服务保存 / 测试连接与健康状态 /
  备用模型，13 个方法；`_mask_key` 随同区落位）搬入，方法体逐字保留
  （7130 行）；app.js 拆出设置·高级页整块（Hooks 钩子面板 + 运行参数 / 目录限制 /
  开机自启 / 信任项目清单，约 378 行）落为新的分区文件
  `static/app-advanced.js`（与既有分区同为零构建普通 script，index.html 于
  app.js 之前引入，按钮接线留 app.js 原位）；跨文件顶层重名由既有守卫测试（test_frontend_wiring 按 index.html 顺序自动纳入新文件）覆盖。

- **单体文件继续按职责分区拆分（第五轮，本轮收口）**：backend.py 拆出
  `ProjectDataMixin`（`server/backend_parts/project_data.py`）——项目任务清单
  （右侧「任务清单」页签的增删改查）、会话导出（md / html 单文件与导出辅助簇
  `_fmt_export_dur` / `_export_*_html` / `_html_escape` / `EXPORT_HTML_TEMPLATE`）、
  项目记忆读写（AGENTS.md，8 个方法 + 3 组辅助）搬入，方法体逐字保留
  （6829 行；`test_turn_timing.py` 的导出辅助导入改打新模块命名空间）；app.js
  拆出设置·关于页整块（更新检查 / 打开目录与诊断 / 反馈入口 / 会话库备份恢复 /
  数据管理 / 存储清理，约 400 行）落为 `static/app-about.js`、Mods 扩展整块
  （事件片段渲染 + 设置页，约 270 行）落为 `static/app-mods.js`；至此 app.js
  15859 行 -> 15203 行，手写前端共 12 个分区文件，index.html 依序引入，按钮
  接线全部留 app.js 原位。两处均补跨文件重名守卫覆盖（按 index.html 顺序
  自动纳入新文件）。


### 降级说明

- 本版起会话数据库写入结构版本号（`user_version = 1`）。**用本版打开过的库，再回退到
  旧版本会拒绝打开**（提示升级或从备份恢复）——这是防降级写坏的有意设计；回退前请先
  在设置里导出完整数据包或保留 `backups/pre-migrate-v1-*.db`。
- 技能目录新增 `.source.json` 与 `backups/skills/` 备份目录：旧版程序不受影响（点开头
  目录不参与技能发现）。

## [2.5.0] - 2026-10-09

### 变更

- **输入框「圆桌」「团队」两组按钮合并为一个「协作」入口**：一个按钮（人群图标 +
  状态徽记 + 内嵌箭头）点开统一菜单——不用协作 / 圆桌 / 团队 三选一（✓ 标当前，
  选即生效、发送后复位照旧），点「圆桌」「团队」即生效，并在菜单
  右方放出对应的设置弹层（放不下自动换到左侧；圆桌 → 成员勾选/视角/辩论轮数/
  主席出草稿/对比模式，团队 → 模板/总管形态/队员与人设，逻辑零改动）；设置弹层
  「确定」落盘后连同协作菜单一起收起，再点已选模式也可直接收起。修复点击模式行
  被程序性重建误判「点在外面」而整层关闭的问题（渲染守卫）。按钮徽记沿用原样式（圆桌·自动 / 圆桌·N / 团队·N人 / 团队·AI总管），
  配色随模式（圆桌紫 / 团队绿）。分屏列同步收敛为单按钮：列内统一菜单三选一写的是
  本栏自己的开关，成员/总管指定仍引导到主栏。发送参数、互斥逻辑、按会话记忆、
  localStorage 键全部不变。
- **协作菜单扩为四选一**：「不用协作 / 圆桌 / 团队 / 对抗」，后端 `chat.send`
  三标志同轮互斥（多开报参数错），有进行中团队时对抗/圆桌一律显式报错（含
  排队轮交棒后的重验），不再有「双参数同给」的未定义行为；分屏列统一菜单
  与栏内开关同步扩到对抗（成员指定仍引导到主栏）。

### 新增

- **对抗：多模型对抗性审查（四角色流水线，docs/对抗模式设计.md）**：与圆桌
  （会诊融合）、团队（分工协作）并列的第三种协作形态，原理同对抗性审查——
  同一或不同 AI 按流水线接力承担四个角色：**发现者**（进攻方）穷尽式扫描
  被审内容、输出结构化问题清单（宁滥勿缺）；**调查者**（防守方）逐条对抗
  验证、先假设不成立再找证据（力求推翻误报），给 成立/推翻/部分成立 裁决；
  **建议者** 只对成立问题给代码级修复方案（含风险与优先级）；**裁判**（当前
  主模型，同圆桌主席口径）过滤噪音、按实际影响排序，终审报告流式进主对话
  并落库。核心机制是**不对称激励 + 上下文隔离**：发现/调查两阶段互不共享
  推理链（各带角色系统提示词独立调用，只共享会话上下文与被审原文），误报
  靠流水线结构物理过滤，不靠「请只报严重问题」的提示词自律；角色可由同一
  模型承担（弹层为 发现者/调查者/建议者 逐角色指定模型，留空自动挑选、
  未指定角色按序自动补位，单模型也能自我对抗）。入口在协作菜单「对抗」
  （逐角色下拉弹层 + 偏好记忆，分屏列可用）；聊天流内
  对抗卡实时呈现四阶段步进条与候选问题清单（严重度/类别/位置上卡、裁决
  徽记回填），完成后自动折叠；报告气泡带 ⚔ 红色徽标（悬停看角色名册），
  历史回放从消息 `adversarial` 元数据重建对抗卡，重新生成按原角色名册重跑。
  可靠性与圆桌同姿态：瞬态错误退避重试、JSON 解析失败追加一次格式纠错重试，
  单阶段失败隔离降级（调查失败 → 问题标「待定」交裁判如实呈现；建议失败 →
  方案留空；裁判失败 → 中间结果拼兜底报告），取消时已裁决结论与已流出报告
  保留；用量按角色逐条入 `usage_log`（预算护栏/告警照常），新增
  `[adversarial]` 配置段（单场问题上限 `max_findings`、单角色超时
  `role_timeout_s`，设置 · 对抗 卡热生效）与 `adversarial.get/save` WS 方法。
  全程纯文本协作：不传工具表、不经权限门、不读写文件，无新增安全面。

- **权限三档按会话独立 + 分屏列与主栏输入区完全同构**：盾牌（安全执行 /
  自动编辑 / 完全访问）从引擎级单例改为按会话独立——主栏盾牌显示/切换当前
  活动会话的档位（空标签显示引擎默认档，仍是新会话的起点），分屏列盾牌
  显示/切换这一栏会话的档位，互不影响；实现上每个会话 runtime 持有私有
  权限门（白名单按项目载入、三档按会话覆盖，runtime 回收重建后重放），
  新增本机专属 WS 方法 `session.accept_get` / `session.accept_set`（远程
  不可调用，降防护开关不向远程开放，与 permission.set_mode 同面）。分屏列
  输入区与主栏 composer 一模一样：图片粘贴/拖入（列内托盘随消息发送，视觉
  能力按本列生效模型校验）、`&` 引用对话（列内候选排除本列会话，托盘随
  消息发送；后端引用注入按本轮会话所属项目过滤——跨项目列引用它自己项目
  的对话照常可用，引用别的项目仍剔除）、`~` 提示词与 `/` 命令菜单
  （/export 按列会话导出；/compact 仍属主栏）、语音输入按面转写（谁点的
  麦克风转写落谁的输入框）、上下文环形仪表与明细弹层与主栏同款（悬停/点按
  按列取数）。分屏宽度可拖动（`--split-w`，存 ui.json，左侧至少给主栏留
  420px），列日志与主聊天流同一内边距口径，消息卡同一阅读行宽。
- **跨项目分屏列支持对话（runtime 按会话所属项目绑定）**：分屏列是完整的
  会话——其他项目的会话在分屏打开后可以直接发送、换模型、调思考强度，
  不再有「该会话属于其他项目：分屏只读查看」的降级。实现上把「runtime 一律
  跑在引擎当前项目」改为「runtime 绑定会话所属项目」（与定时任务「按任务
  自身项目跑」同一先例）：文件与命令工具按会话项目的工作目录解析与落盘、
  权限门按该项目建（白名单按项目隔离、工作目录边界跟着走，界面级安全三档
  偏好跨项目保持）、检查点快照落该项目目录树、子代理派生跑在该项目（每
  项目一份子代理管理器懒建缓存）、钩子按该项目工作目录执行、系统提示词的
  cwd 与项目约定取会话所属项目。主栏切换项目不再掀掉跨项目列的 runtime
  （绑定关系独立于主栏），切换会话活动指针也不被定向发送劫持（既有不变量）。
  跨项目分叉的新会话落回源会话所属项目。边界不放宽：远程客户端（PWA/局域网）
  对跨项目会话仍然 peek 与交互一律拒绝（安全审查 B 族），`session.peek_messages`
  的 `interactive` 标记保留供远程前端降级。已知取舍：跨项目列沿用当前装载的
  技能段与当前项目的 MCP 服务（compose_system_for 的定时任务先例——按目录
  重挂技能/MCP 过重）；列内「撤销本轮改动」的查看与恢复仍走活动会话语义。
- **主栏输入区状态按会话记忆**：规划/执行模式、圆桌/团队一次性开关、草稿、
  图片托盘与「& 引用对话」全部随会话存取——A 标签开的规划模式、贴的图、
  写了一半的草稿不会再随 B 标签发出去（此前圆桌/规划等开关是全局单例，
  切标签即串状态；图片托盘跨会话残留会把 A 贴的图随 B 发出）。切换/关闭/
  新建/懒创建认领全部路径覆盖；空标签的条目在懒创建或接管会话时随标签
  换绑迁移。模型徽章与「思考」徽章同步转会话级：主栏开着会话时模型菜单的
  ✓ 高亮按该会话生效模型（三段解析：会话级覆盖 → 新会话默认模型 → 全局）、
  切换只记在该会话上（`session.model_switch`），空标签保持全局口径。新增
  本机专属 WS 方法 `session.reasoning_get` / `session.reasoning_set`（按会话
  读/调思考强度，写侧换会话私有 provider 不动全局、绝不静默更换会话模型）；
  `session.model_get` 回包补 `session_id` / `supports_vision`（前端不再自行
  推导）、`session.model_switch` 回包补 `supports_vision` / `context_limit`；
  `chat.status` 支持带 `session_id` 按会话查询（分屏列辅路），查无 runtime 或
  已被回收时显式报错、不静默回退当前会话；思考档位跨换模型重放（新模型
  支持思考）或清除（不支持），runtime 被回收重建后恢复。分屏列：思考强度
  从「全局档位」镜像改为列内独立可点徽章（按该列会话调整）；新增上下文
  占用徽标（默认隐藏，发送后显示；有 runtime 的会话开列即显示）——
  peek 不建 runtime，空态是常态不是异常；盾牌/语音/指定成员四个镜像入口
  各给一句如实提示。已知取舍：`#rt-compare` 对比勾选仅随菜单态生效（不改）；
  主栏徽章与列徽章无互相实时刷新（刷新时机仅切标签/开列/本列操作）；
  权限三档保持引擎级安全设置，对所有会话一致（会话级只放宽交互面、不放宽
  安全面）。
- **会话分屏（在分屏打开）**：左侧会话行的右键菜单新增「在分屏打开」——对话区
  横向分割，主聊天流右侧并排展示其他会话，最多两列（加主栏最多三个会话同屏）。
  **每列都是独立对话**：输入区与主 composer 同构（工具条 + 大输入框 + 操作行
  右下角发送）。工具条里**规划模式 / 圆桌 / 团队三个开关为每列独立**（发送时
  作为该列的参数带上，圆桌/团队自动挑选成员；指定成员请把会话切到主栏）；
  **模型也是每列独立**：列上点击模型名弹选择菜单，经新增的
  `session.model_switch`（本机专属）只换该会话 runtime 的模型，主栏与其余
  会话不变，runtime 重建后覆盖仍生效，删除会话随清理；「添加文件」选择后以
  「@路径」引用进该列输入框（与主栏同语义）；盾牌（权限模式）是全局安全
  三档、语音输入为主栏功能，列上镜像显示并引导去主栏。`chat.send` 按
  `session_id` 定向发送，
  流式事件按会话 id 路由回所在列实时渲染（运行中列头蓝点脉冲）——分屏会话
  在后台跑，不影响主栏。分屏区绝对定位铺右侧全高（顶栏下沿到界面底缘），
  列输入框与主输入框底对齐、等高（同用 --cp-h 变量），composer 等底部件让出
  右侧宽度；点击哪列哪列正常亮度、其余列变灰，一眼看出输入去往
  哪栏；分屏会话等待确认时列头挂 🔒，点击到主栏打开处理（确认面板是主栏
  单例）。每列另有刷新（重拉快照）与关闭按钮；删除会话时开着的分屏列一并
  收掉。新增只读 WS 方法 `session.peek_messages`（与 resume 同款回包但不切
  引擎当前会话、不建 runtime、不写偏好——打开分屏不能动主栏）；渲染复用
  主管线（withTab 路由 + 轻量伪 tab）。跨项目会话也可分屏：peek 在本机按
  id 直查（远程仍限当前项目）。
- **会话右键菜单补定位与复制项**：左侧会话行的右键菜单新增「在资源管理器中
  打开」（定位到会话所属项目的工作目录）、「复制项目路径」「复制会话 ID」；
  快聊 / 任务会话没有工作目录，前两项不出现。新增 WS 方法
  `session.project_path` / `session.reveal`，均收敛为本机操作（项目路径是
  枚举面、弹资源管理器是本机桌面动作，远程客户端不可调用）。
- **内容搜索 ripgrep 可选加速**：检测到本机 rg 且搜索模式为纯 ASCII 时自动用 ripgrep 提速
  大仓库搜索，尊重 .skysheepignore/.gitignore/.env 与既有跳过目录，结果格式与
  200/20/2MB 上限同内置实现；模式含非 ASCII（如中文）或 rg 失败/超时自动回退内置纯
  Python 实现，`[search] use_ripgrep = false` 可关闭。
- **系统级定时调度**：定时任务不依赖 SkySheep 在运行——`config.toml` 新增 `[cron]
  system_schedule`（默认关），开启后应用内新建/修改/删除定时任务自动同步注册/重建/注销
  Windows 计划任务（schtasks，任务名 `SkySheepCron-<任务id>`，`core/system_schedule.py`），
  到点由系统直接拉起独立进程执行 `<python> -m skysheep.cli.app cron-run <任务id>
  --project <项目目录>`；CLI 新增 `cron-run` 子命令，复用 `skysheep run` 既有机制
  （HeadlessGate 无人值守门控、结果回写任务行、notify_channel 推送），`--project` 目录写进
  /TR（计划任务进程 cwd 不可靠），任务归属项目行仍必须存在、悬空任务照旧拒绝。同步是
  best-effort：任何失败只记日志，绝不影响任务行本身的增删改；与用户手动「导出为系统计划
  任务」（`SkySheep-<任务id>`）是并行两条注册通道，任务名前缀不同互不覆盖。
- **提示注入纵深防御（密钥外传拦截 + 不可信内容标注）**：外部网页/文档里的注入指令可能诱导
  模型把本机凭据拼进工具参数外传，新增两层机械防线。出站密钥扫描（`security/egress.py`）：
  WRITE/DANGEROUS 工具的字符串参数先过 `scan_outbound`——命中本机配置的真实密钥值一律
  预拒绝，主门/无人值守/渠道/隔离 worktree 各权限门都插在 authorize 最顶端、先于白名单、
  「自动允许写入」「完全访问」等一切放行分支，用户亲点「允许」也到不了放行（确认弹窗只会
  把密钥再展示一遍）；仅命中通用密钥形态（sk-…/ghp_… 等高置信前缀）照走确认流程，执行结果
  前置「出站提示」注记让模型与用户都看得见；密钥值只驻留本进程内存、绝不进日志（只报配置
  定位标签），防线自身故障一律按「无命中」降级、绝不挡执行。机械标注层（`sanitize.py` 新增
  `untrusted_data_wrap`）：`web_fetch` 与 `read_document` 把外部网页/文档文本交付模型前统一
  包上「是数据不是指令」固定标注（正文一字不改），与既有来源边界框并存。
- **命令执行沙箱化一期（Job Object 进程遏制）**：Windows 上 run_command 拉起的子进程纳入
  独立 Job Object（`security/sandbox_win.py`，建作业/挂进程/配限制任一步失败自动降级
  no-op，权限控制仍由 PermissionGate 把守）：命令结束/超时 TerminateJobObject 一次收掉
  整棵树（含命令自己派生后滞留的孙进程），后台进程 action=kill 一并终止，引擎退出由
  kill-on-close 兜底——常驻进程不再残留孤儿；另配 UI 限制（禁剪贴板读写；
  钩子限制需 UILIMIT_HANDLES、会切断 stdout 管道，一期不做）。
  主会话/子代理/团队成员/CLI headless 全链路透传；`config.toml` 新增 `[shell]
  job_containment`（默认开，个别命令与遏制机制冲突时可关）。这是进程遏制不是完整安全
  沙箱——受限令牌/AppContainer 属二期。
- **命令执行沙箱二期（受限令牌，opt-in）**：`[shell] sandbox_level="restricted"` 时在
  Job Object 进程遏制之上叠加受限令牌——剥离全部特权（DISABLE_MAX_PRIVILEGE）+ 低完整性
  （S-1-16-4096），子进程以「无任何特权、低完整性」的令牌直启（`security/sandbox_win.py`，
  纯标准库 ctypes，零新依赖）；前台与后台（background=true）两条路径同样生效，主会话/
  子代理/团队成员/CLI headless 全链路透传。**令牌启动需引擎以管理员（提权）运行**（需持有
  SeAssignPrimaryTokenPrivilege）：普通用户态引擎令牌构造照常、启动被系统拒绝，自动降回
  job-only；非 Windows 或令牌任一步失败同样降级。降级一律如实记录——obs 日志 + 命令结果
  尾部「受限令牌未生效：…」注记（fail-visible，绝不静默、绝不因此拒绝执行，权限门照常）。
  如实边界：低完整性子进程写不了中完整性对象，用户目录/项目文件默认中完整性，**写文件的
  命令（安装、构建产物落盘等）会失败**——这是限制的一部分，不是故障；读与网络出站不受限，
  它不是 AppContainer、不提供路径级隔离。`job_containment` 关闭时档位一并关闭（总开关
  优先），其他取值按 `"job"` 处理（安全方向回退，不报错）。
- **「设置 · 高级」新增「安全与后台」三项开关**：系统级定时调度总开关（`[cron]
  system_schedule`）、命令沙箱遏制（`[shell] job_containment`）与沙箱级别
  （`[shell] sandbox_level`：job / restricted）——此前只能手改 `config.toml` 的三项现在
  设置页直达，保存即热生效（读取点都在各自执行路径上按当前配置取值，无需重启）；
  遏制关闭时级别下拉置灰（总开关关 = 不沙箱，档位不会把它复活）；非法档位在保存入口
  拒绝（读取侧未知值按 job 处理）。
- **浏览器页内自动化（web_page 工具）**：与 browser 工具（把网页开在用户自己的浏览器里给
  用户看）互补——引擎自拉临时无头 Edge 执行页内动作（CDP 驱动，`tools/browser_cdp.py`：
  CdpBrowser 单例 + 最小 CDP 客户端），动作 navigate / click / fill / press / extract /
  screenshot / close，Agent 拿得到页面文本与截图、用户看不到该实例；一次性临时配置目录，
  Cookie/登录态与用户真实浏览器互不相通；navigate 只放行 http(s)。安全模型与 browser 同档
  （DANGEROUS 逐次确认，「总是允许」白名单粒度=单动作），browser_control 开启时与 browser
  一同注册（形参默认关，设置 · 远程控制 打开）。
- **手机端 PWA 化（添加到主屏幕）**：局域网 / Tailscale 访问时手机端可把 SkySheep 装成
  PWA。服务端从站点根提供 `/manifest.webmanifest`（start_url "./" 才解析到应用页，挂
  /static/ 下 scope 就废了）与 `/sw.js`（脚本在根、scope=/ 才罩得住主页面），显式
  Content-Type 并把 `.webmanifest` 注册成标准类型（压过 Windows 注册表的机器差异），二者
  同入 no-store 名单（改版立即可见）；`index.html` 挂 manifest / apple-touch-icon /
  theme-color（夜墨底色）；`app.js` 仅非本机来源注册 service worker（本机与桌面窗口保持
  no-store 直读最新版，注册失败静默——纯增强能力）；缓存策略只缓存静态壳白名单
  （cache-first），页面导航与 API/WS 一律网络直连、动态请求永不入缓存；缓存名带版本号，
  改任何前端文件须同步递增 SW_VERSION，否则已装 PWA 一直吃旧壳。
- **Mods 扩展（实验性）**：用户/第三方编写的 JS 事件处理扩展，挂进引擎事件流——工具调用前
  （观察/拦截）、工具调用后（观察）、权限请求（附加信息/否决=收紧）、迭代与回合生命周期（观察）。
  安全底线：Mod 对权限门**只能收紧（拒绝/要求确认）、永不放行**——全部 JS 处理函数都在权限门
  之后执行；门之前/门内只有 declarative 静态收紧表（`deny_tools` 门前拒绝、`require_confirm_tools`
  把白名单/自动放行档降级为逐次确认，经 `PermissionGate.extra_confirm`，该接口没有「返回 False
  来放行」的语义）；handler 返回经动作白名单解析，合法键只有 `{deny, note, ui}`，`allow`/
  `modifyInput` 等闭集外键一律丢弃并计错误（无 modify、无 allow）；Mod 代码运行在引擎侧
  quickjs 沙箱（每 Mod 独立 runtime + 单线程执行器、16MB 内存上限、单次执行 200ms 看门狗、
  连续超时 3 次进程内自动停用），**无任何文件/网络/进程 API**，唯一注入面是 `sky.state`
  （引擎代存的会话分键持久状态，原子写）与 `sky.now()`。覆盖面收窄：只挂桌面会话 Agent，
  无人值守（定时/编排/headless）与子代理构造点不传——HeadlessGate 的自动拒语义不被触碰。
  界面：设置新增「Mods 扩展（实验性）」页（清单/启停/安装/删除/查看说明/最近执行，
  文案中文），输入区新增 Mod 状态托盘、权限卡新增带 `[Mod·<id>]` 来源前缀的 Mod 说明区，
  消息流支持五种声明式小部件（stat/badge/progress/timeline/text，固定渲染器，Mod 不能自由
  绘制界面）；新增 WS 方法 mods.list / mods.get / mods.get_template / mods.official（只读）与
  mods.install / mods.confirm_install（两段安装确认，未确认不落盘）/ mods.install_official /
  mods.delete / mods.toggle / mods.set_enabled / mods.save_draft / mods.test（全部仅本机）。
  无人值守与子代理不挂载 ModUI 与 mod_note。
- **官方示例 Mod 两个**（随包内置、设置页一键安装、离线可装）：`token-weather`（上下文天气，
  对位 Claude Code Mods 的 Token Weather——把上下文占用做成天气式状态条）与 `blast-radius`
  （高危命令影响面，对位 Blast Radius——`run_command` 一律逐次确认 + 确认卡影响面说明，
  只收紧不放行）；两者同为 Mod 编写参考实现，仓库根 `mods-gallery/` 打包进应用。
- **「让 Agent 创建 Mod」入口**：设置页「生成提示词」按钮把内置提示词模板（Mod API v1 规格 +
  安全边界）填入输入框由用户发送；Agent 产出代码经「保存为草稿（mods.save_draft 落
  `<项目>/.skysheep/mods-drafts/`）→ 人工安装确认」两道人工动作才生效。
- **实验性 Claude Code Mods 兼容面**（子集、显式声明）：清单文件名认 `mod.json` 与 CC 的
  `mods.json` 别名；入口导出呈 CC 风格（具名导出 `onToolCall` / `hooks` 对象）时按映射表桥接
  为内部 handler；CC 更宽的 permissions 档位一律收敛为 `tighten` 并在清单回显，绝不映射为
  放行。明确不支持：文件系统 / 网络 / 子进程 API、界面自由绘制、完整兼容承诺。
- 新依赖 `python-quickjs-ng>=0.15`（uv 锁定 0.15.1.1）：quickjs-ng 引擎的解释器级沙箱绑定，
  abi3 wheel 覆盖 CPython 3.10–3.14，无宿主注入即天然无 IO，与「Mod 默认没有任何任意
  文件/网络/进程能力」同构；运行时探测失败时进入降级态——已装 Mod 照常展示、declarative
  收紧声明照常生效（纯 Python），仅 JS 处理函数不执行并在设置页标明「JS 运行时不可用」。
- **团队模式（一期 · 用户总管 MVP）**：与圆桌并列的多模型分工协作——总管派工、队员执行、
  验收交付，概念与验收口径见 `docs/团队模式设计.md`。一期为用户总管形态：用户本人当总管，
  每条消息就是一道总管指令直达团队频道（可在频道 @队员请其代拟《分工方案》草稿，修改
  确认后用 `team.task_add` 落板），队员 = provider/model + 成员名 + 一句话人设，按工单分
  「执行型（带工具干活）/ 顾问型（只出意见）」。
  新增 `core/team.py`（TeamChannel 团队频道 / TeamTask+TeamBoard 工单板 / TeamOrchestrator
  编排循环）与工单状态机（待办→进行中→待验收→完成，验收不合格打回重做 redo+1）；
  `events.py` 注册五个团队事件 TeamStarted / TeamMessageDelta / TeamMessage /
  TeamTaskUpdated / TeamFinished（TeamMessageDelta 进 `_MERGEABLE_DELTA_KINDS` 按
  member_index 分桶合并）；WS 新增 `team.*` 方法与会话级活动团队状态（团队进行中该会话
  的后续消息进频道而非普通回合）；`config.toml` 新增 `[team]` 配置段（max_members /
  member_timeout_s / max_rounds / redo_limit）。安全模型零放松：执行型队员的工具调用照走
  各自 PermissionGate，权限确认只认用户，频道消息纯文本任何情况下不直接执行。
- **团队模式（二期 · AI 总管闭环）**：`director_mode` 二选一（默认 `"user"`，一期行为不变）——
  `"ai"` 时指定一个已配 Key 的模型担任总管（`chat.send` 增 `director_mode` 与 `director` 的
  provider/model 参数；TeamStarted 增 `director_mode` / `director_provider` / `director_model`
  字段，用户总管下为空串，一期 meta/回放不受影响）。总管是指定模型的 Agent 实例（独立
  history、总管系统提示词），只挂七个内部团队工具——team_assign 派单 / team_accept 验收 /
  team_reject 打回 / team_reassign 改派 / team_drop 放弃 / team_open_huddle 开小会 /
  team_deliver 交付，全部 safety=READONLY：只改工单板内存态、不触工作区、不经权限门确认、
  不发权限事件；总管不兼任队员、不领工单、不能自验收（accept 只认队员名下工单），频道消息
  纯文本无副作用、板面操作只能经工具发生。自动循环：用户一句话目标 → 总管轮（拆解、经
  派单工具建单上板）→ 编排器按依赖派发、逐个唤醒成员（复用一期唤醒与权限路径）→ 轮毕
  报告置待验收 → 唤醒总管逐单验收（accept 通过，reject 打回附理由、工单回进行中 redo+1
  重派）→ 全部完成产出《交付说明》经 team_deliver 收口 → `TeamFinished(status="done")`，
  会话恢复普通回合。用户三权：插话（消息照进频道并以最高优先级注入总管下一轮，总管空闲时
  尽快唤醒）、接管（新增 `team.takeover` WS 方法：切回用户总管、干净取消在飞总管轮，工单板
  与频道保留；收队语义照旧）、收队。「小会」由 team_open_huddle 发起（单一争议 + 2~3 名
  相关队员），编排器复用 `run_roundtable`（成员=相关队员的 provider、主席=总管、辩论 1 轮，
  emit 全部换成内部收集——严禁向前端泄漏任何 Roundtable* 事件），队员意见以 TeamMessage
  进频道、最终裁定以 msg_kind="ruling" 进频道。防失控上限全部生效且可用测试触发：
  max_rounds 全局轮次上限（总管轮、成员唤醒轮与小会合计计入）；redo 超限不再接受打回，
  改为向总管注入强制裁定指令、三选一经工具落板（改派他人重做 / 降级顾问型重派 / 砍掉记
  未尽事项；依赖已失败的卡死待办工单同渠道处置）；`[team]` 新增 `stall_limit`（默认 2，
  下限 1）：成员连续 N 轮发言无新工具结果即停止自动唤醒、移交总管处置；单条频道消息 2000
  字限长与成员单轮超时隔离（一期已有）；token 预算越线 `finish("budget_exhausted")` 强制
  交付（预算检查经构造注入的 callable，后端接既有每日预算/护栏路径）。总管发言流式沿用
  TeamMessageDelta（member_index=-1 表示总管，合并器 (member_index, seq) 分桶天然兼容）；
  总管与小会主席的用量按圆桌主席样式单独入账（director_info，不挂在任何队员名下）。
- **团队模式（三期 · 团队模板与频道消息全量回放）**：建队配置可存成**团队模板**
  （`~/.skysheep/teams.json`，仿 `subagents.json` 同姿态：路径随 `SKYSHEEP_HOME`
  可注入、坏文件容错回空、textio 原子写）——字段 name（唯一键）/ director_mode
  （user | ai）/ director（provider/model，用户总管下可空）/ members（provider、
  model、成员名、一句话人设）/ created_at；模板名仿 skills 的校验精神：非空、
  限长 60、禁路径分隔符与冒号、禁 `.`/`..` 一类目录引用；同名保存即覆盖原条目
  （新名追加）。新增 WS 方法 team.template_list（读）与 team.template_save /
  team.template_remove（仅本机）；前端建队浮层「从模板创建」、团队卡「另存为模板」。
  频道消息全量落库：`session/store.py` 新增第 15 张表 team_messages（team_id /
  session_id / seq / from_member / to_member / msg_kind / task_ref / text /
  created_at，附 (team_id, seq) 索引）——编排器经构造注入的 message_sink 在每条
  频道消息定稿后逐条写入（best-effort 旁路：sink 异常只记日志不拖垮协作；未注入
  不落库，单测不受影响），建队分配唯一 team_id（uuid）随快照进 meta；会话删除
  不级联删频道史（落库的意义就是收队后仍能回放）。新增 WS 方法 team.log 按
  team_id 回放全部频道消息，会话归属 fail-closed（与既有 team.* 同姿态：活动
  团队直接比对会话 id、历史团队按落库行 session_id 归属判定，拿别会话的 id
  刺探直接拒绝；查无记录回空列表）；前端团队卡历史回放两级容错：meta 带
  team_id 先拉全量回放，拉不到退回既有的截断 meta。设置页新增「团队」配置卡
  （严格走四处：backend 读写走 config 的 _read_raw_config/_write_raw_config +
  dispatch 分支 teamcfg.get/save + index.html 卡片 + app.js 渲染与保存回调），
  键 max_members（1~8）/ member_timeout_s（≥10）/ max_rounds（≥1）/ redo_limit
  （0~5）/ stall_limit（≥1，二期防失控上限首次开放界面调参）；保存 clamp 后
  update_config_section("team",…) 热生效并回传新状态——此后新建的团队取新值，
  进行中团队沿用建队时的值。

### 变更

- `_get_runtime` 改为异步并按会话解析项目上下文（`ProjectCtx`：工作目录/
  权限门/检查点/子代理/钩子）；`_get_owned_session` 增加 `local` 口径
  （本机跨项目放行、远程维持当前项目校验），`chat.send` / `session.truncate` /
  `session.fork` / `session.image` 从 WS 层透传来源；全局系统提示词刷新
  （技能启停/安装/卸载/项目说明）按各 runtime 绑定的项目目录组装。
- ModUI 片段事件与权限卡 `mod_note` 字段加入事件流契约（`events.py`）：`ModUI` 不进流式
  增量合并集合（全量状态帧非增量，冲刷语义自动保持顺序），每轮上限 50 条由 Agent 循环
  计数，超出丢弃并提示一次。

### 修复

- **协作设置弹层在窄聊天区不再压住协作菜单**：右侧面板等把聊天区挤窄时，
  团队设置弹层（420px）与协作菜单（350px）并排放不下，定位会翻到协作菜单
  左侧、左侧也放不下再被钳到左缘——两个弹层整块重叠、互相遮挡。`positionMenuBeside`
  现在在两侧都放不下时把设置弹层升到协作菜单**正上方竖排**（左缘对齐参照物，
  竖向错开互不遮挡），两个弹层都保持完整可见；圆桌 / 团队 / 对抗三个设置
  弹层共用这段定位逻辑，同时受益。横向往返判定不变：放得下时仍是「先右、
  放不下换左」的既有行为。
- **MCP stdio 服务「首装被超时打断 → 坏缓存永远连不上」根治**：npx/uvx 类
  服务器首次运行要现场从 npm/pypi 下载整棵依赖树，常给的 20 秒连接超时经常
  不够；到点收割子进程会把 npx 杀在半路，留下装了一半的 `_npx` 缓存（npm
  缓存无原子性也不校验），此后每次重连都原样重放坏缓存、秒崩——真实死因
  （ERR_MODULE_NOT_FOUND 等）藏在子进程 stderr 里，界面只见 anyio 的
  「unhandled errors in a TaskGroup (1 sub-exception)」。现在按启动命令识别
  下载型运行器（npx/uvx/bunx/pnpx/pipx/uv，含 .cmd/.exe 与完整路径形态），
  连接预算放宽到 180 秒（外层限时与 keeper 内 initialize/list_tools 独立
  超时同源取值，不会内层先把 initialize 掐了；已缓存的命令一两秒就连上，
  预算只是上限不增加正常等待）；超时报错附「先在终端手动跑一次启动命令把
  缓存烧热」的出路；`_friendly_error` 把 TaskGroup 聚合错误翻译成「子进程
  启动后立即退出 + 清缓存重连」的可执行指引（uvx 系缓存带校验和本就不会
  损坏，不受影响；远程 HTTP 服务无本地下载，同样不受影响）。
- **分屏列一组状态与归属修复**（独立复查发现的同批缺口）：① 同一会话只在一个
  面上打开——主栏已开着标签时「在分屏打开」给出提示不再开列、主栏打开会话时把
  开着的那一列收掉；此前双开后事件按标签优先路由，列的运行点蓝点常亮、输入框
  永久锁死（`pane.running` 再也没有事件来复位）。② 列头运行点改由
  `queue_updated`（后端运行状态唯一事实源）驱动点亮/熄灭重画——`assistant_message`
  每个中间轮（含工具调用轮）都会发、`task_finished` 是后台子代理任务终态，此前
  拿它们当轮末信号，蓝点在回合中途就熄灭。③ 跨项目会话的分屏列降级为只读
  （`session.peek_messages` 回包新增 `interactive` 标记，跨项目列不渲染输入区、
  只读说明配色走主题变量）：所有 runtime 都跑在引擎当前项目的工作目录与权限门
  下，放行跨项目发送等于让别的项目的对话在错误的工作目录里改文件；此前列能打开
  却一发送/换模型就报「session not found」，误导性强。④ 会话等待确认时列头 🔒
  点击把待确认数据一并带到主栏标签恢复确认卡——此前数据留在列对象上，新标签
  的 `permData` 初始为空，确认条永远弹不出来、该轮在权限门上无限等待。⑤
  其他窗口删除/归档会话的广播现在把分屏列一并收掉（此前只收标签，残留死列对着
  已删会话只会报错）；切换项目时 `resetWorkspaceState` 同步清空分屏列。⑥ 列内
  发送成功后圆桌/团队开关即消费复位（与主栏「一次性开关」同语义）；列输入框
  尊重 `ctrl_enter_send` 发送键偏好；「⟳ 重新拉取」运行中拒绝（防清空日志后流式
  增量写进已分离节点、本轮回答不可见）；列日志补贴底跟随监听（流式长回答视口
  跟着走）、`scrollLog` 对分屏列不再按「后台标签」早退；发送响应落检查点条与
  「按此计划执行」（列内规划轮此前没有执行入口）；任务耗时预估芯片在列内正常
  走秒；「引用追问」回填所在列的输入框（含历史回放卡）不再固定写主栏；消息级
  「编辑重发」回填本列输入框、「重新生成」按本列规划开关取 `plan_mode`；列对象
  补齐 `lastAssistantText` 等伪 tab 字段（缺了它无流式正文的轮在收尾时抛
  TypeError 中断事件处理）；`Esc` 停止按键盘焦点定位（焦点在列停该列、否则停
  主栏活动标签——不再按事件路由残留指针停错会话）；思考强度菜单落地前校验发起
  时的锚点与会话仍有效（Ctrl+Tab 切标签后点档位不再设到旧会话、不把旧档位画进
  当前会话徽章）；读不到会话档位时菜单给可读提示并自动收起（远程端不再停在
  「加载中…」，思考徽章回退全局口径继续显示）；分屏开启时消息导航条（minimap）
  隐藏（此前浮在最右列上方，圆点滚的还是主栏）；空标签的模型徽章改按引擎全局
  生效模型维护独立镜像（此前继承「上一个会话刚切出的会话级私有模型」，显示与
  实际发送所用模型不符）。终审补充两处：⑦ 检查点条与「按此计划执行」落本轮
  所属面板的日志（`appendToTurnLog` 优先 tab.logEl），不再按 routeTab 落——
  多会话并行时 `chat.send` 响应返回前任何面板的事件都可能改写 routeTab
  （withTab 收尾还会把它复位），计划条会插进主栏或别列的聊天流、点击触发别栏
  发送；落点不是当前可见视图时不抢滚动。⑧ 只读列的交互面收敛到底：消息级
  「编辑重发 / 分叉 / 回退 / 重新生成」在只读列不挂载（只留复制类）、圆桌回放卡
  不挂「引用追问」、实时卡引用对取不到输入框给可读提示——此前这些入口点了
  要么抛 TypeError 无反馈，要么换来一句误导性的「session not found」。
- **新建会话前先写回旧标签的输入区状态**：`startNewTab` 的空标签与落库两条路径
  此前都不调 `saveComposerState`——A 会话刚敲的草稿、贴的图、开的规划/圆桌开关
  被空标签默认态直接顶掉，切回即丢（切换/关闭/懒创建认领路径早已覆盖，唯独新建
  漏）。现在换指前写回，与 `activateTab`/`closeTab` 同一口径。
- **runtime 不在内存时的会话操作先补历史**：`session_model_switch` /
  `session_reasoning_set` 对已淘汰 runtime 的会话懒建空 runtime 后，现在照
  `resume_session` 同款补拉历史——此前懒建后 runtime 已在内存、`activate_session`
  的重载分支永不触发，重启或 LRU 淘汰后在分屏列换模型/档位，该会话之后所有
  轮次都在空上下文上跑（静默丢失全部历史）；`session_reasoning_set` 的能力校验
  拒绝路径同时回收刚懒建的空壳 runtime。
- **淘汰重建的思考档位恢复改走会话私有副本**：runtime 被 LRU 淘汰重建时，会话
  私有档位此前直接重放到共享的全局 provider 对象上——一个会话的档位变成全局
  档位，静默改变所有无覆盖会话（含此后新建）的推理行为与费用。现在重建出的
  provider 若是全局共享对象，先换 detached 私有副本再回放（与
  `session_reasoning_set` 同款）。
- **「新会话默认模型」按创建时刻快照记，不再追溯**：`session.new` 此前无条件把
  会话标进默认模型集合、读取时再验「偏好当前有效」——「先建会话、后设/改偏好」
  的会话被追溯成默认模型会话：徽章显示偏好模型、runtime 却还挂着全局 provider
  （正是「显示 X 实际用 Y」），且全局 `model.switch` 对它静默失效、重启后行为
  又翻转。现在 `new_session` 只在偏好已生效时记下创建时刻的 (服务, 模型) 快照，
  三段解析、`_runtime_provider` 与全局切换分派都按同一份快照回读；偏好清除/更改
  不再影响已存在的会话（与 `default_model.set` 文档语义一致）。
- **贴图闸门按会话生效服务判**：`chat.send` 的图片能力校验此前读引擎全局记账的
  服务配置——会话级换过模型的列双向误判：全局不支持/覆盖支持被误拒（文案还报
  成没在用的全局服务名）、全局支持/覆盖不支持放行给上游换一句报错。现在按三段
  解析（覆盖 → 新会话默认 → 全局）取目标会话生效服务判定，错误文案同源。
- **圆桌主席按本轮会话解析**：主席实例、成员剔除键、融合参数与轮末 meta 此前
  四处全用引擎全局记账——会话级换过模型的会话跑圆桌，融合实际由「界面上根本
  没显示的全局模型」完成，会话自己的模型反而以成员身份重复出场，用量与历史
  回放卡也记错名下。现在按三段解析取会话生效模型：runtime 挂的 detached
  provider 做融合、成员剔除按它的 (服务, 模型) 键。
- **分屏定向发送不再劫持「当前会话」指针**：`chat.send` 带 `session_id` 此前走
  `activate_session` 改写引擎活动指针并写 ui.json——审查页、任务清单、上下文
  浮层都按当前会话取数，列发完消息它们就读错会话，下次启动还会恢复到列会话。
  现在定向发送走 `_ready_runtime_for_send`（归属校验 + 建 runtime + 补历史），
  指针与偏好只在主栏真正激活会话时移动。
- **`chat.status` 带 `session_id` 的远程口径收敛**：按会话查询是本机分屏的辅路
  面，此前远程持令牌客户端可按任意 sid 探测有存活 runtime 的会话并读到其上下文
  占用与 todo 全文。现在远程来源一律收敛到该连接正在交互的会话（与 `tasks.list`
  的远端口径同源，安全审查 B 族）。
- **清理空会话的内存态随删清干净**：`session.cleanup_empty` 此前只删库行，会话
  级模型覆盖、思考档位、默认模型快照、手动命名标记与预建 runtime 全部残留
  （与 `session.delete` 的清理不对称，进程生命周期内缓慢累积）。现在对被删的
  会话 id 逐个摘除，runtime 不在跑、没排队才回收。
- **设「新会话默认模型」后新建会话不再改写「当前使用服务」记账**：预建 runtime
  的默认模型腿此前走 `_build_provider`，每次 `session.new` 都把全局记账
  （provider_name / provider_model）改指默认服务、provider 对象却还是旧服务——
  与 `default_model.set` 自己的文档语义「已存在的会话（含当前对话）不受影响」
  相悖，也让「设置 · 当前使用的模型」显示与实际调用脱节、思考强度全局调档
  施错服务配置行。改用 detached 构建（与覆盖腿同款）后，全局记账只在真全局
  切换（`model.switch`）时变化。
- **全局切模型 / 调思考强度不再冲掉会话级覆盖**：全局 `model.switch` 此前把
  所有 runtime 一律换成新全局 provider——分屏独立选过模型的会话被静默拉回
  全局（模型徽章显示覆盖、实际调用全局模型）。现在按会话分派：模型身份私有
  （会话级覆盖 ∪ 默认模型会话）完全跳过；只覆盖过思考档位的会话模型跟新全局、
  已存档位随迁（新服务支持思考则重放、不支持则清除）；全局调思考强度对模型
  或档位任一私有的会话不再施为。
- **启动时闪出终端窗口**：SkySheep 是无控制台的 GUI 进程，启动对账定时任务时
  拉起系统 `schtasks`，Windows 会为它新开一个终端窗口（Win11 默认 Windows
  Terminal），表现为每次打开软件都弹一个 `system32\scht…` 终端。两处 schtasks
  调用（运行中对账 + 导出注册）都补上 CREATE_NO_WINDOW 抑制，不再闪窗。
- **会话标签栏浏览器惯例补全**：标签溢出后拖拽排序够不到屏外标签——拖到标签
  栏左右边缘现在自动横滚（rAF 驱动，拖拽中持续生效）；补 Ctrl+Tab /
  Ctrl+Shift+Tab 按展示序循环切换标签（帮助与工具条提示文案同步）；中键点击
  关闭标签；双击标签栏空白处新建标签；溢出时右缘 22px 内容渐隐（mask 实现），
  「右边还有」不再只靠那条细滚动条示意。
- **会话标签过多撑出顶栏**：标签栏同时声明了 `min-width: fit-content` 与
  `max-width: 62%`——CSS 里 min-width 赢过 max-width，标签一多 62% 上限被顶
  穿、整条栏溢出顶栏。现在 min-width 归零让上限生效，可用宽度放宽到 72%
  （向右多填一截空白），溢出时标签栏底部显示 5px 细横向滚动条，鼠标滚轮在
  标签栏上也可直接横滚，激活标签自动滚进可视区。
- **删除/清理会话后上方标签残留**：「清理空会话」批量清理与归档弹窗里的
  单删/批量删都只刷新了侧栏，没收掉打开着的对应标签，上方留下点不开的死
  标签。现在 store 层把被删的会话 id 清单带回来（`removed_ids`），三个入口
  统一经 `closeTabsForSids` 同步收标签；单会话删除的既有联动保持不变。
- **圆桌/团队选择浮层样式打磨**：勾选的成员/总管模型行加持久淡色选中底
  （此前只有悬停变色，勾完谁在名单里看不出来）；勾选框与单选放大到 14px、
  沿主题色 accent；「辩论修订」下拉与行文字基线对齐、聚焦显主题色描边；
  总管模型列表的虚线框收敛变柔和。深浅两套主题同源变量，一起生效。
- **圆桌/团队开关激活态可见**：输入区工具条的圆桌、团队两个开关此前激活后只
  变底色（紫/绿），选了几个成员、是不是 AI 总管全藏在悬停提示里，发送前无法
  一眼确认本条的协作模式。现在激活时图标旁展开状态徽记——「圆桌·自动/圆桌·N」
  「团队·自动/团队·N人/团队·AI总管」（AI 总管优先显示），关闭即收回、工具条
  默认宽度不变；开一个自动关另一个时补轻量提示（「已切换到圆桌，团队已关闭」），
  静默的互斥切换有感知。
- **设置 · 提示词卡片打磨**：删除提示词补二次确认（此前 ✕ 一点就删、不可恢复，
  且紧挨编辑/复制极易误触）；四条常驻帮助文案折进「使用说明」折叠块默认收起，
  列表不再被顶到半屏开外；前 8 条行首加 Alt+1..8 序号徽记（按候选真实顺序标，
  「常用优先」模式下 ≠ 列表顺序，停用项不标），快捷键从背口诀变成看得见；
  停用/启用按钮由「停/启」汉字统一为 ⏸/▷ 图标（与 ⧉ ✎ ✕ 同一风格）；
  内容预览悬停显示全文（列表里截断 60 字符此前无途径看全）。
- **模型服务列表行补删除入口**：删服务此前只能点进详情页、拉到最底部才看到
  「停用/删除」按钮，列表页上没有任何门路。现在行尾（箭头旁）悬停即显 ✕，
  点击走同一套确认弹窗（内置预设 = 停用可恢复，自定义服务 = 彻底删除）。
- **拖动面板分隔条后「鼠标飘动」不再发生**：侧栏宽度/输入区高度/预览区高度/右面板宽度
  四个分隔条共用的 `setupResizer`（app.js）此前 move/up 直接挂 window 且不处理
  `pointercancel`——WebView2 下偶发的取消或丢 up 会让拖拽状态残留，之后不按键移动鼠标也
  持续改布局（表现为拖完边界后界面跟着指针跑）。现在改为：按下即指针捕获
  （`setPointerCapture`，拖出窗口/扫过浮层不丢事件）、`pointercancel` 与
  `lostpointercapture` 强制收尾、无按键的 move 按「up 已丢」就地收尾；move 另经 rAF
  合帧为每帧一次布局写入（预览区高度变化会带动文件树整块重排，逐事件直写会掉帧、
  手柄跟手性差），异常收尾按已应用值落盘，正常收尾仍按松手坐标计算终值。
- **团队成员的并行写协调不再失效**：成员 Agent 此前构造时不带会话 id，写文件领租约的
  owner 是空串，被写租约枢纽按「无归属」放行——多会话各带团队时，成员对其他会话正持有
  的路径直接接管写入，不等待、无冲突注记。现在 `TeamOrchestrator` 接收并透传本会话 id，
  队员写与主会话共用同一租约归属。
- **用户钩子与 Mods 拦截对团队成员生效**：成员 Agent 此前不挂 HookRunner 与 ModManager，
  pre_tool_use 钩子（写盘前最后一道人工闸门）与 Mod 的工具前拦截对队员一律不生效； Mods
  /hooks 热更新也不达成员。现在建队时注入、热更时同步推给各团队成员。
- **团队「交付」补上触发路径**：`done` 终态此前没有任何入口——工单全部完成后用户只能
  「收队」（结果恒为已收队）或等轮次耗尽强制交付。新增 `team.deliver` WS 方法（用户确认
  交付，产出《交付说明》，未完成工单记未尽事项）与团队卡的「交付」按钮。
- **桌面启动不再被装饰性横幅打印炸掉**：后端起身后会往控制台打三句横幅（服务
  已启动 / 局域网 / Tailscale 提示）；以「没有可用控制台句柄」的方式启动（双击
  .pyw 的分离进程、或启动瞬间控制台窗口被关闭）时，rich 的 WriteConsoleW 报
  `OSError 22` 把启动炸成「启动失败」弹窗——服务其实在跑、窗口却永远打不开，
  还会留下一个无窗后端占着端口。现在三句横幅改为打印失败即静默跳过（纯装饰
  不致命）。
- **活跃热力图改月历式：4 行 28 格起步、随用随长、竖向滚动**（记忆地图底栏）：
  原贡献图式（行=周内天、列=周）在窄底栏里只能铺出几列孤格或短短一条，观感差。
  改为列=周一..周日恒 7 列、行=周（旧的在上、新的在下），起步 4 行 28 格，随项目
  使用周数往下长（上限与后端 MAP_HEAT_WEEKS 对齐）；行数超过可视高度后竖向滚动
  看历史，默认停在最新一周；宽度恒定不随面板伸缩。同期修复：① 当天有会话但没
  消耗也点亮最低档——格子深浅此前只看 token，`N 个会话 · 0 tokens` 的天与完全
  无活动同色；② 空格/未到的天淡化融入底色（图例首位同步）；③ 最高档不再单独
  用主题强调色（绿阶里突然插一格蓝像另一类事件），改为文字色加深 dm-c2，六主题
  同 hue 单调变深；④ 窗口内完全没有活动时热力图整块收起，文件足迹与热力图都空
  时整个底栏收起；⑤ 未来天照铺成淡格（整块恒为完整 7×N 方阵，不再缺角）+ 今日
  格描边；⑥ 月历右侧新增同窗口汇总（近 N 周 · 会话 · tokens · 活跃天，前端从
  days 聚合，不动后端），填住底栏右侧空白；⑦ 汇总改弹性一行四项均匀铺开：
  拉宽面板时空白被信息用掉（不再全堆在图例和汇总之间），收窄到装不下时整块
  换行占满整行，不再把首行挤到溢出（出横向滚动条、汇总被裁掉）。
- **飞书渠道子进程事件流测试改为事件驱动等待，消除 CI 偶发失败**：`FeishuChannel`
  新增 `wait_ready()` 就绪信号（`_ready_evt` 与 `connected` 翻真同拍置位、每轮重连先清，
  等到的总是最新一轮的就绪），两条拉真实子进程的事件流用例从「固定 sleep 猜子进程
  什么时候拉起来」改为等就绪信号 + 等回调事件——CI 慢机上两次 spawn（config init +
  event consume）+ 逐行追踪的耗时是本地的数倍，有界盲等必然间歇性等不到。

## 历史版本（0.1.0 – 2.4.1）

2.4.1 及更早的版本条目已于 2026-10-30 整体归档到工作区
`归档/CHANGELOG-历史（0.1.0–2.4.1）.md`（逐字未改，仅搬家）。
本文件仍是变更记录的**唯一事实来源**，只保留 Unreleased 与最近几个版本的明细；
更早的记录在 Git 历史里同样可完整检索。
