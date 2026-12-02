# 本机专属方法清单（2026-09-25 审查专项 2 的回归固化）。
#
# 回环免令牌模型下，安全姿态的关键是「放宽/凭据/无人值守执行类方法必须在
# LOCAL_ONLY_METHODS 里」。这份清单是 curated 最小集：如果有人删掉了其中任何
# 一个的保护，或者重构后清单挪了位置，测试立刻红。
# 新增方法不强制进这份文件；但凡是「远程持令牌客户端不该能调」的方法，
# 合入前应该把它加进来。
import inspect
from pathlib import Path

import pytest

from skysheep.server import app as server_app

# 每类至少抽一个代表 + 全部高危项：凭据读写、无人值守执行面、信任与放宽档、
# 降防护操作、重启/更新。
MUST_BE_LOCAL = (
    # 凭据与 provider 配置
    "config.save_provider", "config.add_provider_model", "config.probe_models",
    "websearch.save", "imagegen.save", "speech.save", "settings.export", "settings.import",
    # 无人值守执行面（渠道/定时/流水线的 allowed_tools 预授权）
    "cron.add", "cron.update", "cron.run_now",
    # 每日运行日报的开关（无人值守推送面，automation 家族）
    "automation.daily_report_save",
    # 记忆候选（条目带对话摘录与会话归属；采纳/忽略写 memory.md）
    "memory.candidates", "memory.candidate_adopt", "memory.candidate_ignore",
    # 系统级：注册/删除 Windows 计划任务（schtasks）只能本机做
    "cron.schtask_export", "cron.schtask_remove",
    "pipeline.create", "pipeline.update", "pipeline.start", "pipeline.import", "pipeline.add_task",
    # 技能与 MCP（prompt 注入 / stdio 命令）
    "skills.install", "skills.toggle", "skills.delete", "skills.save_draft",
    "mcp.import", "mcp.save_server", "mcp.delete", "mcp.reconnect",
    # Mods（实验性）：第三方代码 + 收紧权限门的能力面，绝不能被远程客户端安装/改动
    "mods.install", "mods.confirm_install", "mods.install_official", "mods.delete",
    "mods.toggle", "mods.set_enabled", "mods.save_draft", "mods.test",
    # 信任（放宽向）与系统级
    "app.install_update", "app.apply_update", "app.restart",
    "app.export_diagnostics", "project.switch", "project.delete", "session.restore_backup",
    "lan.enable", "remote.enable", "lan.rotate_token",
    "advanced.save", "hooks.save", "memory.save",
    # 数据保留策略：改保留天数与立即清理会删数据目录里的文件，只能本机触发
    "retention.save", "retention.sweep",
    # 跨机迁移（P24）：整包导出带全部会话库、导入替换本机数据——与
    # settings/data 导出导入族同一敏感面，仅本机
    "migration.export", "migration.import",
    # 归档管理：list 列出全部项目的归档会话标题（跨项目泄露面），改配置与
    # 批量恢复/删除是破坏性管理动作，同 retention 家族姿态仅本机
    "archive.save", "archive.list", "archive.restore", "archive.delete",
    # 工厂（跨项目自动化）：state 列出全部项目的产线与运行历史（跨项目枚举面），
    # run_now / toggle / cancel / line_add 写自动化的派工与定义，save 改保留策略，
    # ack 改「需留意」的已处理标记，grant_tools 放松某条产线的预授权——全部与
    # cron/pipeline 的无人值守执行面同姿态，仅本机
    "factory.state", "factory.runs", "factory.live", "factory.weather", "factory.run_now",
    "factory.toggle", "factory.cancel", "factory.ack", "factory.grant_tools",
    "factory.line_add", "factory.save", "factory.run_mark",
    "factory.workbench", "factory.project_toggle", "factory.cancel_all",
    "factory.pipeline_start", "factory.pipeline_cancel",
    # 浏览器控制：改开关（含「忽略证书校验」这个降防护档位）与清除内置浏览器
    # profile 都是本机管理动作，同 archive 家族姿态仅本机
    "browser.save", "browser.clear",
    "subagent.save", "default_model.set", "aux.model.set",
    # 本机体验/信息面（审查 P1-3 收口）
    "app.notify", "fs.open", "docs.build_index", "term.close", "memory.get", "model.switch",
    # dispatch 门禁补齐（P28）：写/执行面收口
    "app.open_path",  # 远程触发桌面机弹资源管理器（与 open_external 不代开对齐，审查 L06）
    "app.apply_theme",  # 远端不该改桌面壳标题栏主题（本机体验面，app.notify 同族）
    "chat.compact",  # 压缩的是桌面全局活动会话上下文，远程压错会话（审查 L05，列本机专属）
    "model.set_reasoning",  # 写 config.toml provider 配置并热切换 provider（与 model.switch 同面）
    # 会话的项目目录面：路径回传是枚举面、reveal 在本机桌面弹资源管理器
    "session.project_path", "session.reveal",
    # 会话级模型覆盖与思考强度（分屏列/主栏的会话级模型菜单与档位菜单）：
    # 换会话私有 provider、读写会话档位，同面的本机体验操作
    "session.model_switch", "session.model_get",
    "session.reasoning_get", "session.reasoning_set",
    "session.accept_get", "session.accept_set",
)

