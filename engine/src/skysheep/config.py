"""SkySheep 配置：~/.skysheep/config.toml + Provider 预设。

Key 解析顺序：config 中的 api_key → 环境变量（env_key 或 <PROVIDER>_API_KEY）。
密钥不写入项目目录，避免误提交。
"""

from __future__ import annotations

import copy
import logging
import os
import re
import threading
import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from . import instance, secure_store
from .network import ALLOWED_PROXY_SCHEMES, NetworkConfig, build_ssl_context
from .relayconfig import RelayConfig

logger = logging.getLogger("skysheep.config")


class ConfigError(Exception):
    pass


def skysheep_home() -> Path:
    """数据目录：``SKYSHEEP_HOME`` 优先，其次按 ``SKYSHEEP_INSTANCE`` 加后缀。

    实例身份的意义见 :mod:`skysheep.instance`（源码版与安装版并存互不干扰）。
    """
    return instance.data_home()


def config_path() -> Path:
    return skysheep_home() / "config.toml"


def db_path() -> Path:
    return skysheep_home() / "skysheep.db"


# 思考强度档位：auto = 引擎按任务复杂度逐轮实时估档（core/effort.py，在 low/medium/high
# 间升降）；其余档位固定映射到各 Provider 的原生参数
REASONING_EFFORTS = ("auto", "low", "medium", "high")

# 钩子（[hooks]）超时默认值：与 core/hooks.py 的 DEFAULT_TIMEOUT_S 保持一致
DEFAULT_HOOK_TIMEOUT_S = 10.0
REASONING_EFFORT_LABELS = {
    "auto": "自动",
    "low": "低",
    "medium": "中",
    "high": "高",
}


class ProviderConfig(BaseModel):
    # "fake" 仅用于首启向导的「演示模式」：无 Key 也能跑通 Agent 循环
    # （FakeProvider 脚本化回放，见 models/factory.py），不面向真实服务。
    kind: Literal["openai", "anthropic", "fake"] = "openai"
    base_url: str | None = None
    api_key: str | None = None
    env_key: str | None = None
    model: str = ""
    models: list[str] = Field(default_factory=list)  # 已启用的模型列表；model 是当前使用的那个
    max_tokens: int = 8192
    # 该服务的上下文窗口（token）。0 = 用 config.toml 顶层的 context_limit_tokens。
    # 各家窗口差别很大（本地模型常见的只有 8k~32k，云端有 64k/128k/200k），
    # 一刀切会让小窗口模型来不及压缩就撞上限。
    context_limit: int = 0
    # 采样温度。None = 不发送该参数（沿用服务默认，这也是最安全的选择）。
    temperature: float | None = None
    # 该服务的模型是否支持图片输入（多模态）。关掉后贴图/截图会给出可读提示，
    # 而不是把一个看不见的图片塞给纯文本模型换来一句上游报错。
    supports_vision: bool = True
    # 界面显示名（如 "智谱" / "小米 Mimo"）。空 = 直接用配置键名。
    # 只做展示，不参与配置读写；预设自带，自定义服务一般留空。
    label: str = ""
    # 每百万 tokens 单价（元），用于用量统计里的费用估算；0 = 不计价
    price_in: float = 0.0
    price_out: float = 0.0
    # 缓存命中部分的单价（元 / 百万 tokens）。多数服务对命中提示词缓存的输入
    # 收得更便宜（DeepSeek 约 1/10）。0 = 不区分缓存，输入全部按 price_in 计。
    price_cache: float = 0.0
    # 思考强度：auto 按任务复杂度逐轮估档（core/effort.py）；low/medium/high 固定映射
    reasoning_effort: str = "auto"
    # 是否在界面上提供思考强度控件。默认开启：auto 档的估档只对声明支持的服务
    # 实际下发参数，对"其实不支持该参数"的服务也无副作用；若某服务明确不支持，
    # 可在设置里关掉以隐藏控件（避免给出无效选项）。
    supports_reasoning: bool = True
    # HTTP(S) 代理地址（如 http://127.0.0.1:7890）。三态（M19 兑现 CHANGELOG
    # 2.6.1 的承诺；TOML 表达不了 null，靠「键是否存在 + 空串」区分）：
    # None（TOML 里没有 proxy 键，代码默认）= 跟随全局 [network] 代理；
    # ""（设置页清空后显式保存的空串）= 该服务强制直连；
    # 非空 = 只对该服务的 SDK 请求用这个代理，不影响系统其他网络访问。
    proxy: str | None = None

    def effective_context_limit(self, fallback: int) -> int:
        """该服务实际使用的上下文上限：填了用自己的，否则用全局默认。"""
        return self.context_limit if self.context_limit > 0 else fallback


class RoundtableConfig(BaseModel):
    """圆桌功能：多模型并行独立作答 + 主席融合。"""

    max_members: int = Field(default=3, ge=1, le=8)  # 参与成员上限（不含主席）
    member_timeout_s: int = Field(default=180, ge=10)  # 单成员作答超时
    chair_answers: bool = True  # 主席是否也出一份草稿参与融合
    # 额外辩论修订轮数：0=成员只独立作答一轮；1=成员看到彼此草稿后再修订
    # 一轮（token 成本约翻倍，已收敛的成员自动跳过）；上限 2
    debate_rounds: int = Field(default=0, ge=0, le=2)
    # 成员轻上下文：成员只看最近 N 轮历史（0=全量）。主席融合始终吃全量历史，
    # 砍的只是成员侧的输入放大（N 个成员 × 全量历史是圆桌最大的 token 开销）。
    # 需要长程上下文的连续追问任务建议保持全量。
    member_history_turns: int = Field(default=0, ge=0)


class TeamConfig(BaseModel):
    """团队功能：多模型分工协作（一期 · 用户总管 MVP，docs/团队模式设计.md）。

    与圆桌并列的第二种多模型协作：总管拆解目标 → 派工单 → 队员执行 → 验收交付。
    一期总管固定为用户本人，二期起可指定 AI 总管（chat.send 的 director_mode）；
    设置页配置卡三期补（届时读写走 update_config_section）。
    """

    max_members: int = Field(default=3, ge=1, le=8)  # 队员上限（不含总管）
    # 单成员单轮超时：队员干真活（读写文件/跑命令），比圆桌的 180 长
    member_timeout_s: int = Field(default=300, ge=10)
    max_rounds: int = Field(default=40, ge=1)  # 全局轮次上限（总管轮与成员轮合计计入；小会一场计 1）
    redo_limit: int = Field(default=2, ge=0, le=5)  # 单工单打回上限（超限拒绝再打回）
    # 停滞上限（二期，设计 §9）：队员连续 N 轮发言无新工具结果 → 停止自动唤醒，
    # 强制移交总管处置（改派/放弃）。1 起步：0 等于没有这道边界
    stall_limit: int = Field(default=2, ge=1)
    # 无人值守空闲续跑（定时团队，团队模式设计 §14）：定时触发后总管空闲
    # （run_auto_turn 因连续无进展退出）时自动补发续跑指令的次数上限。
    # 0 = 空闲即收队（照常产出《交付说明》与未尽事项）；上限 3 防空转烧 token
    cron_resume_limit: int = Field(default=1, ge=0, le=3)
    # 隔离执行（A1，默认关）：执行型队员跑在各自的 git worktree 分支上，写入不碰主工作区；
    # 每轮完成自动提交到该分支并在频道里提示合并（引擎不自动 merge）。非 git 项目自动退化为共享工作区
    isolated_tasks: bool = False
    # 受控并行唤醒上限：1 = 严格按名册顺序串行（兼容默认）；>1 时当多个成员互不依赖且工作区可隔离
    # （如已开 isolated_tasks、全为只读/顾问型任务、或声明了互不重叠的 scope_paths）时并发执行
    max_parallel_members: int = Field(default=1, ge=1, le=8)


class AdversarialConfig(BaseModel):
    """对抗功能：四角色流水线审查（docs/对抗模式设计.md）。

    与圆桌（并行作答融合）、团队（分工协作）并列的第三种多模型协作：
    发现者穷尽扫描 → 调查员对抗验证 → 建议者给修复方案 → 裁判终审报告。
    不对称激励（发现者宁滥勿缺、调查员力求推翻）让噪音在流水线里被物理
    过滤，不靠提示词自律；纯文本协作，全程不传工具表、不经权限门。
    """

    max_findings: int = Field(default=20, ge=1, le=100)  # 单场候选问题上限（超出截断并提示）
    role_timeout_s: int = Field(default=300, ge=10)  # 单角色单次调用超时（裁判自动加倍）


class AgentConfig(BaseModel):
    """Agent 循环级行为（config.toml [agent]）。"""

    drift_check_steps: int = Field(default=6, ge=0, le=100)
    # 空闲会话后台子代理完成自动唤醒续轮（所有已派任务收尾且当前会话空闲时汇报汇总）
    idle_wake_subagents: bool = True
    # 轮次执行轨迹落盘（.skysheep/traces/<session_id>.jsonl，受单文件体积上限约束）
    trace_turns: bool = True
    # MCP 工具数超过阈值时自动启用延迟加载（search_tools 按需激活完整 schema；0 = 禁用）
    mcp_defer_threshold: int = Field(default=8, ge=0, le=200)


class RoutingConfig(BaseModel):
    """模型自动分层路由（A3，config.toml [routing]）。

    按任务复杂度把一轮对话交给不同档位的模型：寒暄 / 翻译 / 格式整理这类
    轻活走「轻量模型」，调试 / 架构 / 多步作业走「主力模型」（可选），
    中间档继续用会话当前模型。复杂度信号复用思考强度自动档的
    core/effort.estimate_effort，不额外发请求、不额外花 token。

    安全阀：默认关；只在本会话没有会话级模型覆盖时生效（用户在下拉里
    手动选过模型 = 用户的决定优先，路由不碰）；团队 / 圆桌 / 对抗这些
    多模型协作轮完全不参与路由（成员各自的模型由模板决定）。
    """

    enabled: bool = False
    light_provider: str = ""
    light_model: str = ""
    heavy_provider: str = ""
    heavy_model: str = ""


class UsagePriceEntry(BaseModel):
    """单项价目（元 / 百万 tokens）：0 = 该项不计价。"""

    price_in: float = Field(default=0.0, ge=0)
    price_out: float = Field(default=0.0, ge=0)
    price_cache: float = Field(default=0.0, ge=0)


class UsagePricingConfig(BaseModel):
    """协作成本看板的价目（config.toml [usage_pricing]）。

    供 usage.collab_report（用量页「协作成本」卡）把 token 用量折算成估算
    费用；与模型服务详情页的 [providers.*].price_*（usage.stats 用）相互
    独立、互不影响。三项默认价全 0 = 不计价，界面只展示 token。
    providers 子表按服务名覆盖默认价（[usage_pricing.providers.deepseek]），
    未覆盖的服务回退默认价；界面只编辑默认价，按服务覆盖走 config.toml。
    """

    price_in: float = Field(default=0.0, ge=0)
    price_out: float = Field(default=0.0, ge=0)
    price_cache: float = Field(default=0.0, ge=0)
    providers: dict[str, UsagePriceEntry] = Field(default_factory=dict)


class CronConfig(BaseModel):
    """定时任务（cron_tasks）的全局行为。

    system_schedule：系统级定时调度总开关（默认关）。开启后，应用内新建/
    修改/删除定时任务会同步注册/重建/注销对应的 Windows 计划任务
    （schtasks，任务名 `SkySheepCron-<任务id>`，见 core/system_schedule.py），
    到点由系统直接拉起 `python -m skysheep.cli.app cron-run <任务id>` 独立
    执行，不依赖 SkySheep 在运行；关闭（默认）时定时任务照旧只在应用内调度。
    """

    system_schedule: bool = False


