"""动作定义共用入口测试：收拢定义、切换预演、幂等重放与模块能力边界。"""
from __future__ import annotations

from app.services.action_definitions import (
    LEGACY_DEFINITIONS,
    PRIMARY_ACTIONS,
    legacy_action_definition,
    rehearse_action_switch,
    resolve_action_definition,
    shared_action_definition,
)


# ---- 共用入口与旧定义的一致性 ----

def test_shared_definition_matches_legacy_for_both_modules():
    """共用定义与两个模块的旧定义逐项一致：动作、起止状态、负向含义。"""
    for module in ("survey", "restoration"):
        shared = shared_action_definition(module)
        legacy = LEGACY_DEFINITIONS[module]
        assert shared.primary_action == PRIMARY_ACTIONS[module]
        assert list(shared.status_order) == legacy["status_order"]
        assert shared.action_rules == legacy["action_rules"]
        assert list(shared.negative_actions) == legacy["negative_actions"]


def test_rehearsal_ready_when_definitions_aligned():
    """切换预演：旧调用与共用定义结果一致时就绪，无受影响动作。"""
    report = rehearse_action_switch()
    assert report["ready"] is True
    assert report["affected_actions"] == []
    assert set(report["modules"]) == {"survey", "restoration"}
    for result in report["modules"].values():
        assert result["diffs"] == []


def test_rehearsal_points_out_affected_actions(monkeypatch):
    """共用定义被破坏时，预演指出受影响的业务动作。"""
    monkeypatch.setitem(PRIMARY_ACTIONS, "restoration", "提交报告")
    report = rehearse_action_switch()
    assert report["ready"] is False
    # 修复保护的专有动作被换掉：旧动作缺失、新动作未验证，都要点名
    assert "启动修复" in report["affected_actions"]
    assert "提交报告" in report["affected_actions"]
    assert report["modules"]["restoration"]["diffs"] != []
    # 田野调查自身定义未受影响
    assert report["modules"]["survey"]["diffs"] == []


def test_resolve_falls_back_to_legacy_when_not_simultaneously_ready(monkeypatch):
    """共用入口没同时准备好时，两个模块都回退到完整旧定义，不混用半套。"""
    monkeypatch.setitem(PRIMARY_ACTIONS, "restoration", "提交报告")
    expected_primary = {"survey": "提交报告", "restoration": "启动修复"}
    for module in ("survey", "restoration"):
        resolved = resolve_action_definition(module)
        legacy = legacy_action_definition(module)
        assert resolved.action_rules == legacy.action_rules
        assert resolved.status_order == legacy.status_order
        assert resolved.negative_actions == legacy.negative_actions
        # 旧定义完整可用：专有动作与公共动作都在
        assert expected_primary[module] in resolved.action_rules
        assert "提交确认" in resolved.action_rules
        assert "撤回记录" in resolved.action_rules


def test_resolve_uses_shared_definition_when_ready():
    """两个模块的共用定义同时就绪时，取用新版。"""
    for module in ("survey", "restoration"):
        resolved = resolve_action_definition(module)
        assert resolved == shared_action_definition(module)


# ---- 服务从共用入口取定义，行为保持旧版 ----

def test_services_consume_shared_entry_with_legacy_behavior():
    from app.services.restoration import RestorationService
    from app.services.survey import SurveyService

    for svc_class, module in ((SurveyService, "survey"), (RestorationService, "restoration")):
        legacy = LEGACY_DEFINITIONS[module]
        assert svc_class.STATUS_ORDER == legacy["status_order"]
        assert svc_class.ACTION_RULES == legacy["action_rules"]
        assert svc_class.NEGATIVE_ACTIONS == legacy["negative_actions"]
        assert svc_class.OPERATION_TERM == PRIMARY_ACTIONS[module]
    assert SurveyService.OPERATION_TERM == "提交报告"
    assert RestorationService.OPERATION_TERM == "启动修复"


def test_modules_do_not_cross_actions():
    """模块按各自能力解析动作：提交报告不会做成启动修复，反之亦然。"""
    from app.services.restoration import RestorationService
    from app.services.survey import SurveyService

    ssvc = SurveyService()
    entry, _ = ssvc.create_entry({
        "调查地点": "苏州", "调查对象": "古绣品", "发现内容": "保存良好",
    })
    result, msg = ssvc.run_action(entry["id"], "启动修复")
    assert result is None
    assert "不属于survey可执行范围" in msg

    rsvc = RestorationService()
    entry, _ = rsvc.create_entry({
        "修复对象": "古绣品", "病害描述": "虫蛀", "修复方案": "物理加固",
    })
    result, msg = rsvc.run_action(entry["id"], "提交报告")
    assert result is None
    assert "不属于restoration可执行范围" in msg


# ---- 旧动作流程与失败含义保持现有规则 ----

def test_survey_full_flow_and_withdraw_semantics():
    from app.services.survey import SurveyService

    svc = SurveyService()
    entry, _ = svc.create_entry({
        "调查地点": "苏州", "调查对象": "古绣品", "发现内容": "发现虫蛀病害",
    })
    assert entry["status"] == "草稿"
    assert "修复保护" in entry["备注说明"]

    entry, _ = svc.run_action(entry["id"], "提交确认")
    assert entry["status"] == "待确认"
    assert entry["pending"] is True

    entry, _ = svc.run_action(entry["id"], "提交报告")
    assert entry["status"] == "已确认"
    assert entry["pending"] is False

    entry, _ = svc.run_action(entry["id"], "撤回记录")
    assert entry["status"] == "已撤回"
    assert entry["abnormal"] is True


