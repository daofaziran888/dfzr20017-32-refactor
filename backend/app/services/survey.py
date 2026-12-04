"""田野调查领域服务：记录实地考察发现，触发修复建议。"""
from __future__ import annotations

from typing import Any

from app.services.action_definitions import resolve_action_definition
from app.services.base import BaseModuleService
from app.business import check_survey_triggers_restoration, get_heritage_item_names

# 动作定义取自共用入口：骨架共享，专有办理动作固定为提交报告
_DEFINITION = resolve_action_definition("survey")


class SurveyService(BaseModuleService):
    MODULE = "survey"
    ENTITY = "调查报告"
    OPERATION_TERM = _DEFINITION.primary_action
    ACTION_HOLD = None
    LIST_FIELDS = ["调查地点", "调查对象", "发现内容", "调查日期", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["调查地点", "调查对象", "发现内容"]
    STATUS_ORDER = list(_DEFINITION.status_order)
    ACTION_RULES = dict(_DEFINITION.action_rules)
    NEGATIVE_ACTIONS = list(_DEFINITION.negative_actions)

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        findings = values.get("发现内容", "")
        if check_survey_triggers_restoration(findings):
            values["备注说明"] = (values.get("备注说明", "") +
                                   "[建议：发现内容涉及病害，建议启动修复保护]").strip()
        return super()._create_entry(values)