class WebSearchConfig(BaseModel):
    """联网搜索（web_search 工具）的服务商配置。

    provider = auto | bocha | tavily | zhipu | custom；auto 按顺序尝试：
    智谱（复用模型服务的 Zhipu Key，零配置）→ 博查（BOCHA_API_KEY）→ Tavily。
    custom 需自填 base_url 指向自建搜索服务（SearXNG 或任意 REST 接口），
    key 可留空（SearXNG 默认无需鉴权）。
    """

    provider: str = "auto"
    api_key: str = ""
    env_key: str = ""
    base_url: str = ""


class ImageGenConfig(BaseModel):
    """AI 画图（generate_image 工具）的服务商配置。

    provider = auto | zhipu | siliconflow | custom；auto 优先智谱再硅基流动，
    复用模型服务里已配置的 Key。custom 需要自填 base_url（OpenAI 兼容
    /images/generations）。
    """

    provider: str = "auto"
    api_key: str = ""
    env_key: str = ""
    base_url: str = ""
    model: str = ""


class SpeechConfig(BaseModel):
    """语音输入（麦克风转文字）的服务商配置。

    provider = auto | openai | zhipu | siliconflow | custom；openai 档兼容任何
    OpenAI 协议的 /audio/transcriptions（如 OpenAI、硅基流动 SenseVoice、本地
    faster-whisper 服务等），custom 需自填 base_url。

    auto 优先复用已配置 Key 的同协议服务（智谱 GLM-ASR → 硅基流动 SenseVoice），
    都配不出时语音按钮会提示去设置里填 Key——与联网搜索/画图的“未配置就给指引”
    一致，不静默失败。
    """

    provider: str = "auto"
    api_key: str = ""
    env_key: str = ""
    base_url: str = ""
    model: str = ""
    language: str = "zh"  # 传给转写接口的语言提示；空串 = 自动


class ServerConfig(BaseModel):
    """本地服务绑定、局域网与远程（Tailscale）访问。

    lan=True 时服务绑定 0.0.0.0，手机/局域网设备凭 token 访问；
    tailscale=True 时同样绑定 0.0.0.0，但 HTTP 层只放行本机与 Tailscale
    网段（100.64.0.0/10 及其 IPv6 ULA），手机登录同一 tailnet 即可跨网络访问；
    token 为空时在首次启用时自动生成。默认关闭（只听 127.0.0.1）。
    """

    lan: bool = False
    tailscale: bool = False
    token: str = ""
    # 固定服务端口（0 = 每次启动随机选空闲端口，默认）。已安装的 PWA 在安装时
    # 把首次的 origin（含端口）固化进 start_url：端口随机时桌面一重启地址就变，
    # 手机图标打开即死链——要装 PWA / 长期使用固定地址，先在这里固定端口
    # （设置 · 手机控制，或启动参数 --port，参数优先于配置）。
    port: int = Field(default=0, ge=0, le=65535)


class ChannelsConfig(BaseModel):
    """聊天软件渠道总配置。

    platforms 是「平台名 → 扁平配置 dict」，不建固定子模型：平台是开放集合
    （飞书 / 微信 / 钉钉 / …），且每个平台的专属字段不同（飞书是 app_id +
    app_secret，微信是扫码换来的 bot_token，其它平台可能是单个 token）。
    扁平结构在 TOML 里读写都自然：

        [channels.platforms.feishu]
        enabled = true
        allowed_ids = ["ou_xxx"]
        app_id = "cli_xxx"
        app_secret = "…"

    加新平台只改 channels.ADAPTERS，不动配置模型。

    approve_timeout：审批等待秒数。**这个值必须有**——respond_permission 对已
    失效的 request_id 返回 False，不超时兜底会让 Agent 永久挂起。
    """

    approve_timeout: int = Field(default=120, ge=10, le=3600)
    # 权限请求发生时推一条渠道提醒（默认关）。**只提醒、不审批**：卡片里没有
    # 放行/拒绝按钮，决策永远回桌面端经 PermissionGate 做——渠道凭据泄露不会
    # 因此多出「远程批命令」的能力。关掉时桌面会话的权限等待对渠道完全静默。
    permission_push: bool = False
    platforms: dict[str, dict] = Field(default_factory=dict)


class MemoryMaintenanceConfig(BaseModel):
    """定期自动整理记忆：后台按周期用当前模型通读记忆文件，合并重复、
    清理过时条目。全局记忆（memory.md）与项目记忆（AGENTS.md）各自有
    开关，共用一个周期；整理前自动备份原件（.bak）。"""

    global_enabled: bool = True
    project_enabled: bool = True
    interval_hours: int = Field(default=168, ge=1, le=8760)


class MemoryMapConfig(BaseModel):
    """记忆地图：项目演化的可视化（时间线 + 主题图谱）。

    auto_digest 是「自动生成演化摘要」的总开关，默认关——每次生成都是一次
    真实的模型调用。开启后由记忆整理巡检顺带检查：某项目距上次摘要超过
    24 小时且新增会话达标时，后台补一次生成（手动按钮不受此开关约束）。
    """

    auto_digest: bool = False


class RetentionConfig(BaseModel):
    """数据保留策略：只进不出目录的过期清理（设置 · 关于 · 数据管理）。

    天数按类别各自设置，``0 = 该类关闭自动清理``；上限 3650（约 10 年，
    防手滑写天文数字）。清理对象与默认值见
    ``server/backend_parts/data_retention.py``（截图副本 / 隔离区 /
    子代理报告各 30 天；备份与日志有自己的滚动保留，不归这管）。
    """

    screenshots_days: int = Field(default=30, ge=0, le=3650)
    quarantine_days: int = Field(default=30, ge=0, le=3650)
    reports_days: int = Field(default=30, ge=0, le=3650)


class ArchiveConfig(BaseModel):
    """会话自动归档（设置 · 归档管理）。

    auto_archive 打开后定时扫描：最后活动（updated_at）早于 auto_after_days
    天的未归档会话自动归档；置顶与正在运行/打开的会话不受影响（扫描侧
    排除，见 ``server/backend_parts/archive_mgmt.py``）。只动 archived 标记，
    不删任何数据，归档后可随时在 设置 · 归档管理 恢复。
    """

    auto_archive: bool = False
    auto_after_days: int = Field(default=14, ge=1, le=3650)


class FactoryConfig(BaseModel):
    """工厂（跨项目自动化观战，第三顶层视图）的配置。

    enabled：关闭后隐藏左侧导航入口（已打开的视图仍可用，改动热生效）。
    demo：没有真实产线时播放「样板厂」演示场景——数据只在内存，永不写库、
    永不触发运行（见 static/app-factory.js）。ambient：昼夜天色。
    weather / weather_location：现实天气（默认关）——填城市名才联网，城市名只
    用于地理编码取经纬度；关闭时一次网络请求都不发。history_keep / history_days：
    运行账本（automation_runs）的保留条数与天数，启动与每 100 次插入各清一次，
    进行中的行永不清理。max_packages：场景同屏最多包裹数（超出折叠为「+N」）。

    无人值守兜底三项（观战台要敢把产线开多的前提）：
    - run_timeout_minutes：单次运行硬超时（分钟，0 = 不限）。超时按失败收尾并
      释放占用位——没有它，一条挂在流式/网络上的运行会永远显示「运行中」；
    - max_parallel_runs：定时任务同时在跑的上限（与编排节点的 3 路口径一致）。
      超出的到点任务留在队列里，下一次扫描（20 秒后）再接，HUD 的「排队」是
      这个数字加编排待运行节点；
    - alert_after_failures：连续失败多少次推一条告警（0 = 不推）。同一条产线
      每天最多一条，宁可迟一点也不要淹人。
    """

    enabled: bool = True
    demo: bool = True
    ambient: bool = True
    weather: bool = False
    weather_location: str = Field(default="", max_length=80)
    history_keep: int = Field(default=2000, ge=100, le=100000)
    history_days: int = Field(default=30, ge=1, le=3650)
    max_packages: int = Field(default=60, ge=10, le=300)
    machine_limit: int = Field(default=6, ge=1, le=12)
    label_limit: int = Field(default=40, ge=10, le=80)
    run_timeout_minutes: int = Field(default=60, ge=0, le=1440)
    max_parallel_runs: int = Field(default=3, ge=1, le=20)
    alert_after_failures: int = Field(default=3, ge=0, le=50)


class ShellConfig(BaseModel):
    """命令执行（run_command）的沙箱配置。

    job_containment：Windows 上把 run_command 拉起的子进程纳入 Job Object
    进程遏制（security/sandbox_win.py）——命令结束/超时一次终止整棵树，
    引擎退出由 kill-on-close 兜底，后台常驻进程不再残留孤儿。默认开；
    个别命令与遏制机制冲突时可设 false 退回旧行为。这是进程遏制，
    不是完整安全沙箱。

    sandbox_level：沙箱档位（二期），只在 Windows 且 job_containment 开启时
    生效（总开关关闭 = 不沙箱，另开档位不会把它复活）：

    - ``"job"``（默认）：一期现状，只做 Job Object 进程遏制；
    - ``"restricted"``：在 Job Object 之上叠加受限令牌——剥离全部特权
      （DISABLE_MAX_PRIVILEGE）+ 低完整性（S-1-16-4096）。**仅当引擎以
      管理员（提权）运行时可用**：令牌启动需持有 SeAssignPrimaryToken-
      Privilege，普通用户态引擎会自动降回 job-only 并附「受限令牌未生效」
      注记（真机实测）。代价：低完整性子进程写不了中完整性对象，而用户
      目录/项目文件默认就是中完整性，**写文件的命令（安装、构建产物落盘
      等）会失败**——这是限制的一部分，不是故障。构建/安装类命令多的人
      留在默认档。非 Windows 或令牌任一步失败同样自动降回 job-only，
      记日志并附注记。

    其他取值按 ``"job"`` 处理（安全方向回退，不报错）。
    """

    job_containment: bool = True
    sandbox_level: str = "job"


class SearchConfig(BaseModel):
    """内容搜索（grep 工具）的可选加速。

    use_ripgrep：检测到本机 rg（ripgrep）且搜索模式为纯 ASCII 时自动用 rg
    提速大仓库搜索；关闭或 rg 不可用（含 rg 执行失败）一律回退内置纯
    Python 实现，缺省语义零变化。默认开。
    """

    use_ripgrep: bool = True