def test_restoration_start_consumes_confirmed_survey_reference():
    """启动修复仍消费已确认调查提供的病害参考。"""
    from app.services.restoration import RestorationService
    from app.services.survey import SurveyService

    ssvc = SurveyService()
    s_entry, _ = ssvc.create_entry({
        "调查地点": "苏州", "调查对象": "古绣品", "发现内容": "病害严重，织物开裂",
    })
    ssvc.run_action(s_entry["id"], "提交报告")

    rsvc = RestorationService()
    r_entry, _ = rsvc.create_entry({
        "修复对象": "古绣品", "病害描述": "虫蛀、褪色", "修复方案": "物理加固",
    })
    entry, msg = rsvc.run_action(r_entry["id"], "启动修复")
    assert entry is not None
    assert entry["status"] == "已确认"
    assert "[参考：田野调查已记录相关病害信息]" in entry["备注说明"]


# ---- 重复提交：区分已生效与待重新办理 ----

def test_replay_survey_submit_after_reconnect():
    """断线重连后重复提交报告：原动作已生效则不再跑一次，回执可区分。"""
    from app.services.survey import SurveyService

    svc = SurveyService()
    entry, _ = svc.create_entry({
        "调查地点": "苏州", "调查对象": "古绣品", "发现内容": "保存良好",
    })
    entry, msg = svc.run_action(entry["id"], "提交报告")
    assert entry["status"] == "已确认"
    assert "无需重复办理" not in msg

    replayed, msg = svc.run_action(entry["id"], "提交报告")
    assert replayed is not None
    assert replayed["status"] == "已确认"
    assert "原动作已生效" in msg
    # 下一次取用仍按真实状态
    assert svc.get_entry(entry["id"])["status"] == "已确认"


def test_replay_restoration_start_does_not_duplicate_reference():
    """启动修复重复提交：调查参考备注只追加一次。"""
    from app.services.restoration import RestorationService
    from app.services.survey import SurveyService

    ssvc = SurveyService()
    s_entry, _ = ssvc.create_entry({
        "调查地点": "苏州", "调查对象": "古绣品", "发现内容": "病害严重",
    })
    ssvc.run_action(s_entry["id"], "提交报告")

    rsvc = RestorationService()
    r_entry, _ = rsvc.create_entry({
        "修复对象": "古绣品", "病害描述": "虫蛀", "修复方案": "物理加固",
    })
    rsvc.run_action(r_entry["id"], "启动修复")
    replayed, msg = rsvc.run_action(r_entry["id"], "启动修复")
    assert "原动作已生效" in msg
    assert replayed["备注说明"].count("[参考：田野调查已记录相关病害信息]") == 1


def test_replay_withdraw_and_pending_reprocess_distinction():
    """已撤回的重复撤回提示已生效；未生效的动作仍按正常办理返回。"""
    from app.services.survey import SurveyService

    svc = SurveyService()
    entry, _ = svc.create_entry({
        "调查地点": "苏州", "调查对象": "古绣品", "发现内容": "保存良好",
    })
    svc.run_action(entry["id"], "撤回记录")
    replayed, msg = svc.run_action(entry["id"], "撤回记录")
    assert replayed["status"] == "已撤回"
    assert "原动作已生效" in msg

    # 动作未生效过的记录：正常办理，回执不含已生效提示
    other, _ = svc.create_entry({
        "调查地点": "杭州", "调查对象": "石刻", "发现内容": "风化",
    })
    processed, msg = svc.run_action(other["id"], "提交确认")
    assert processed["status"] == "待确认"
    assert "无需重复办理" not in msg


def test_survey_replay_does_not_leak_into_restoration():
    """调查侧已生效的提交不会被当作修复动作处理。"""
    from app.services.restoration import RestorationService
    from app.services.survey import SurveyService

    ssvc = SurveyService()
    s_entry, _ = ssvc.create_entry({
        "调查地点": "苏州", "调查对象": "古绣品", "发现内容": "病害严重",
    })
    ssvc.run_action(s_entry["id"], "提交报告")
    _, msg = ssvc.run_action(s_entry["id"], "提交报告")
    assert "原动作已生效" in msg

    # 修复侧同名记录仍是待发起状态，不受调查侧提交影响
    rsvc = RestorationService()
    r_entry, _ = rsvc.create_entry({
        "修复对象": "古绣品", "病害描述": "虫蛀", "修复方案": "物理加固",
    })
    assert rsvc.get_entry(r_entry["id"])["status"] == "草稿"


# ---- 预演接口 ----

def test_rehearsal_endpoint():
    from app.main import app as fastapi_app
    from fastapi.testclient import TestClient

    response = TestClient(fastapi_app).get("/api/business/action-switch-rehearsal")
    assert response.status_code == 200
    data = response.json()
    assert data["ready"] is True
    assert data["affected_actions"] == []
    assert set(data["modules"]) == {"survey", "restoration"}