# 不在集合里、但方法体内有散点本机检查/远端降级的例外（审查专项 2 逐一核实过）。
# 断言它们的 dispatch 分支源码里确实出现 local 检查——有人删守卫时测试变红。
INLINE_GUARDED = (
    "permission.set_mode",  # 放宽档仅本机（收紧档远端可切）
    "trust.grant",          # 信任授予仅本机（撤销是收紧向，远端可）
    "ui.save",              # 远端可调，accept_edits 字段对远端剥除
    "term.spawn", "term.input",  # 终端三件套仅本机（term.resize 是同块 else 兜底，无独立分支）
    "channel.save", "channel.enable", "channel.weixin_login_start",  # 渠道配置仅本机
    "trust.list", "session.search", "session.list",  # 远端收窄枚举面
    "project.task_list", "project.task_add",  # 远端剥掉显式 project_id，收敛当前项目（审查 L07）
    "project.task_update", "project.task_delete",  # 远端先查任务归属，非当前项目一律拒绝
)


def _local_only_set() -> set[str]:
    return set(server_app.LOCAL_ONLY_METHODS)


def test_local_only_covers_curated_high_risk_methods():
    missing = [m for m in MUST_BE_LOCAL if m not in _local_only_set()]
    assert not missing, f"以下高危方法不在 LOCAL_ONLY_METHODS，远程客户端将可调用：{missing}"


def test_local_only_methods_all_exist_in_dispatch():
    """清单里的方法必须真实存在于 dispatch 分支（防改名单时留下僵尸条目）。"""
    methods = set(server_app._WS_METHODS)
    assert methods, "dispatch 源码里解析不到任何方法分支，解析逻辑可能已失效"
    stale = [m for m in server_app.LOCAL_ONLY_METHODS if m not in methods]
    assert not stale, f"LOCAL_ONLY_METHODS 里的方法在 dispatch 中不存在：{stale}"


def test_remote_client_blocked_for_entire_local_only_set(home, monkeypatch):
    """整表回归：REMOTE 来源调 LOCAL_ONLY 里任何一个方法都必须被拒。"""
    from starlette.testclient import TestClient

    monkeypatch.setattr(server_app, "_client_is_local", lambda ws: False)
    from skysheep.models.fake import FakeProvider

    app = server_app.create_app(
        working_dir=home / "proj", provider_name="fake",
        provider_factory=lambda: FakeProvider([]),
    )
    with TestClient(app) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"id": "b", "method": "boot"})
        while True:
            frame = ws.receive_json()
            if frame.get("id") == "b":
                assert frame["ok"]
                break
        for method in sorted(server_app.LOCAL_ONLY_METHODS):
            ws.send_json({"id": "x-" + method, "method": method, "params": {}})
            # 不逐条等回复（部分方法会先推事件），收完 N 条回复再统一断言
        replies = {}
        while len(replies) < len(server_app.LOCAL_ONLY_METHODS):
            frame = ws.receive_json()
            if "event" in frame:
                continue
            replies[frame["id"]] = frame
        denied = [mid for mid, f in replies.items() if f.get("ok") is not False]
        assert not denied, f"远程客户端竟能成功调用的本机方法：{denied}"


@pytest.mark.parametrize("method", INLINE_GUARDED)
def test_inline_guarded_methods_have_local_check(method):
    """内联守卫例外：方法分支（或其外层守卫块）源码里必须真的有 local 检查。

    term.* 的守卫在包住三个分支的外层块里，所以取分支前后各一段窗口做断言；
    有人把守卫挪出窗口或删掉时测试变红，人工确认后再更新窗口口径。
    """
    # 行为保持重构过渡：已迁入 _WS_METHODS 的方法改按注册表条目断言守卫仍在——
    # local_only / local_gate 由 dispatch 入口在 not local 时统一执行，local 值
    # 用法（如 ui.save 对远端剥字段）则逐字留在 handler 源码里。
    entry = server_app._WS_METHODS.get(method)
    if entry is not None:
        assert entry.local_only or entry.local_gate is not None or (
            "not local" in inspect.getsource(entry.handler)
        ), f"{method} 的注册表条目与 handler 源码里都找不到 local 守卫"
        return
    src = Path(server_app.__file__).read_text(encoding="utf-8")
    i = src.find(f'method == "{method}"')
    assert i >= 0, f'dispatch 里找不到方法分支：{method}'
    window = src[max(0, i - 1600) : i + 1600]
    assert "not local" in window, (
        f"{method} 前后窗口内没有 local 检查（审查专项 2 记录的守卫被移除或挪远了？）"
    )