class SkySheepConfig(BaseModel):
    default: str = "deepseek"
    max_iterations: int = Field(default=0, ge=0, le=200)
    context_limit_tokens: int = Field(default=1_000_000, ge=4_000)
    compaction_keep_recent: int = Field(default=8, ge=2)
    # 自动压缩总开关（默认开）：占用达到 compaction_trigger 时自动把旧历史
    # 换成摘要。关掉后只在手动 /compact 时压缩——想自己完全掌控压缩时机的
    # 用户用（此时超窗的报错提示里已有 /compact 指引兜底）。
    compaction_auto: bool = True
    # 压缩触发比例：上下文占用达到上限的这个比例就自动压缩（默认 0.9）。
    # 顶满 100% 才压缩，容易在「快要压缩时」撞上上游 400 拒绝，前面迭代的
    # 费用全部作废；提前留出余量，压缩本身也有更大的操作空间。
    compaction_trigger: float = Field(default=0.9, ge=0.5, le=0.98)
    subagent_enabled: bool = True
    subagent_max_iterations: int = Field(default=25, ge=1, le=100)
    # 后台子代理并发上限：同时跑的分身数（防模型一口气派大量任务烧钱）
    subagent_max_concurrent: int = Field(default=3, ge=1, le=8)
    # 只允许工具访问工作目录内的路径（默认关：开着就没法处理目录外的文件）。
    # 只读工具是自动放行的，这个开关是"只看当前项目"的一键闸门。
    restrict_to_workdir: bool = False
    # 电脑控制工具（screenshot/mouse/keyboard/window/clipboard）总开关，默认关：
    # 普通用户用不到，收起入口可以缩小攻击面、降低杀软误报概率。需要时在
    # 设置 · 远程控制 里打开，热生效。
    computer_control: bool = False
    # 浏览器控制工具（browser：用系统浏览器打开网址/搜索）总开关，默认关，
    # 与电脑控制同一安全姿态；打开后 Agent 可把网页/搜索结果展示给用户看。
    browser_control: bool = False
    # 内置浏览器忽略 HTTPS 证书校验（设置 · 浏览器控制），默认关。只影响浏览器：
    # 应用窗口与右侧预览面板（WebView2，改动重启后生效）与无头 Edge（web_page，
    # 关掉实例后下次动作即生效）；网页抓取 / 模型请求走 [network] 的自签 CA，不受它影响。
    browser_ignore_cert: bool = False
    # 每日 token 预算护栏：当天累计输入+输出超过该值后拒绝发送新消息（0 = 不限制）。
    # 面向"怕烧钱"的普通用户；用量统计（usage_log）是现成的数据源。
    daily_token_budget: int = Field(default=0, ge=0)
    # 单轮 token 上限：单次请求的估算体积（历史+新消息）超过即拒绝发送（0 = 不限制）。
    # 是每日预算的前置防线：防「一轮就烧掉全天额度」。估算偏保守。
    turn_token_budget: int = Field(default=0, ge=0)
    # 权限确认等待上限（秒）：前端弹出确认卡后，超过这个时间没有决策就按拒绝
    # 处理并继续本轮（0 = 一直等，保持旧行为）。面向「点完发送就去干别的」的
    # 场景——否则一个被遗忘的确认卡会让会话永远卡在等待中。
    permission_timeout_s: int = Field(default=0, ge=0, le=3600)
    # 备用模型：主模型调用持续失败时自动切换的「服务名:模型名」（空 = 不启用）。
    # 格式 "provider:model"，如 "zhipu:glm-5.3"。仅对 openai/anthropic 真实服务生效。
    fallback_model: str = ""
    # 归档自动记忆：会话归档后后台用当前模型提炼持久事实写进用户记忆
    # （memory.md），默认开。这是「越用越懂你」的正向能力，总闸给在意
    # 额外模型调用或不想被打扰的用户；开关在 设置 · 全局记忆。
    memory_digest: bool = True
    memory_maintenance: MemoryMaintenanceConfig = Field(default_factory=MemoryMaintenanceConfig)
    memory_map: MemoryMapConfig = Field(default_factory=MemoryMapConfig)
    # 协作成本看板的价目（[usage_pricing]）：usage.collab_report 折算费用用，
    # 默认价全 0 = 不计价（界面只展示 token）。
    usage_pricing: UsagePricingConfig = Field(default_factory=UsagePricingConfig)
    retention: RetentionConfig = Field(default_factory=RetentionConfig)
    archive: ArchiveConfig = Field(default_factory=ArchiveConfig)
    factory: FactoryConfig = Field(default_factory=FactoryConfig)
    roundtable: RoundtableConfig = Field(default_factory=RoundtableConfig)
    team: TeamConfig = Field(default_factory=TeamConfig)
    adversarial: AdversarialConfig = Field(default_factory=AdversarialConfig)
    routing: RoutingConfig = Field(default_factory=RoutingConfig)
    relay: RelayConfig = Field(default_factory=RelayConfig)
    cron: CronConfig = Field(default_factory=CronConfig)
    websearch: WebSearchConfig = Field(default_factory=WebSearchConfig)
    imagegen: ImageGenConfig = Field(default_factory=ImageGenConfig)
    speech: SpeechConfig = Field(default_factory=SpeechConfig)
    server: ServerConfig = Field(default_factory=ServerConfig)
    channels: ChannelsConfig = Field(default_factory=ChannelsConfig)
    shell: ShellConfig = Field(default_factory=ShellConfig)
    search: SearchConfig = Field(default_factory=SearchConfig)
    # Agent 循环级行为（[agent]）：计划锚点自检间隔等
    agent: AgentConfig = Field(default_factory=AgentConfig)
    # 全局出网设置（[network]）：代理 / 绕行名单 / 自签 CA。
    # 与 ProviderConfig.proxy 的分工见 network.py 的模块 docstring：
    # 这里是整台应用的出网口径，ProviderConfig.proxy 是单服务覆盖。
    network: NetworkConfig = Field(default_factory=NetworkConfig)
    providers: dict[str, ProviderConfig] = Field(default_factory=dict)


# 内置预设：按「默认」页签的展示顺序排列（Anthropic → 小米 Mimo）。
# label 是界面显示名；配置键保持 ASCII 稳定标识（老配置里的 [providers.deepseek] 等段落
# 升级后继续生效）。此前预设里的 openrouter / siliconflow 已移出：老用户配置过的条目
# 会按自定义服务保留（配置原样、Key 不丢），只是挪到「自定义」页签。
PRESETS: dict[str, ProviderConfig] = {
    "anthropic": ProviderConfig(
        kind="anthropic",
        env_key="ANTHROPIC_API_KEY",
        model="claude-opus-5",
        supports_reasoning=True,  # 映射为 thinking.budget_tokens
        label="Anthropic",
    ),
    "openai": ProviderConfig(
        kind="openai",
        base_url="https://api.openai.com/v1",
        env_key="OPENAI_API_KEY",
        model="gpt-5",
        label="OpenAI",
    ),
    "google": ProviderConfig(
        kind="openai",  # Gemini 的 OpenAI 兼容端点
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        env_key="GEMINI_API_KEY",
        model="gemini-3.1-pro",
        label="Google",
    ),
    "xai": ProviderConfig(
        kind="openai",
        base_url="https://api.x.ai/v1",
        env_key="XAI_API_KEY",
        model="grok-4",
        label="xAI",
    ),
    "minimax": ProviderConfig(
        kind="openai",
        base_url="https://api.minimaxi.com/v1",
        env_key="MINIMAX_API_KEY",
        model="MiniMax-M2.1",
        label="MiniMax",
    ),
    "deepseek": ProviderConfig(
        kind="openai",
        base_url="https://api.deepseek.com",
        env_key="DEEPSEEK_API_KEY",
        model="deepseek-chat",
        supports_reasoning=True,  # deepseek-reasoner 等型号认 reasoning_effort
        label="Deepseek",
    ),
    "zhipu": ProviderConfig(
        kind="openai",
        base_url="https://open.bigmodel.cn/api/paas/v4",
        env_key="ZHIPUAI_API_KEY",
        model="glm-5.3",
        label="智谱",
    ),
    "moonshot": ProviderConfig(
        kind="openai",
        base_url="https://api.moonshot.cn/v1",
        env_key="MOONSHOT_API_KEY",
        model="kimi-k3",
        label="Kimi",
    ),
    "qwen": ProviderConfig(
        kind="openai",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        env_key="DASHSCOPE_API_KEY",
        model="qwen3-max",
        label="Qwen",
    ),
    "mimo": ProviderConfig(
        kind="openai",
        base_url="https://api.xiaomimimo.com/v1",
        env_key="MIMO_API_KEY",
        model="MiMo-V2.5-Pro",
        label="小米 Mimo",
    ),
}

# 预设服务的「注册/控制台」入口：首启向导里引导新用户去拿 API Key。
# 只做展示链接，不参与任何请求逻辑。
PRESET_SIGNUP_URLS: dict[str, str] = {
    "anthropic": "https://console.anthropic.com/settings/keys",
    "openai": "https://platform.openai.com/api-keys",
    "google": "https://aistudio.google.com/apikey",
    "xai": "https://console.x.ai/",
    "minimax": "https://platform.minimaxi.com/",
    "deepseek": "https://platform.deepseek.com/",
    "zhipu": "https://open.bigmodel.cn/",
    "moonshot": "https://platform.moonshot.cn/",
    "qwen": "https://bailian.console.aliyun.com/?apiKey=1",
    "mimo": "https://platform.xiaomimimo.com/",
}


def _clamp_int(raw: dict, key: str, default: int, lo: int, hi: int | None = None) -> int:
    """读一个整数配置并夹到合法区间（安全审查 M13）。

    手改 config.toml 写越界（或写成非数字）时，旧实现只做 int() 转换，
    越界值直接送进 pydantic 校验 → 启动就炸在 ValidationError 上，用户
    只能去手改文件才能恢复。这里夹回合法区间，越界时按边界值生效。
    """
    try:
        val = int(raw.get(key, default))
    except (TypeError, ValueError):
        return default
    if hi is not None:
        val = min(hi, val)
    return max(lo, val)


def _validation_error_text(e: ValidationError) -> str:
    """把 pydantic 校验错误压成「字段: 原因」的短句（最多三条）。"""
    parts = []
    for err in e.errors()[:3]:
        loc = ".".join(str(p) for p in err.get("loc", ()))
        msg = str(err.get("msg", ""))
        parts.append(f"{loc} {msg}" if loc else msg)
    return "；".join(parts) or str(e)


def _build_section_model(model_cls: type[BaseModel], data: dict, label: str):
    """把 config.toml 小节灌进 pydantic 模型；值类型写错转带中文指引的 ConfigError。

    M13 的口径是「手改 config.toml 不炸启动」：顶层标量有 _clamp_int 一类夹取，
    走 model_cls(**...) 的小节此前没有同款保护——已知字段的值类型写错（如
    models = "x"，应为数组）会以裸 ValidationError 炸穿 load_config()，调用方
    的 except ConfigError 接不住，用户只能看到一屏英文堆栈。这里统一转成点名
    小节与字段的 ConfigError；未知键依旧忽略（与 pydantic 默认一致，向前兼容
    旧文件）。
    """
    filtered = {k: v for k, v in data.items() if k in model_cls.model_fields}
    try:
        return model_cls(**filtered)
    except ValidationError as e:
        raise ConfigError(
            f"config.toml 的 [{label}] 小节有误（{_validation_error_text(e)}）；"
            "请修正对应字段的值类型，或删除该小节恢复默认"
        ) from e


def _provider_is_usable(name: str, pc: ProviderConfig) -> bool:
    """启动时能否直接构造出 provider：演示模式，或已能取到 API Key（含环境变量）。"""
    return pc.kind == "fake" or resolve_api_key(name, pc) is not None


def _pick_fallback_default(providers: dict[str, ProviderConfig]) -> str:
    """默认服务悬空时的兜底：先挑真能用的，其次 deepseek，最后列表第一项。

    只按「在列表里」挑会把默认落到 PRESETS 排第一的 anthropic——它通常没填 Key，
    启动构建直接报缺 Key，界面显示「还没有可用的模型服务」，哪怕别的服务早就
    配好了 Key（用户当前的服务列表里只有内置预设 + 一个配好的自定义服务）。
    """
    if "deepseek" in providers and _provider_is_usable("deepseek", providers["deepseek"]):
        return "deepseek"
    for name, pc in providers.items():
        if _provider_is_usable(name, pc):
            return name
    if "deepseek" in providers:
        return "deepseek"
    return next(iter(providers), "deepseek")


