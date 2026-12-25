"""延迟加载工具的按需检索激活（Deferred Tool Search）。

当接入大量 MCP 服务器或外部扩展工具时，一次性把所有 JSON Schema 塞进每轮
提示词既烧 token 又稀释模型选工具的准确率。本工具允许将低频/外挂工具标记为
``defer_loading=True``，仅当模型按关键词检索时才把匹配工具的完整 Schema 注入
下一轮请求。
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from .base import Safety, Tool, ToolContext, ToolRegistry

_MAX_CATALOG_NAMES = 40


class SearchToolsArgs(BaseModel):
    query: str = Field(
        default="",
        description="工具名或能力关键词（空格分隔多个词；留空则返回可用延迟工具目录）",
    )


class SearchToolsTool(Tool):
    """按需发现并激活延迟加载工具的完整参数 Schema。"""

    name = "search_tools"
    description = (
        "Search and unlock deferred external/MCP tools by keyword so their full parameter schemas "
        "become available in subsequent tool calls. Pass an empty query to list available deferred tools."
    )
    safety = Safety.READONLY
    read_only_hint = True
    destructive_hint = False
    idempotent_hint = True
    open_world_hint = False
    args_model = SearchToolsArgs

    def __init__(
        self,
        registry: ToolRegistry,
        unlocked: set[str] | None = None,
    ) -> None:
        self._registry = registry
        self._unlocked = unlocked if unlocked is not None else set()

    def to_schema(self) -> dict[str, Any]:
        """存在延迟工具时在描述末尾附带紧凑排序目录，便于模型发现并保持缓存稳定。"""
        schema = super().to_schema()
        deferred = self._registry.deferred_tools()
        if deferred:
            names = sorted(t.name for t in deferred)
            shown = names[:_MAX_CATALOG_NAMES]
            extra = len(names) - len(shown)
            catalog = ", ".join(shown) + (f", ... (+{extra} more)" if extra > 0 else "")
            schema["description"] = f"{self.description} Available deferred tools: {catalog}."
        return schema

    async def run(self, args: SearchToolsArgs, ctx: ToolContext) -> str:
        deferred = self._registry.deferred_tools()
        if not deferred:
            return "当前没有需要按需激活的延迟加载工具。"
        terms = [t.lower() for t in (args.query or "").split() if t.strip()]
        if not terms:
            matches = deferred[:20]
        else:
            scored: list[tuple[int, Tool]] = []
            for tool in deferred:
                hay = f"{tool.name} {tool.description}".lower()
                score = sum(
                    2 if term in tool.name.lower() else (1 if term in hay else 0)
                    for term in terms
                )
                if score > 0:
                    scored.append((score, tool))
            scored.sort(key=lambda kv: -kv[0])
            matches = [t for _, t in scored[:15]]
        if not matches:
            return (
                f"未找到匹配“{args.query}”的延迟工具；"
                f"可用延迟工具总数：{len(deferred)}（可传空 query 查看清单）。"
            )
        newly_unlocked: list[str] = []
        for tool in matches:
            if tool.name not in self._unlocked:
                self._unlocked.add(tool.name)
                newly_unlocked.append(tool.name)
        lines = [
            f"- `{t.name}`: {t.description[:140]}"
            for t in matches
        ]
        head = (
            f"已激活 {len(newly_unlocked)} 个工具的完整 Schema（共匹配 {len(matches)} 项），"
            "下一轮即可直接调用："
            if newly_unlocked
            else f"匹配到 {len(matches)} 个工具（均已激活，可直接调用）："
        )
        return head + "\n" + "\n".join(lines)
