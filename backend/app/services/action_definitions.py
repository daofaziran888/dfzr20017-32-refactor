"""调查报告与修复记录的动作定义共用入口。

田野调查与修复保护曾各自维护一份按钮动作、状态名称和服务端可办理动作，
这里把两份定义收拢到同一入口：生命周期骨架（状态顺序、公共动作、负向动作）
共享，专有办理动作（提交报告 / 启动修复）按模块各自解析，互不串用——
调查报告不会办理启动修复，修复记录也不会办理提交报告。

切换保障：
- rehearse_action_switch 分别按旧定义与共用定义验证两个模块的调用结果，
  比对有差异时指出受影响的业务动作；
- resolve_action_definition 只在两个模块的共用定义同时就绪时放行新版，
  否则回退到该模块完整可用的旧定义，不混用半套定义。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# 共用生命周期骨架：状态名称与公共动作的起止状态
SHARED_STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
SHARED_COMMON_ACTION_RULES = {"提交确认": "待确认", "撤回记录": "已撤回"}
SHARED_NEGATIVE_ACTIONS = ["撤回记录"]

# 各模块的专有办理动作：服务端可办理动作的区别保持不变
PRIMARY_ACTIONS = {"survey": "提交报告", "restoration": "启动修复"}

# 旧版定义快照：切换预演的比对基准，也是共用入口未同时就绪时的完整回退定义
LEGACY_DEFINITIONS: dict[str, dict[str, Any]] = {
    "survey": {
        "primary_action": "提交报告",
        "status_order": ["草稿", "待确认", "已确认", "已撤回"],
        "action_rules": {"提交报告": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"},
        "negative_actions": ["撤回记录"],
    },
    "restoration": {
        "primary_action": "启动修复",
        "status_order": ["草稿", "待确认", "已确认", "已撤回"],
        "action_rules": {"启动修复": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"},
        "negative_actions": ["撤回记录"],
    },
}


@dataclass(frozen=True)
class ActionDefinition:
    """单个模块解析后的完整动作定义：一套定义整体取用，不拆散混用。"""

    module: str
    primary_action: str
    status_order: tuple[str, ...]
    action_rules: dict[str, str]
    negative_actions: tuple[str, ...]


def shared_action_definition(module: str) -> ActionDefinition:
    """按模块解析共用定义：骨架共享，专有动作只取本模块能力。"""
    primary = PRIMARY_ACTIONS[module]
    return ActionDefinition(
        module=module,
        primary_action=primary,
        status_order=tuple(SHARED_STATUS_ORDER),
        action_rules={primary: "已确认", **SHARED_COMMON_ACTION_RULES},
        negative_actions=tuple(SHARED_NEGATIVE_ACTIONS),
    )


def legacy_action_definition(module: str) -> ActionDefinition:
    """旧版完整定义：行为与切换前的旧页面一致，自包含、不依赖共享侧常量。"""
    snapshot = LEGACY_DEFINITIONS[module]
    return ActionDefinition(
        module=module,
        primary_action=snapshot["primary_action"],
        status_order=tuple(snapshot["status_order"]),
        action_rules=dict(snapshot["action_rules"]),
        negative_actions=tuple(snapshot["negative_actions"]),
    )


def _diff_module(module: str) -> dict[str, Any]:
    """分别按旧调用与共用定义解析同一模块，逐项比对起止状态与失败含义。"""
    legacy = legacy_action_definition(module)
    shared = shared_action_definition(module)
    diffs: list[dict[str, Any]] = []
    for action, legacy_target in legacy.action_rules.items():
        shared_target = shared.action_rules.get(action)
        if shared_target is None:
            diffs.append({
                "action": action, "issue": "共用定义缺少旧页面已支持的动作",
                "legacy_target": legacy_target, "shared_target": None,
            })
        elif shared_target != legacy_target:
            diffs.append({
                "action": action, "issue": "动作目标状态不一致",
                "legacy_target": legacy_target, "shared_target": shared_target,
            })
    for action, shared_target in shared.action_rules.items():
        if action not in legacy.action_rules:
            diffs.append({
                "action": action, "issue": "共用定义新增未经旧页面验证的动作",
                "legacy_target": None, "shared_target": shared_target,
            })
    if list(shared.status_order) != list(legacy.status_order):
        diffs.append({
            "action": "*", "issue": "状态顺序不一致",
            "legacy_target": list(legacy.status_order),
            "shared_target": list(shared.status_order),
        })
    for action in sorted(set(legacy.negative_actions) - set(shared.negative_actions)):
        diffs.append({"action": action, "issue": "共用定义丢失负向动作的失败含义"})
    for action in sorted(set(shared.negative_actions) - set(legacy.negative_actions)):
        diffs.append({"action": action, "issue": "共用定义新增负向动作的失败含义"})
    return {"module": module, "primary_action": shared.primary_action, "diffs": diffs}


def rehearse_action_switch() -> dict[str, Any]:
    """切换预演：分别验证两个模块的旧调用及共用定义结果，并列出受影响动作。"""
    modules = {module: _diff_module(module) for module in PRIMARY_ACTIONS}
    affected = sorted({
        diff["action"]
        for result in modules.values()
        for diff in result["diffs"]
    })
    return {
        "ready": all(not result["diffs"] for result in modules.values()),
        "modules": modules,
        "affected_actions": affected,
    }


def resolve_action_definition(module: str) -> ActionDefinition:
    """取用定义：两个模块的共用定义同时就绪才用新版，否则保留完整旧定义。"""
    if rehearse_action_switch()["ready"]:
        return shared_action_definition(module)
    return legacy_action_definition(module)