def load_config() -> SkySheepConfig:
    """读取 config.toml 并与预设合并（文件条目按字段覆盖预设）。

    config 里的 disabled_providers 列出"从列表里删掉"的服务；内置预设删掉后
    仍然每次都会合并回来，所以必须先合并再按名单剔除。
    """
    merged = {k: v.model_copy() for k, v in PRESETS.items()}
    default = "deepseek"
    max_iterations = 0
    disabled: list[str] = []
    roundtable = RoundtableConfig()
    team = TeamConfig()
    adversarial = AdversarialConfig()
    routing = RoutingConfig()
    relay = RelayConfig()
    agent = AgentConfig()
    cron = CronConfig()
    websearch = WebSearchConfig()
    imagegen = ImageGenConfig()
    speech = SpeechConfig()
    server = ServerConfig()
    channels = ChannelsConfig()
    memory_maintenance = MemoryMaintenanceConfig()
    memory_map = MemoryMapConfig()
    retention = RetentionConfig()
    usage_pricing = UsagePricingConfig()
    archive = ArchiveConfig()
    factory = FactoryConfig()
    shell = ShellConfig()
    search = SearchConfig()
    network = NetworkConfig()
    raw = {}
    p = config_path()
    with _CONFIG_LOCK:
        if p.exists():
            try:
                with open(p, "rb") as f:
                    raw = tomllib.load(f)
            except Exception as e:
                raise ConfigError(f"failed to parse {p}: {e}") from e
            # 先做一次性明文→加密迁移（对刚解析、还没解密的 raw 判断，配置已是
            # 加密形态时零写盘），再就地解密 dpapi: 前缀的凭据值——值要送进
            # Provider，解不开必须置空，绝不让密文本体被当成 Key 用
            _migrate_plaintext_secrets(p, raw)
            _decrypt_secret_values(raw, keep_on_failure=False)
    if raw:
        default = raw.get("default", default)
        # 手改配置越界/写成非数字时夹回合法区间（区间与下方 SkySheepConfig 的
        # Field 约束一致），别让启动炸在 pydantic 校验上——安全审查 M13
        max_iterations = _clamp_int(raw, "max_iterations", max_iterations, 0, 200)
        context_limit = _clamp_int(raw, "context_limit_tokens", 1_000_000, 4_000)
        keep_recent = _clamp_int(raw, "compaction_keep_recent", 8, 2)
        try:
            compaction_trigger = min(0.98, max(0.5, float(raw.get("compaction_trigger", 0.9))))
        except (TypeError, ValueError):
            compaction_trigger = 0.9
        compaction_auto = bool(raw.get("compaction_auto", True))
        sub_enabled = bool(raw.get("subagent_enabled", True))
        sub_iters = _clamp_int(raw, "subagent_max_iterations", 25, 1, 100)
        sub_conc = _clamp_int(raw, "subagent_max_concurrent", 3, 1, 8)
        restrict_workdir = bool(raw.get("restrict_to_workdir", False))
        computer_control = bool(raw.get("computer_control", False))
        browser_control = bool(raw.get("browser_control", False))
        browser_ignore_cert = bool(raw.get("browser_ignore_cert", False))
        daily_budget = _clamp_int(raw, "daily_token_budget", 0, 0)
        turn_budget = _clamp_int(raw, "turn_token_budget", 0, 0)
        permission_timeout = _clamp_int(raw, "permission_timeout_s", 0, 0, 3600)
        fallback_model = str(raw.get("fallback_model", "") or "")
        memory_digest = bool(raw.get("memory_digest", True))
        disabled = [str(n) for n in (raw.get("disabled_providers") or [])]
        rt_raw = raw.get("roundtable")
        if isinstance(rt_raw, dict):
            roundtable = _build_section_model(RoundtableConfig, rt_raw, "roundtable")
        team_raw = raw.get("team")
        if isinstance(team_raw, dict):
            team = _build_section_model(TeamConfig, team_raw, "team")
        adv_raw = raw.get("adversarial")
        if isinstance(adv_raw, dict):
            adversarial = _build_section_model(AdversarialConfig, adv_raw, "adversarial")
        routing_raw = raw.get("routing")
        if isinstance(routing_raw, dict):
            routing = _build_section_model(RoutingConfig, routing_raw, "routing")
        relay_raw = raw.get("relay")
        if isinstance(relay_raw, dict):
            relay = _build_section_model(RelayConfig, relay_raw, "relay")
        agent_raw = raw.get("agent")
        if isinstance(agent_raw, dict):
            agent = _build_section_model(AgentConfig, agent_raw, "agent")
        cron_raw = raw.get("cron")
        if isinstance(cron_raw, dict):
            cron = _build_section_model(CronConfig, cron_raw, "cron")
        secs = {
            name: (
                _build_section_model(model_cls, raw[name], name)
                if isinstance(raw.get(name), dict)
                else model_cls()
            )
            for name, model_cls in (
                ("websearch", WebSearchConfig),
                ("imagegen", ImageGenConfig),
                ("speech", SpeechConfig),
                ("server", ServerConfig),
                ("memory_maintenance", MemoryMaintenanceConfig),
                ("memory_map", MemoryMapConfig),
                ("retention", RetentionConfig),
                ("archive", ArchiveConfig),
                ("factory", FactoryConfig),
                ("shell", ShellConfig),
                ("search", SearchConfig),
            )
        }
        websearch = secs["websearch"]
        imagegen = secs["imagegen"]
        speech = secs["speech"]
        server = secs["server"]
        memory_maintenance = secs["memory_maintenance"]
        memory_map = secs["memory_map"]
        retention = secs["retention"]
        archive = secs["archive"]
        factory = secs["factory"]
        shell = secs["shell"]
        search = secs["search"]
        # [network] 单独读，不并进上面的 section 元组：那个循环靠链式
        # if/elif 逐项赋值、末尾 else 兜底给 server，追加成员容易落错变量。
        net_raw = raw.get("network")
        if isinstance(net_raw, dict):
            network = _build_section_model(NetworkConfig, net_raw, "network")
        up_raw = raw.get("usage_pricing")
        if isinstance(up_raw, dict):
            usage_pricing = _build_section_model(UsagePricingConfig, up_raw, "usage_pricing")
        channels = _load_channels(raw.get("channels"))
        for name, section in (raw.get("providers") or {}).items():
            if not isinstance(section, dict):
                continue
            if name in merged:
                data = merged[name].model_dump()
                data.update({k: v for k, v in section.items() if v is not None})
                merged[name] = _build_section_model(ProviderConfig, data, f"providers.{name}")
            else:
                merged[name] = _build_section_model(ProviderConfig, section, f"providers.{name}")
    else:
        context_limit = 1_000_000
        keep_recent = 8
        compaction_trigger = 0.9
        compaction_auto = True
        sub_enabled = True
        sub_iters = 25
        sub_conc = 3
        restrict_workdir = False
        computer_control = False
        browser_control = False
        browser_ignore_cert = False
        daily_budget = 0
        turn_budget = 0
        permission_timeout = 0
        fallback_model = ""
        memory_digest = True
    for name in disabled:
        merged.pop(name, None)
    # 老配置只有 model 没有 models：把当前模型视为已启用列表的首个成员
    for pc in merged.values():
        if not pc.models and pc.model:
            pc.models = [pc.model]
        if not pc.model and pc.models:
            pc.model = pc.models[0]
    # default 必须落在可用列表里：被删掉或写错名字都不能让启动时的 provider 构建炸掉
    if default not in merged:
        default = _pick_fallback_default(merged)
    try:
        return SkySheepConfig(
            default=default,
            max_iterations=max_iterations,
            context_limit_tokens=context_limit,
            compaction_keep_recent=keep_recent,
            compaction_trigger=compaction_trigger,
            compaction_auto=compaction_auto,
            subagent_enabled=sub_enabled,
            subagent_max_iterations=sub_iters,
            subagent_max_concurrent=max(1, min(8, sub_conc)),
            restrict_to_workdir=restrict_workdir,
            computer_control=computer_control,
            browser_control=browser_control,
            browser_ignore_cert=browser_ignore_cert,
            daily_token_budget=daily_budget,
            turn_token_budget=turn_budget,
            permission_timeout_s=permission_timeout,
            fallback_model=fallback_model,
            memory_digest=memory_digest,
            memory_maintenance=memory_maintenance,
            memory_map=memory_map,
            retention=retention,
            usage_pricing=usage_pricing,
            archive=archive,
            factory=factory,
            roundtable=roundtable,
            team=team,
            adversarial=adversarial,
            routing=routing,
            relay=relay,
            agent=agent,
            cron=cron,
            websearch=websearch,
            imagegen=imagegen,
            speech=speech,
            server=server,
            channels=channels,
            shell=shell,
            search=search,
            network=network,
            providers=merged,
        )
    except ValidationError as e:
        # 顶层字段大多已被夹取/归一，这里是兜底（如 default 写成了数字漏过归一）
        raise ConfigError(
            f"config.toml 顶层字段有误（{_validation_error_text(e)}）；"
            "请修正或删除对应行恢复默认"
        ) from e


def set_advanced_settings_in_config(
    *,
    max_iterations: int | None = None,
    context_limit_tokens: int | None = None,
    compaction_keep_recent: int | None = None,
    compaction_trigger: float | None = None,
    compaction_auto: bool | None = None,
    restrict_to_workdir: bool | None = None,
    computer_control: bool | None = None,
    browser_control: bool | None = None,
    browser_ignore_cert: bool | None = None,
    daily_token_budget: int | None = None,
    turn_token_budget: int | None = None,
    permission_timeout_s: int | None = None,
    fallback_model: str | None = None,
    memory_digest: bool | None = None,
    system_schedule: bool | None = None,
    job_containment: bool | None = None,
    sandbox_level: str | None = None,
    use_ripgrep: bool | None = None,
) -> None:
    """写入「高级」设置（config.toml 顶层与 [cron] / [shell] / [search] 段；None 表示该项不动）。

    system_schedule / job_containment / sandbox_level 是设置 · 高级页
    「安全与后台」卡的三个开关（定时调度总开关、命令沙箱遏制、沙箱级别），
    分别落 [cron] 与 [shell] 段；非法的 sandbox_level 在入口报错（读取侧
    对未知值按 "job" 处理，见 ShellConfig）。use_ripgrep 是内容搜索的
    ripgrep 可选加速开关，落 [search] 段（目前只有配置写入通道，设置页
    暂无对应控件）。
    """
    if max_iterations is not None and not 0 <= int(max_iterations) <= 200:
        raise ConfigError("主循环最大轮数要在 0–200 之间（0 = 不限制）")
    if context_limit_tokens is not None and not 4_000 <= int(context_limit_tokens) <= 2_000_000:
        raise ConfigError("上下文上限要在 4000–2000000 tokens 之间")
    if compaction_keep_recent is not None and not 2 <= int(compaction_keep_recent) <= 100:
        raise ConfigError("压缩保留条数要在 2–100 之间")
    if compaction_trigger is not None and not 0.5 <= float(compaction_trigger) <= 0.98:
        raise ConfigError("压缩触发比例要在 0.5–0.98 之间")
    if daily_token_budget is not None and int(daily_token_budget) > 100_000_000:
        raise ConfigError("每日 token 预算过大，请填写 0（不限制）到 1 亿之间的整数")
    if turn_token_budget is not None and int(turn_token_budget) > 10_000_000:
        raise ConfigError("单轮 token 上限过大，请填写 0（不限制）到 1000 万之间的整数")
    if permission_timeout_s is not None and not 0 <= int(permission_timeout_s) <= 3600:
        raise ConfigError("权限确认等待上限要在 0–3600 秒之间（0 = 一直等）")
    if fallback_model is not None:
        fallback_model = str(fallback_model).strip()
        if fallback_model and ":" not in fallback_model:
            raise ConfigError('备用模型格式应为「服务名:模型名」，如 "zhipu:glm-5.3"')
    if sandbox_level is not None and sandbox_level not in ("job", "restricted"):
        raise ConfigError("沙箱级别只能是 job（仅进程遏制）或 restricted（受限令牌）")
    with _CONFIG_LOCK:
        p, raw = _read_raw_config()
        if max_iterations is not None:
            raw["max_iterations"] = int(max_iterations)
        if context_limit_tokens is not None:
            raw["context_limit_tokens"] = int(context_limit_tokens)
        if compaction_keep_recent is not None:
            raw["compaction_keep_recent"] = int(compaction_keep_recent)
        if compaction_trigger is not None:
            raw["compaction_trigger"] = min(0.98, max(0.5, float(compaction_trigger)))
        if compaction_auto is not None:
            raw["compaction_auto"] = bool(compaction_auto)
        if restrict_to_workdir is not None:
            raw["restrict_to_workdir"] = bool(restrict_to_workdir)
        if computer_control is not None:
            raw["computer_control"] = bool(computer_control)
        if browser_control is not None:
            raw["browser_control"] = bool(browser_control)
        if browser_ignore_cert is not None:
            raw["browser_ignore_cert"] = bool(browser_ignore_cert)
        if daily_token_budget is not None:
            raw["daily_token_budget"] = max(0, int(daily_token_budget))
        if turn_token_budget is not None:
            raw["turn_token_budget"] = max(0, int(turn_token_budget))
        if permission_timeout_s is not None:
            raw["permission_timeout_s"] = max(0, min(3600, int(permission_timeout_s)))
        if fallback_model is not None:
            if fallback_model:
                raw["fallback_model"] = fallback_model
            else:
                raw.pop("fallback_model", None)
        if memory_digest is not None:
            raw["memory_digest"] = bool(memory_digest)
        # [cron] / [shell] / [search] 段：照 [retention] 的姿态按需建段、空段删除，
        # 不整体重写用户没碰的键
        cron_sec = dict(raw.get("cron") or {})
        shell_sec = dict(raw.get("shell") or {})
        search_sec = dict(raw.get("search") or {})
        if system_schedule is not None:
            cron_sec["system_schedule"] = bool(system_schedule)
        if job_containment is not None:
            shell_sec["job_containment"] = bool(job_containment)
        if sandbox_level is not None:
            shell_sec["sandbox_level"] = str(sandbox_level)
        if use_ripgrep is not None:
            search_sec["use_ripgrep"] = bool(use_ripgrep)
        if cron_sec:
            raw["cron"] = cron_sec
        else:
            raw.pop("cron", None)
        if shell_sec:
            raw["shell"] = shell_sec
        else:
            raw.pop("shell", None)
        if search_sec:
            raw["search"] = search_sec
        else:
            raw.pop("search", None)
        _write_raw_config(p, raw)


def _update_section_fields(
    section_name: str,
    updates: dict[str, object],
    *,
    drop_if_empty: bool = True,
    non_empty_keys: tuple[str, ...] | None = None,
) -> None:
    """在 _CONFIG_LOCK 下更新 config.toml 指定 section 的非 None 字段并原子写回。"""
    with _CONFIG_LOCK:
        p, raw = _read_raw_config()
        section = dict(raw.get(section_name) or {})
        for k, v in updates.items():
            if v is not None:
                section[k] = v
        keep = (
            any(section.get(k) for k in non_empty_keys)
            if non_empty_keys is not None
            else bool(section)
        )
        if keep or not drop_if_empty:
            raw[section_name] = section
        else:
            raw.pop(section_name, None)
        _write_raw_config(p, raw)


def set_network_settings_in_config(
    *,
    proxy: str | None = None,
    no_proxy: str | None = None,
    ca_cert: str | None = None,
) -> None:
    """写入 config.toml 的 [network] 表（None 表示该项不动）。

    设置 · 高级 · 网络卡的三个字段走这里，与其它设置项同一套读写路径
    （_read_raw_config / _write_raw_config，不手拼 TOML）。三项全空时删掉
    整张表——留空表会让用户以为配置还在生效（与 hooks / mods 同一惯例）。

    ca_cert 只校验「文件存在且能加载为 PEM」：写坏的路径必须在保存时就报错，
    否则要等到下一次出网才炸，且错误现场离配置动作很远。
    """
    from urllib.parse import urlparse

    if proxy is not None:
        proxy = str(proxy).strip()
        if proxy:
            parsed = urlparse(proxy)
            if parsed.scheme not in ALLOWED_PROXY_SCHEMES:
                schemes = " / ".join(s + "://" for s in ALLOWED_PROXY_SCHEMES)
                raise ConfigError("代理地址需以 " + schemes + " 开头: " + proxy)
            if not parsed.hostname:
                raise ConfigError("代理地址缺少主机名（形如 http://127.0.0.1:7890）: " + proxy)
    if no_proxy is not None:
        no_proxy = str(no_proxy).strip()
    if ca_cert is not None:
        ca_cert = str(ca_cert).strip()
        if ca_cert:
            try:
                build_ssl_context(ca_cert)  # 只校验可加载，返回的上下文丢弃
            except ValueError as e:
                raise ConfigError(str(e)) from e
    _update_section_fields(
        "network",
        {"proxy": proxy, "no_proxy": no_proxy, "ca_cert": ca_cert},
        non_empty_keys=("proxy", "no_proxy", "ca_cert"),
    )


def set_memory_maintenance_in_config(
    global_enabled: bool | None = None,
    project_enabled: bool | None = None,
    interval_hours: int | None = None,
) -> None:
    """写入 config.toml 的 [memory_maintenance] 表（None 表示该项不动）。

    设置 · 全局记忆的「定期整理」走这里，与其它设置项同一套读写路径。
    """
    if interval_hours is not None and not 1 <= int(interval_hours) <= 8760:
        raise ConfigError("整理周期要在 1–8760 小时之间")
    _update_section_fields(
        "memory_maintenance",
        {
            "global_enabled": None if global_enabled is None else bool(global_enabled),
            "project_enabled": None if project_enabled is None else bool(project_enabled),
            "interval_hours": None if interval_hours is None else int(interval_hours),
        },
        drop_if_empty=False,
    )


def set_memory_map_config(*, auto_digest: bool | None = None) -> None:
    """写入 config.toml 的 [memory_map] 表（None 表示该项不动）。

    记忆地图的「自动生成演化摘要」开关走这里，与其它设置项同一套读写路径。
    """
    _update_section_fields(
        "memory_map",
        {"auto_digest": None if auto_digest is None else bool(auto_digest)},
        drop_if_empty=False,
    )


def set_retention_in_config(
    *,
    screenshots_days: int | None = None,
    quarantine_days: int | None = None,
    reports_days: int | None = None,
) -> None:
    """写入 config.toml 的 [retention] 表（None 表示该项不动）。

    设置 · 关于 · 数据管理的三个保留天数走这里，与其它设置项同一套读写路径。
    0 = 该类关闭自动清理；越界值在写入前就报错（用户填错要看得见，不静默夹取）。
    """
    for name, value in (
        ("截图副本", screenshots_days),
        ("隔离区", quarantine_days),
        ("子代理报告", reports_days),
    ):
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 3650:
            raise ConfigError(f"{name}的保留天数要在 0–3650 之间（0 = 关闭该类清理）")
    _update_section_fields(
        "retention",
        {
            "screenshots_days": None if screenshots_days is None else int(screenshots_days),
            "quarantine_days": None if quarantine_days is None else int(quarantine_days),
            "reports_days": None if reports_days is None else int(reports_days),
        },
    )


def set_usage_pricing_in_config(
    *,
    price_in: float | None = None,
    price_out: float | None = None,
    price_cache: float | None = None,
) -> None:
    """写入 config.toml 的 [usage_pricing] 默认价目（None 表示该项不动）。

    用量页「协作成本」卡的价目编辑走这里（usage.pricing_set），与其它设置项
    同一套读写路径（_read_raw_config / _write_raw_config，不手拼 TOML）。
    单价为元 / 百万 tokens，负数在写入前就报错；三项全 0 = 不计价。
    providers 子表（按服务覆盖）不在此编辑，留给 config.toml 手改。
    """
    for name, value in (
        ("输入价", price_in), ("输出价", price_out), ("缓存命中价", price_cache),
    ):
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise ConfigError(f"{name}要是不小于 0 的数字（元 / 百万 tokens）")
    _update_section_fields(
        "usage_pricing",
        {
            "price_in": None if price_in is None else round(float(price_in), 6),
            "price_out": None if price_out is None else round(float(price_out), 6),
            "price_cache": None if price_cache is None else round(float(price_cache), 6),
        },
    )


def set_archive_in_config(
    *,
    auto_archive: bool | None = None,
    auto_after_days: int | None = None,
) -> None:
    """写入 config.toml 的 [archive] 表（None 表示该项不动）。

    设置 · 归档管理的自动归档开关与保留天数走这里，与其它设置项同一套读写
    路径。天数下限 1（0 天等于「全部立刻归档」，不是合法保留期）；越界值在
    写入前就报错，不静默夹取。
    """
    if auto_after_days is not None and (
        isinstance(auto_after_days, bool)
        or not isinstance(auto_after_days, int)
        or not 1 <= auto_after_days <= 3650
    ):
        raise ConfigError("自动归档的保留时长要在 1–3650 天之间")
    _update_section_fields(
        "archive",
        {
            "auto_archive": None if auto_archive is None else bool(auto_archive),
            "auto_after_days": None if auto_after_days is None else int(auto_after_days),
        },
    )


def set_factory_in_config(
    *,
    enabled: bool | None = None,
    demo: bool | None = None,
    ambient: bool | None = None,
    weather: bool | None = None,
    weather_location: str | None = None,
    history_keep: int | None = None,
    history_days: int | None = None,
    max_packages: int | None = None,
    machine_limit: int | None = None,
    label_limit: int | None = None,
    run_timeout_minutes: int | None = None,
    max_parallel_runs: int | None = None,
    alert_after_failures: int | None = None,
) -> None:
    """写入 config.toml 的 [factory] 表（None 表示该项不动）。

    工厂页右上角的小面板走这里，与其它设置项同一套读写路径。区间与
    FactoryConfig 的 Field 约束一致（history_keep 100–100000、history_days
    1–3650、max_packages 10–300、run_timeout_minutes 0–1440、
    max_parallel_runs 1–20、alert_after_failures 0–50）；越界在写入前报错，
    不静默夹取。weather_location 只做去空白与 80 字截断（空串 = 清除城市）。
    """
    for name, value, lo, hi in (
        ("运行历史保留条数", history_keep, 100, 100000),
        ("运行历史保留天数", history_days, 1, 3650),
        ("同屏包裹数", max_packages, 10, 300),
        ("每厂区机台上限", machine_limit, 1, 12),
        ("场景标签上限", label_limit, 10, 80),
        ("运行超时（分钟）", run_timeout_minutes, 0, 1440),
        ("同时运行上限", max_parallel_runs, 1, 20),
        ("连续失败告警阈值", alert_after_failures, 0, 50),
    ):
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
            raise ConfigError(f"{name}要在 {lo}–{hi} 之间")
    city = None
    if weather_location is not None:
        city = " ".join(str(weather_location).split())[:80]
    _update_section_fields(
        "factory",
        {
            "enabled": None if enabled is None else bool(enabled),
            "demo": None if demo is None else bool(demo),
            "ambient": None if ambient is None else bool(ambient),
            "weather": None if weather is None else bool(weather),
            "weather_location": city,
            "history_keep": None if history_keep is None else int(history_keep),
            "history_days": None if history_days is None else int(history_days),
            "max_packages": None if max_packages is None else int(max_packages),
            "machine_limit": None if machine_limit is None else int(machine_limit),
            "label_limit": None if label_limit is None else int(label_limit),
            "run_timeout_minutes": None if run_timeout_minutes is None else int(run_timeout_minutes),
            "max_parallel_runs": None if max_parallel_runs is None else int(max_parallel_runs),
            "alert_after_failures": (
                None if alert_after_failures is None else int(alert_after_failures)
            ),
        },
    )


def set_hooks_in_config(
    *,
    pre: list[dict] | None = None,
    post: list[dict] | None = None,
    stop: list[dict] | None = None,
) -> None:
    """写入 config.toml 的 [hooks] 表（None 表示该组不动）。

    设置页的 Hooks 面板走这里，不直接编辑 config.toml 文本——保持与其它设置项
    同一套读写路径（含目录边界校验），也避免手写 TOML 的格式错。
    pre/post 每项形如 {"match": "write_file", "command": "python check.py",
    "timeout_s": 10, "enabled": true}；stop 项没有 match（任务完成事件不按工具过滤）。
    """
    with _CONFIG_LOCK:
        p, raw = _read_raw_config()
        hooks = raw.get("hooks")
        if not isinstance(hooks, dict):
            hooks = {}
        if pre is not None:
            hooks["pre_tool_use"] = _clean_hook_items(pre)
        if post is not None:
            hooks["post_tool_use"] = _clean_hook_items(post)
        if stop is not None:
            hooks["stop"] = _clean_hook_items(stop, with_match=False)
        # 三组都空时删掉整张表：留空表会让用户以为钩子还在生效
        if not any(hooks.get(k) for k in ("pre_tool_use", "post_tool_use", "stop")):
            raw.pop("hooks", None)
        else:
            raw["hooks"] = hooks
        _write_raw_config(p, raw)


def _set_mods_section_in_config(
    section_key: str,
    *,
    enabled: bool | None = None,
    enabled_mods: list[str] | None = None,
) -> None:
    """[mods] 与 [mods_claude] 共用的设置写入逻辑，避免两处重复校验与锁操作。"""
    if enabled is not None and not isinstance(enabled, bool):
        raise ConfigError("Mods 总开关只能是 true / false")
    cleaned: list[str] | None = None
    if enabled_mods is not None:
        if not isinstance(enabled_mods, list):
            raise ConfigError("启用 Mods 的名单必须是字符串数组")
        cleaned = []
        for i, item in enumerate(enabled_mods, start=1):
            text = str(item or "").strip()
            if not text:
                raise ConfigError(f"启用 Mods 名单第 {i} 项是空的")
            if text not in cleaned:
                cleaned.append(text)
    with _CONFIG_LOCK:
        p, raw = _read_raw_config()
        section = dict(raw.get(section_key) or {})
        if enabled is not None:
            section["enabled"] = enabled
        if cleaned is not None:
            section["enabled_mods"] = cleaned
        # 两组全空删整表：总开关关着且没有任何启用项 = 用户已回到默认状态
        if not section.get("enabled") and not section.get("enabled_mods"):
            raw.pop(section_key, None)
        else:
            raw[section_key] = section
        _write_raw_config(p, raw)


def set_mods_in_config(
    *,
    enabled: bool | None = None,
    enabled_mods: list[str] | None = None,
) -> None:
    """写入 config.toml 的 [mods] 表（None 表示该项不动）。

    Mods 扩展（实验性）的设置页走这里，与其它设置项同一套读写路径
    （_read_raw_config / _write_raw_config，不手拼 TOML）。enabled_mods 每项
    是 Mod id 字符串，去重保序；两组全空时删掉整张表——留空表会让用户以为
    配置还在生效（与 hooks 同一惯例）。坏条目中文报错，不静默清洗。
    """
    _set_mods_section_in_config("mods", enabled=enabled, enabled_mods=enabled_mods)


def set_mods_claude_in_config(
    *,
    enabled: bool | None = None,
    enabled_mods: list[str] | None = None,
) -> None:
    """写入 config.toml 的 [mods_claude] 表（Claude 兼容模式，None 表示该项不动）。

    与 set_mods_in_config 同姿态：每组全空时删整表，坏条目不静默清洗。
    """
    _set_mods_section_in_config("mods_claude", enabled=enabled, enabled_mods=enabled_mods)


def _clean_hook_items(items: list, *, with_match: bool = True) -> list[dict]:
    """校验并整理钩子条目（坏条目直接报错，而不是静默丢掉）。"""
    out: list[dict] = []
    for i, item in enumerate(items or [], start=1):
        if not isinstance(item, dict):
            raise ConfigError(f"第 {i} 条钩子必须是一个对象")
        command = str(item.get("command", "") or "").strip()
        if not command:
            raise ConfigError(f"第 {i} 条钩子缺少 command（要执行的命令）")
        if "\n" in command:
            raise ConfigError(f"第 {i} 条钩子的 command 不能包含换行")
        cleaned: dict = {}
        if with_match:
            cleaned["match"] = str(item.get("match", "") or "*").strip() or "*"
        raw_timeout = item.get("timeout_s")
        if raw_timeout is None or raw_timeout == "":
            timeout = DEFAULT_HOOK_TIMEOUT_S
        else:
            try:
                # 显式给了值就严格校验：0 / 负数 / "abc" 都报错，
                # 不用 `or 10` 把非法值静默变成默认值
                timeout = float(raw_timeout)
            except (TypeError, ValueError):
                raise ConfigError(f"第 {i} 条钩子的 timeout_s 必须是数字") from None
        if not 1 <= timeout <= 600:
            raise ConfigError(f"第 {i} 条钩子的超时要在 1–600 秒之间")
        cleaned["command"] = command
        cleaned["timeout_s"] = timeout
        # enabled 是可选字段：缺省 true（停用一条钩子不必删配置，勾掉即可）
        cleaned["enabled"] = bool(item.get("enabled", True))
        out.append(cleaned)
    return out


def set_subagent_settings_in_config(
    *, enabled: bool | None = None, max_iterations: int | None = None,
    max_concurrent: int | None = None,
) -> None:
    """写入子代理设置（config.toml 顶层；None 表示该项不动）。"""
    if max_iterations is not None and not 1 <= int(max_iterations) <= 100:
        raise ConfigError("子代理迭代轮数要在 1–100 之间")
    if max_concurrent is not None and not 1 <= int(max_concurrent) <= 8:
        raise ConfigError("子代理并发上限要在 1–8 之间")
    with _CONFIG_LOCK:
        p, raw = _read_raw_config()
        if enabled is not None:
            raw["subagent_enabled"] = bool(enabled)
        if max_iterations is not None:
            raw["subagent_max_iterations"] = int(max_iterations)
        if max_concurrent is not None:
            raw["subagent_max_concurrent"] = int(max_concurrent)
        _write_raw_config(p, raw)


def resolve_api_key(name: str, cfg: ProviderConfig) -> str | None:
    if cfg.api_key:
        return cfg.api_key
    env_name = cfg.env_key or (name + "_API_KEY").upper()
    return os.environ.get(env_name)


def _iter_secret_fields(raw: dict):
    """按加密字段清单遍历原始配置，产出 (所属 dict, 字段名, 定位标签)。

    清单常量在 :mod:`skysheep.secure_store`（providers.*.api_key、
    websearch/imagegen/speech 的 api_key、server.token、
    channels.platforms.* 的凭据类字段）。手改 TOML 写出的怪形状
    （小节不是 dict 等）一律跳过，绝不让读取崩掉。
    """
    providers = raw.get("providers")
    if isinstance(providers, dict):
        for name, section in providers.items():
            if isinstance(section, dict):
                for field in secure_store.PROVIDER_SECRET_FIELDS:
                    if field in section:
                        yield section, field, f"providers.{name}.{field}"
    for name, fields in secure_store.SECRET_SECTION_FIELDS.items():
        section = raw.get(name)
        if isinstance(section, dict):
            for field in fields:
                if field in section:
                    yield section, field, f"{name}.{field}"
    channels = raw.get("channels")
    if isinstance(channels, dict):
        platforms = channels.get("platforms")
        if isinstance(platforms, dict):
            for pname, entry in platforms.items():
                if not isinstance(entry, dict):
                    continue
                for key in list(entry):
                    if secure_store.is_channel_secret_key(key):
                        yield entry, key, f"channels.platforms.{pname}.{key}"


def _decrypt_secret_values(raw: dict, *, keep_on_failure: bool) -> None:
    """就地解密 raw 里 ``dpapi:`` 前缀的凭据值，调用方拿到的一律是明文。

    解不开（跨机器/跨账户迁移、密文损坏）时记日志并按 keep_on_failure 分：
    - True（_read_raw_config，读改写路径）：保留 ``dpapi:`` 原值——后续写盘
      原样透传（写侧对已加密值幂等），不因这台机器解不开就抹掉密文，
      文件换回原机器/原账户还能解开；
    - False（load_config，值要送进 Provider）：置空字符串——绝不让密文本体
      被当成 Key 静默用错，resolve_api_key 据此回落到环境变量。
    """
    for section, key, label in _iter_secret_fields(raw):
        value = section.get(key)
        if not isinstance(value, str) or not secure_store.is_encrypted(value):
            continue
        plain = secure_store.decrypt_value(value)
        if plain is None:
            logger.warning(
                "config.toml 的 %s 解不开（跨机器/账户迁移或密文损坏），按未配置处理",
                label,
            )
            if not keep_on_failure:
                section[key] = ""
            continue
        section[key] = plain


def _encrypt_secret_values(raw: dict) -> None:
    """就地把清单内字段的明文值换成 ``dpapi:`` 密文。

    secure_store.encrypt_value 在非 Windows / DPAPI 不可用 / 加密失败时原样
    返回明文并记日志，这里不需要再按平台分支；空值与已加密值幂等直通。
    """
    for section, key, _ in _iter_secret_fields(raw):
        value = section.get(key)
        if isinstance(value, str) and value and not secure_store.is_encrypted(value):
            section[key] = secure_store.encrypt_value(value)


_CONFIG_LOCK = threading.RLock()
# 模块级 run-once 语义：本次进程只在首次读到明文凭据时尝试一次迁移，
# 成败都置位——写失败只记日志，下次启动（新进程）再试，避免每次读配置
# 都重试写盘。测试可用 config._migration_attempted = False 复位。
_migration_attempted = False


def _migrate_plaintext_secrets(p: Path, raw: dict) -> None:
    """一次性迁移：清单内字段还是明文时，整份配置原子写回加密版（仅 Windows）。

    收在 config 模块内部，挂在两条读路径上（load_config / _read_raw_config），
    用户不改任何设置、下次启动也会被迁移。**必须先于 _decrypt_secret_values
    调用**：明文判断依据是刚解析出的盘面值，解密后内存里全是明文，顺序反了
    已加密的配置也会被误判成待迁移、每次首读都重写一遍。没有明文凭据时不写盘；
    _write_raw_config 内部加密后走原子写，写失败旧文件保持完整。
    """
    global _migration_attempted
    if _migration_attempted or not secure_store.dpapi_available():
        return
    has_plain = any(
        isinstance(section.get(key), str)
        and section[key]
        and not secure_store.is_encrypted(section[key])
        for section, key, _ in _iter_secret_fields(raw)
    )
    if not has_plain:
        return
    _migration_attempted = True
    try:
        _write_raw_config(p, raw)
        logger.info("config.toml 的明文凭据已迁移为 DPAPI 加密（dpapi: 前缀）")
    except Exception as e:  # noqa: BLE001 - 迁移失败不阻塞启动，下次启动重试
        logger.warning("凭据加密迁移写盘失败（保持明文，下次启动重试）：%s", e)


def _read_raw_config() -> tuple[Path, dict]:
    """读取 config.toml 原始数据（含目录边界校验）。

    ``dpapi:`` 前缀的加密凭据解密成明文后返回（调用方零改动）；解不开的
    值保留原样透传（见 _decrypt_secret_values），并做一次性明文→加密迁移。
    """
    with _CONFIG_LOCK:
        # 目录边界校验：配置写入只允许发生在 SkySheep 主目录内
        # （防 SKYSHEEP_HOME 环境变量被指向任意位置后在此写文件）
        home = skysheep_home().resolve()
        p = config_path().resolve()
        if p.parent != home:
            raise ConfigError("config path escapes SkySheep home: " + str(p))

        raw: dict = {}
        if p.exists():
            try:
                with p.open("rb") as f:
                    raw = tomllib.load(f)
            except Exception as e:
                raise ConfigError(f"failed to parse {p}: {e}") from e
            # 迁移必须先于解密：has_plain 要看「盘面上」还是不是明文，
            # 解密后内存里全是明文，顺序反了每次首读都会重写一遍
            _migrate_plaintext_secrets(p, raw)
            _decrypt_secret_values(raw, keep_on_failure=True)
        return p, raw


def _write_raw_config(p: Path, raw: dict) -> None:
    import tomli_w

    from .textio import write_text_atomic

    with _CONFIG_LOCK:
        # 深拷贝后再加密落盘：不就地改调用方手里的 raw——update_config_section
        # 会把 section 原样返回给后端，返回值里出现密文会打扰调用方
        out = copy.deepcopy(raw)
        _encrypt_secret_values(out)
        # 原子写（安全审查 M13）：写一半被中断时旧配置仍然完整，不会留下截断的 TOML
        write_text_atomic(p, tomli_w.dumps(out))


def update_provider_in_config(
    name: str,
    *,
    base_url: str | None = None,
    model: str | None = None,
    api_key: str | None = None,
    kind: str | None = None,
    set_default: bool = False,
    reasoning_effort: str | None = None,
    supports_reasoning: bool | None = None,
    supports_vision: bool | None = None,
    context_limit: int | None = None,
    temperature: float | str | None = None,
    price_in: float | None = None,
    price_out: float | None = None,
    price_cache: float | None = None,
    proxy: str | None = None,
) -> None:
    """把一个 provider 的字段写回 ~/.skysheep/config.toml（整体重写，注释会丢失）。

    只更新传入的字段；api_key 传 None 表示保持不变。
    temperature 传空串表示"清除该设置"（回到不发送该参数）。
    """
    with _CONFIG_LOCK:
        p, raw = _read_raw_config()

        providers = raw.setdefault("providers", {})
        section = dict(providers.get(name) or {})
        if kind is not None:
            section["kind"] = kind
        if base_url is not None:
            section["base_url"] = base_url
        if model is not None:
            section["model"] = model
        if api_key is not None:
            section["api_key"] = api_key
        if reasoning_effort is not None:
            effort = str(reasoning_effort).strip().lower()
            if effort not in REASONING_EFFORTS:
                raise ConfigError("思考强度只支持 " + " / ".join(REASONING_EFFORTS) + ": " + effort)
            section["reasoning_effort"] = effort
        if supports_reasoning is not None:
            section["supports_reasoning"] = bool(supports_reasoning)
        if supports_vision is not None:
            section["supports_vision"] = bool(supports_vision)
        if context_limit is not None:
            limit = int(context_limit)
            if limit and not 4_000 <= limit <= 2_000_000:
                raise ConfigError("上下文上限要在 4000–2000000 tokens 之间（0 = 用全局默认）")
            section["context_limit"] = limit
        if temperature is not None:
            if isinstance(temperature, str) and not temperature.strip():
                section.pop("temperature", None)  # 空 = 交回服务默认
            else:
                try:
                    temp = float(temperature)
                except (TypeError, ValueError):
                    raise ConfigError("温度需要是 0–2 之间的数字（留空 = 用服务默认）") from None
                if not 0.0 <= temp <= 2.0:
                    raise ConfigError("温度要在 0–2 之间（留空 = 用服务默认）")
                section["temperature"] = temp
        if price_in is not None:
            section["price_in"] = max(0.0, float(price_in))
        if price_out is not None:
            section["price_out"] = max(0.0, float(price_out))
        if price_cache is not None:
            section["price_cache"] = max(0.0, float(price_cache))
        if proxy is not None:
            proxy = str(proxy).strip()
            if proxy:
                from urllib.parse import urlparse

                parsed_proxy = urlparse(proxy)
                if (
                    parsed_proxy.scheme not in ("http", "https", "socks5", "socks5h")
                    or not parsed_proxy.netloc
                ):
                    raise ConfigError(
                        "代理地址需以 http://、https://、socks5:// 或 socks5h:// 开头并包含主机名: " + proxy
                    )
            section["proxy"] = proxy
        providers[name] = section
        if set_default:
            raw["default"] = name
        if not section and not set_default:
            raise ConfigError("no fields to save for provider: " + name)

        _write_raw_config(p, raw)


PROVIDER_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$")


def validate_new_provider_name(name: str) -> str:
    """校验自定义 provider 名称：合法的 toml 表名片段，且不与内置/现有服务重名。"""
    name = (name or "").strip()
    if not PROVIDER_NAME_RE.match(name):
        raise ConfigError(
            "名称只能用字母、数字、下划线、短横线（2-40 字符，需以字母或数字开头）: " + (name or "(空)")
        )
    if name in PRESETS:
        if name in disabled_providers_in_config():
            raise ConfigError(
                f"「{name}」是已被删除的内置服务，在下面「已删除的内置服务」里点恢复即可，不用重新添加"
            )
        raise ConfigError(f"「{name}」是内置服务名，请换一个名称")
    return name


def add_provider_to_config(
    name: str,
    *,
    kind: str = "openai",
    base_url: str = "",
    model: str = "",
    api_key: str | None = None,
    set_default: bool = False,
    models: list[str] | None = None,
) -> None:
    """新增一个自定义 provider（写入 config.toml，重启或热更新后可用）。

    models 为「添加时一并启用」的模型列表（可多选）：当前模型 model 始终 ∈ models；
    不传则退化为单模型（models=[model]），与老行为一致。
    """
    name = validate_new_provider_name(name)
    if kind not in ("openai", "anthropic"):
        raise ConfigError("协议类型只能是 openai（OpenAI 兼容）或 anthropic: " + str(kind))
    model = (model or "").strip()
    if not model:
        raise ConfigError("请填写模型名（如 deepseek-chat / gpt-4o）")
    base_url = (base_url or "").strip().rstrip("/")
    if kind == "openai":
        if not base_url:
            raise ConfigError("OpenAI 兼容服务需要填写接口地址（base_url）")
    if base_url and not base_url.startswith(("http://", "https://")):
        raise ConfigError("接口地址需以 http:// 或 https:// 开头: " + base_url)

    # 一并启用的模型：去空、去重（保序），当前模型恒在首位
    others: list[str] = []
    for m in (models or []):
        m = str(m).strip()
        if m and m != model and m not in others:
            others.append(m)
    enabled = [model] + others

    with _CONFIG_LOCK:
        p, raw = _read_raw_config()
        providers = raw.setdefault("providers", {})
        if name in providers:
            raise ConfigError(f"服务「{name}」已存在，请在列表里直接编辑它")

        section: dict = {"kind": kind, "model": model, "models": enabled}
        if base_url:
            section["base_url"] = base_url
        if api_key:
            section["api_key"] = api_key
        providers[name] = section
        if set_default:
            raw["default"] = name
        _write_raw_config(p, raw)


def disabled_providers_in_config() -> list[str]:
    """当前被隐藏（从列表里删掉）的服务名。"""
    with _CONFIG_LOCK:
        p = config_path()
        if not p.exists():
            return []
        try:
            with p.open("rb") as f:
                raw = tomllib.load(f)
        except Exception:  # noqa: BLE001
            return []
        return [str(n) for n in (raw.get("disabled_providers") or [])]


def _drop_default_if_matches(raw: dict, name: str) -> None:
    """删掉/停用的正好是默认项时，把 `default` 交还给加载期兜底（挑一个能用的）。

    隐式默认（配置没写 `default` 时按 deepseek 起算）也要管：不处理的话，
    停用 deepseek 后兜底会按 PRESETS 顺序落到没填 Key 的 anthropic 上，
    重启即显示「还没有可用的模型服务」，哪怕别的服务早就配好了 Key。
    """
    if (raw.get("default") or "deepseek") != name:
        return
    raw.pop("default", None)


def disable_provider_in_config(name: str) -> None:
    """停用一个服务（配置数据保留，只从列表里隐藏），可随时恢复。

    与 remove_provider_from_config 的区别：这个对自定义服务也只进名单、
    不删 [providers.<name>] 段，重新启用后配置原样回来。
    """
    with _CONFIG_LOCK:
        if name in disabled_providers_in_config():
            raise ConfigError(f"「{name}」已经停用了")
        p, raw = _read_raw_config()
        if name not in PRESETS and name not in (raw.get("providers") or {}):
            raise ConfigError("模型服务不存在: " + name)
        disabled = [str(n) for n in (raw.get("disabled_providers") or [])]
        raw["disabled_providers"] = [*disabled, name]
        _drop_default_if_matches(raw, name)
        _write_raw_config(p, raw)


def set_provider_models_in_config(name: str, models: list[str]) -> None:
    """整体写入某服务的已启用模型列表（model 字段不动，由保存/设默认负责）。"""
    cleaned = [str(m) for m in models]
    if not cleaned:
        # 空列表不能落盘：下面的不变量修复（当前模型被删时换到列表第一个）
        # 会取 [0] 踩空 IndexError。与设置页口径一致：至少保留一个启用的模型。
        raise ConfigError("至少保留一个启用的模型；先添加新的，再删除旧的")
    with _CONFIG_LOCK:
        p, raw = _read_raw_config()
        providers = raw.setdefault("providers", {})
        if name in PRESETS and name not in providers:
            providers[name] = {}
        section = providers.setdefault(name, {})
        section["models"] = cleaned
        # 保持「当前模型 ∈ 已启用列表」的不变量：当前模型被删时换到列表第一个
        if section.get("model") and section["model"] not in cleaned:
            section["model"] = cleaned[0]
        _write_raw_config(p, raw)


def remove_provider_from_config(name: str) -> None:
    """从模型服务列表里删掉一个服务。

    自定义服务：直接删掉 config 里的 [providers.<name>] 段。
    内置服务：记入 config 的 disabled_providers 名单（预设每次启动都会合并回来，
    所以必须用名单屏蔽），可随时用 restore_provider_in_config 恢复。
    """
    with _CONFIG_LOCK:
        p, raw = _read_raw_config()
        providers = raw.get("providers") or {}
        disabled = [str(n) for n in (raw.get("disabled_providers") or [])]

        if name in PRESETS:
            if name in disabled:
                raise ConfigError(f"「{name}」已经被隐藏了")
            raw["disabled_providers"] = [*disabled, name]
        else:
            if name not in providers:
                raise ConfigError("模型服务不存在: " + name)
            del providers[name]
            if disabled:
                raw["disabled_providers"] = [n for n in disabled if n != name]

        _drop_default_if_matches(raw, name)
        _write_raw_config(p, raw)


def restore_provider_in_config(name: str) -> None:
    """把服务放回列表。

    内置服务：按当前出厂预设重建条目（kind/base_url/env_key/model 取最新
    PRESETS 值），仅保留 api_key（用户填过优先，否则用出厂值）。
    隐藏内置服务时旧条目仍留在文件里，若原样放行，历史快照（如旧默认模型名）
    会覆盖升级后的预设，导致「恢复回来还是老模型」。
    自定义服务：仅移出停用名单，条目原样保留（set_provider_enabled 重新启用时走这里）。
    """
    with _CONFIG_LOCK:
        p, raw = _read_raw_config()
        disabled = [str(n) for n in (raw.get("disabled_providers") or [])]
        if name not in disabled:
            raise ConfigError("该服务没有被隐藏: " + name)
        remaining = [n for n in disabled if n != name]
        if remaining:
            raw["disabled_providers"] = remaining
        else:
            raw.pop("disabled_providers", None)
        if name in PRESETS:
            preset = PRESETS[name].model_dump()
            section = {
                k: preset[k]
                for k in ("kind", "base_url", "env_key", "model")
                if preset[k] is not None
            }
            old = (raw.get("providers") or {}).get(name) or {}
            api_key = old.get("api_key") or preset["api_key"]
            if api_key:
                section["api_key"] = api_key
            raw.setdefault("providers", {})[name] = section
        _write_raw_config(p, raw)


CONFIG_TEMPLATE = """\
# SkySheep 配置
# 位置: ~/.skysheep/config.toml
# API Key 推荐放在环境变量中（如 DEEPSEEK_API_KEY），
# 也可以直接写在下面 provider 的 api_key 字段里（注意不要提交到 git）。

# 默认使用的 provider 名称
default = "deepseek"

# 单次任务最大工具调用轮数（0 = 不限制）
max_iterations = 0

[providers.deepseek]
kind = "openai"
base_url = "https://api.deepseek.com"
model = "deepseek-chat"
# api_key = "sk-..."          # 或设置环境变量 DEEPSEEK_API_KEY

[providers.zhipu]
kind = "openai"
base_url = "https://open.bigmodel.cn/api/paas/v4"
model = "glm-5.3"
# api_key = "..."              # 或设置环境变量 ZHIPUAI_API_KEY

[providers.anthropic]
kind = "anthropic"
model = "claude-opus-5"
# api_key = "..."              # 或设置环境变量 ANTHROPIC_API_KEY

# 也可以自定义任意 OpenAI 兼容 provider：
# [providers.siliconflow]
# kind = "openai"
# base_url = "https://api.siliconflow.cn/v1"
# model = "deepseek-ai/DeepSeek-V3.2"
# env_key = "SILICONFLOW_API_KEY"
"""


def write_config_template(force: bool = False) -> Path:
    p = config_path()
    if p.exists() and not force:
        raise ConfigError("config already exists: " + str(p))
    from .textio import write_text_atomic

    # 原子写：写一半被中断时不留半截 TOML（与 _write_raw_config 的 M13 同一要求）
    write_text_atomic(p, CONFIG_TEMPLATE)
    return p


def _load_channels(section) -> ChannelsConfig:
    """解析 config.toml 的 [channels] 段。

    platforms 用扁平 dict 承载，但不盲信文件内容：非 dict 的平台条目直接丢掉，
    allowed_ids 一律归一成字符串列表（TOML 里写成数字 id 是常见笔误，而
    Channel.is_allowed 做的是字符串比较，不转换会静默失效——这种失败很难排查）。
    """
    if not isinstance(section, dict):
        return ChannelsConfig()
    raw_platforms = section.get("platforms")
    platforms: dict[str, dict] = {}
    if isinstance(raw_platforms, dict):
        for name, entry in raw_platforms.items():
            if not isinstance(entry, dict):
                continue
            clean = dict(entry)
            ids = clean.get("allowed_ids")
            if isinstance(ids, (list, tuple)):
                clean["allowed_ids"] = [str(x).strip() for x in ids if str(x).strip()]
            elif ids is None:
                clean["allowed_ids"] = []
            else:
                clean["allowed_ids"] = [str(ids).strip()] if str(ids).strip() else []
            clean["enabled"] = bool(clean.get("enabled", False))
            platforms[str(name)] = clean
    try:
        timeout = int(section.get("approve_timeout", 120))
    except (TypeError, ValueError):
        timeout = 120
    # 权限请求推渠道（默认关）：只认显式 true，其余一律当关——这条通路能在
    # 用户不在电脑前时把「有个敏感操作在等确认」说出去，宁可漏提醒不可误开
    return ChannelsConfig(
        approve_timeout=timeout,
        permission_push=section.get("permission_push") is True,
        platforms=platforms,
    )


def update_config_section(section: str, updates: dict) -> dict:
    """写 config.toml 的一个普通 section（[websearch] / [imagegen] / [server]）。

    updates 里值为空串的键表示删除该字段（恢复默认）；返回写完的 section 内容。
    """
    with _CONFIG_LOCK:
        p, raw = _read_raw_config()
        cur = dict(raw.get(section) or {})
        for k, v in (updates or {}).items():
            if v is None:
                continue
            if v == "":
                cur.pop(k, None)
            else:
                cur[k] = v
        if cur:
            raw[section] = cur
        else:
            raw.pop(section, None)
        _write_raw_config(p, raw)
        return cur


_WEBSEARCH_AUTO_ORDER = ("zhipu", "bocha", "tavily")


def resolve_websearch(cfg: SkySheepConfig) -> dict | None:
    """解析联网搜索用哪个服务商 + Key；一个都配不出时返回 None。

    显式 provider：Key 依次取 配置里的 api_key → env_key → 默认环境变量
    （<PROVIDER>_API_KEY）；zhipu 再回落到模型服务里已配置的 Zhipu Key。
    auto：智谱（复用 Zhipu Key，零配置）→ 博查 → Tavily。
    custom：只认自填的 base_url，Key 可留空（自建 SearXNG 默认无需鉴权）；
    custom 不参与 auto 档，因为只有用户自己知道自建服务的地址。
    """
    ws = cfg.websearch
    if ws.provider == "custom":
        if not ws.base_url.strip():
            return None
        key = ws.api_key or (os.environ.get(ws.env_key) if ws.env_key else "")
        return {"provider": "custom", "api_key": key, "base_url": ws.base_url.strip()}
    order = _WEBSEARCH_AUTO_ORDER if ws.provider == "auto" else (ws.provider,)
    if ws.provider != "auto" and ws.provider not in _WEBSEARCH_AUTO_ORDER:
        return None
    for name in order:
        default_env = {"bocha": "BOCHA_API_KEY", "tavily": "TAVILY_API_KEY", "zhipu": "ZHIPUAI_API_KEY"}
        key = ws.api_key or (os.environ.get(ws.env_key) if ws.env_key else "")
        if not key and name == ws.provider:
            key = os.environ.get(default_env[name], "")
        # zhipu：复用模型服务里配置好的 Key（写死 env_key 或 api_key 的都算）
        if not key and name == "zhipu":
            pc = cfg.providers.get("zhipu")
            if pc is not None:
                key = resolve_api_key("zhipu", pc) or ""
        if not key:
            key = os.environ.get(default_env[name], "") if name != ws.provider else ""
        if key:
            return {"provider": name, "api_key": key}
    return None


def resolve_imagegen(cfg: SkySheepConfig) -> dict | None:
    """解析画图用哪个服务商 + Key + 模型；一个都配不出时返回 None。

    auto：智谱（cogview-3-flash）→ 硅基流动（Kolors），Key 复用模型服务配置；
    custom：必须显式填 base_url（OpenAI 兼容 /images/generations）；
    其他名字：当作「复用已配置的模型服务」（如 cavoti / openrouter），
    直接用它的 base_url 与 Key，不用再把地址与 Key 拄一遍。
    """
    ig = cfg.imagegen
    if ig.provider == "custom":
        key = ig.api_key or (os.environ.get(ig.env_key) if ig.env_key else "")
        if ig.base_url and key:
            return {
                "provider": "custom", "api_key": key,
                "base_url": ig.base_url, "model": ig.model,
            }
        return None
    if ig.provider not in ("", "auto", "zhipu", "siliconflow"):
        return _reuse_configured_service(cfg, ig.provider, ig.api_key, ig.env_key, ig.model or "")
    order = (("zhipu", "cogview-3-flash"), ("siliconflow", "Kwai-Kolors/Kolors")) \
        if ig.provider == "auto" else ((ig.provider, ig.model),)
    for name, default_model in order:
        if name not in ("zhipu", "siliconflow"):
            continue
        key = ig.api_key or (os.environ.get(ig.env_key) if ig.env_key else "")
        if not key:
            pc = cfg.providers.get(name)
            if pc is not None:
                key = resolve_api_key(name, pc) or ""
        if not key:
            # siliconflow 已不在内置预设里：画图的 Key 复用只认环境变量，
            # 不要求模型服务列表里还配着这个服务
            key = os.environ.get(
                "ZHIPUAI_API_KEY" if name == "zhipu" else "SILICONFLOW_API_KEY", "")
        if key:
            model = (ig.model if name == ig.provider and ig.model else "") or default_model
            return {"provider": name, "api_key": key, "base_url": "", "model": model}
    return None


def _reuse_configured_service(
    cfg: SkySheepConfig, name: str, own_key: str, env_key: str, model: str
) -> dict | None:
    """按名字复用「已配置的模型服务」（搜索/画图/语音共用）。

    用户已经在模型服务里配好的第三方聚合服务（如 cavoti / openrouter）不该
    在搜索、画图、语音的配置里再拄一遍地址与 Key；下拉里选中它即可。
    base_url 必须存在（没有地址的服务无法拼出接口）；Key 依次取：本档自己的 →
    环境变量 → 该模型服务已配置的。
    """
    pc = cfg.providers.get(name)
    if pc is None or pc.kind != "openai":
        return None
    base = (pc.base_url or "").strip().rstrip("/")
    if not base:
        return None
    key = own_key or (os.environ.get(env_key) if env_key else "") or (resolve_api_key(name, pc) or "")
    return {
        "provider": name,
        "api_key": key,
        "base_url": base,
        "model": model or "",
    }


# 语音转写：服务商 → (默认模型, 默认 base_url, 默认环境变量)
_SPEECH_PRESETS: dict[str, tuple[str, str, str]] = {
    "zhipu": ("glm-asr", "https://open.bigmodel.cn/api/paas/v4", "ZHIPUAI_API_KEY"),
    "siliconflow": (
        "FunAudioLLM/SenseVoiceSmall",
        "https://api.siliconflow.cn/v1",
        "SILICONFLOW_API_KEY",
    ),
    "openai": ("whisper-1", "https://api.openai.com/v1", "OPENAI_API_KEY"),
}


def resolve_speech(cfg: SkySheepConfig) -> dict | None:
    """解析语音转写用哪个服务商 + Key + 模型；一个都配不出时返回 None。

    provider = auto 时按 zhipu → siliconflow → openai 顺序找**已配置 Key**的服务，
    Key 依次取 speech 档自己的 → env_key → 同名环境变量 → 模型服务里已配置的 Key；
    custom 只认自填 base_url（OpenAI 兼容 /audio/transcriptions，Key 可留空，
    对应本地 faster-whisper 这类无鉴权服务）。
    """
    sp = cfg.speech
    own_key = sp.api_key or (os.environ.get(sp.env_key) if sp.env_key else "")
    if sp.provider == "custom":
        if not sp.base_url.strip():
            return None
        return {
            "provider": "custom",
            "api_key": own_key,
            "base_url": sp.base_url.strip().rstrip("/"),
            "model": sp.model or "whisper-1",
            "language": sp.language,
        }
    if sp.provider == "auto":
        order: tuple[str, ...] = ("zhipu", "siliconflow", "openai")
    elif sp.provider in _SPEECH_PRESETS:
        order = (sp.provider,)
    else:
        # 其他名字：当作复用已配置的模型服务（如 cavoti），模型留空时用通用默认名
        reused = _reuse_configured_service(
            cfg, sp.provider, own_key, sp.env_key, sp.model or "whisper-1"
        )
        if reused is None:
            return None
        reused["language"] = sp.language
        return reused
    for name in order:
        default_model, default_base, default_env = _SPEECH_PRESETS[name]
        key = own_key
        if not key:
            pc = cfg.providers.get(name)
            if pc is not None:
                key = resolve_api_key(name, pc) or ""
        if not key:
            key = os.environ.get(default_env, "")
        if not key:
            continue
        # base_url：自定义档优先，否则用服务商默认（兼容 OpenAI 协议的第三方镜像）
        base = (sp.base_url.strip().rstrip("/") if sp.provider == name and sp.base_url.strip() else "")
        return {
            "provider": name,
            "api_key": key,
            "base_url": base or default_base,
            "model": (sp.model if sp.provider == name and sp.model else "") or default_model,
            "language": sp.language,
        }
    return None
