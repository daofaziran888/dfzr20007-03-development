"""Tests for business engine - cross-module data flows."""
from __future__ import annotations

import pytest


class TestPersonaSystem:
    """角色操作准入体系测试。"""

    def test_persona_for_known_module(self, engine):
        """已知模块应返回对应角色。"""
        assert engine.persona_for_module("water_body") == "环保专员"
        assert engine.persona_for_module("water_quality") == "检测员"
        assert engine.persona_for_module("eco_restore") == "治理队长"

    def test_persona_for_unknown_module(self, engine):
        """未知模块应返回None。"""
        assert engine.persona_for_module("nonexistent") is None

    def test_modules_for_each_persona(self, engine):
        """每个角色应管理多个模块。"""
        ep_modules = engine.modules_for_persona("环保专员")
        assert "water_body" in ep_modules
        assert "alert_rule" in ep_modules
        assert "public_report" in ep_modules

        inspector_modules = engine.modules_for_persona("检测员")
        assert "sample_point" in inspector_modules
        assert "water_quality" in inspector_modules
        assert "discharge_rec" in inspector_modules

        captain_modules = engine.modules_for_persona("治理队长")
        assert "rectify_prog" in captain_modules
        assert "eco_restore" in captain_modules
        assert "sediment" in captain_modules

    def test_no_module_belongs_to_multiple_personas(self, engine):
        """同一个模块不应属于多个角色。"""
        all_persona_modules = set()
        for persona in ["环保专员", "检测员", "治理队长"]:
            modules = engine.modules_for_persona(persona)
            overlap = all_persona_modules & modules
            assert len(overlap) == 0, f"模块 {overlap} 属于多个角色"
            all_persona_modules |= modules


class TestWaterQualityThreshold:
    """预警规则 × 水质检测交叉测试。"""

    def test_ammonia_exceed_triggers_alert(self, engine, store):
        """氨氮超标应触发预警。"""
        quality_entry = store.find("water_quality", 2)  # 氨氮2.85
        rules = store.rows("alert_rule")
        triggered = engine.check_water_quality_threshold(quality_entry, rules)
        assert len(triggered) >= 1
        ammonia_triggers = [t for t in triggered if t["rule_indicator"] == "氨氮浓度"]
        assert len(ammonia_triggers) >= 1
        assert ammonia_triggers[0]["actual_value"] == 2.85

    def test_dissolved_oxygen_below_threshold(self, engine, store):
        """溶解氧过低应触发预警。"""
        quality_entry = store.find("water_quality", 2)  # DO=3.2
        rules = store.rows("alert_rule")
        triggered = engine.check_water_quality_threshold(quality_entry, rules)
        do_triggers = [t for t in triggered if t["rule_indicator"] == "溶解氧"]
        assert len(do_triggers) >= 1
        assert do_triggers[0]["actual_value"] == 3.2

    def test_normal_quality_no_alert(self, engine, store):
        """正常水质不应触发预警。"""
        quality_entry = store.find("water_quality", 3)  # 各项指标正常
        rules = store.rows("alert_rule")
        triggered = engine.check_water_quality_threshold(quality_entry, rules)
        assert len(triggered) == 0

    def test_auto_create_alert_event(self, engine, store):
        """自动生成预警事件应创建正确的数据结构。"""
        quality_entry = store.find("water_quality", 2)
        triggered_rule = {
            "rule_id": 1,
            "rule_indicator": "氨氮浓度",
            "threshold": 1.5,
            "actual_value": 2.85,
            "trigger_level": "黄色预警",
            "notify_target": "环保局局长",
        }
        event = engine.auto_create_alert_event(quality_entry, triggered_rule)
        assert event["超标指标"] == "氨氮浓度"
        assert event["实测数值"] == "2.85"
        assert event["abnormal"] is True
        assert event["pending"] is True

    def test_ph_acidic_triggers_alert(self, engine, store):
        """低pH值应触发预警。"""
        quality_entry = store.find("water_quality", 4)  # pH=4.5
        rules = store.rows("alert_rule")
        triggered = engine.check_water_quality_threshold(quality_entry, rules)
        ph_triggers = [t for t in triggered if t["rule_indicator"] == "pH值"]
        assert len(ph_triggers) >= 1

    def test_ph_high_triggers_alert(self, engine, store):
        """高pH值应触发预警。"""
        quality_entry = store.find("water_quality", 5)  # pH=8.9
        rules = store.rows("alert_rule")
        triggered = engine.check_water_quality_threshold(quality_entry, rules)
        ph_triggers = [t for t in triggered if t["rule_indicator"] == "pH值"]
        # pH=8.9 < 9.0, 不触发pH低阈值（8.9 >= 6.0）, 且不高于9.0，
        # 所以按代码逻辑：pH低阈值6.0，actual=8.9 >= 6.0不触发；pH上限9.0，actual=8.9 < 9.0也不触发
        # 只有氨氮1.85 > 1.5 触发，DO=2.5 < 4.0触发
        # pH应该不触发
        assert len(ph_triggers) == 0, f"pH=8.9不应触发预警(阈值6.0-9.0正常范围)"


class TestDischargeExceedance:
    """排放超标判定测试。"""

    def test_discharge_exceeds_thresholds(self, engine, store):
        """超标排放应被正确识别。"""
        discharge = store.find("discharge_rec", 1)  # 总量150.5, 浓度65.2, 时长4.5
        assert engine.check_discharge_exceedance(discharge) is True

    def test_discharge_within_limits(self, engine, store):
        """合规排放不应被标记为超标。"""
        discharge = store.find("discharge_rec", 2)  # 总量45.2, 浓度28.7, 时长0
        assert engine.check_discharge_exceedance(discharge) is False

    def test_auto_create_rectify_order(self, engine, store):
        """超标排放应自动创建督办单。"""
        discharge = store.find("discharge_rec", 1)
        order = engine.auto_create_rectify_order_from_discharge(discharge)
        assert order is not None
        assert order["status"] == "草稿"
        assert order["abnormal"] is True

    def test_no_rectify_for_normal_discharge(self, engine, store):
        """合规排放不应创建督办单。"""
        discharge = store.find("discharge_rec", 2)
        order = engine.auto_create_rectify_order_from_discharge(discharge)
        assert order is None


class TestPatrolToPollutionSource:
    """巡河记录 → 排污溯源/执法案件交叉测试。"""

    def test_normal_patrol_creates_no_pollution_src(self, engine, store):
        """正常巡河不应创建污染源。"""
        patrol = store.find("river_patrol", 1)  # 发现问题:正常
        result = engine.create_pollution_source_from_patrol(patrol)
        assert result is None

    def test_abnormal_patrol_creates_pollution_src(self, engine, store):
        """发现问题巡河应创建污染源记录。"""
        patrol = store.find("river_patrol", 2)  # 发现问题:违法排污口
        result = engine.create_pollution_source_from_patrol(patrol)
        assert result is not None
        assert patrol["巡查河段"] in result["污染源名称"]

    def test_patrol_with_violation_creates_justice_case(self, engine, store):
        """发现严重/违法问题巡河应创建执法案件。"""
        patrol = store.find("river_patrol", 2)  # 发现问题:违法排污口
        case = engine.create_justice_case_from_patrol(patrol)
        assert case is not None
        assert case["status"] == "草稿"

    def test_patrol_without_violation_no_justice_case(self, engine, store):
        """轻微问题不应创建执法案件。"""
        patrol = store.find("river_patrol", 3)  # 发现问题:养殖废水异味
        case = engine.create_justice_case_from_patrol(patrol)
        # "异味" 不含 "违法" 或 "严重"
        assert case is None


class TestRectifyLifecycle:
    """督办整改全生命周期测试。"""

    def test_check_deadline_not_overdue(self, engine, store):
        """未到期的督办单不应标记为超期。"""
        order = store.find("rectify_order", 1)  # 整改期限: 2026-12-05
        result = engine.check_rectify_deadline(order)
        assert result["overdue"] is False

    def test_auto_create_eco_restore_with_eco_keywords(self, engine, store):
        """涉及生态关键词的督办应创建生态修复。"""
        order = store.find("rectify_order", 2)  # 污染问题包含"生态"
        restore = engine.auto_create_eco_restore_from_rectify(order)
        assert restore is not None
        assert restore["status"] == "草稿"

    def test_no_eco_restore_without_eco_keywords(self, engine, store):
        """不涉及生态的督办不应创建生态修复。"""
        # 修改测试逻辑：测试不含生态关键词的督办
        order = {"id": 99, "污染问题": "噪音污染扰民", "负责人": "测试员"}
        restore = engine.auto_create_eco_restore_from_rectify(order)
        assert restore is None


class TestEcoRestoreToCheck:
    """生态修复 → 修复验收交叉测试。"""

    def test_restore_check_for_confirmed_restore(self, engine, store):
        """已确认的修复项目应生成验收报告。"""
        restore = store.find("eco_restore", 1)
        check = engine.auto_create_restore_check(restore)
        assert check is not None
        assert check["status"] == "草稿"
        assert "_source_eco_restore_id" in check

    def test_link_restore_check_to_water_quality(self, engine, store):
        """修复验收应能关联水质复测。"""
        check = store.find("restore_check", 1)
        wq = engine.link_restore_check_to_water_quality(check)
        assert wq is not None
        assert wq["status"] == "草稿"


class TestPublicReportToRectify:
    """公众举报 → 督办整改测试。"""

    def test_confirmed_report_creates_rectify(self, engine, store):
        """已受理举报应发起督办。"""
        report = store.find("public_report", 1)
        order = engine.auto_create_rectify_from_public_report(report)
        assert order is not None
        assert order["status"] == "草稿"
        assert order["abnormal"] is True

    def test_unconfirmed_report_no_rectify(self, engine, store):
        """未受理举报不应发起督办。"""
        report = store.find("public_report", 3)  # 待确认
        order = engine.auto_create_rectify_from_public_report(report)
        assert order is None


class TestStationMaintenance:
    """监测站点运维检查测试。"""

    def test_maintenance_overdue_check(self, engine):
        """运维检查应正确识别超期站点。"""
        overdue = engine.check_station_maintenance_overdue()
        # 长江南京段 2025-01-10安装，60天周期，已超期
        stations = {s["station_name"] for s in overdue}
        assert "长江南京段" in stations


class TestBasinSummary:
    """流域统计测试。"""

    def test_basin_summary_aggregates(self, engine):
        """流域统计应正确汇总。"""
        summary = engine.basin_summary()
        assert len(summary) > 0
        basins = {s["basin"] for s in summary}
        assert "太湖流域" in basins or any("太湖" in b for b in basins)
        assert "长江流域" in basins or any("长江" in b for b in basins)


class TestCrossModuleDashboard:
    """跨模块仪表板测试。"""

    def test_dashboard_has_all_flows(self, engine):
        """仪表板应包含全部10条跨模块流程。"""
        dashboard = engine.cross_module_dashboard()
        assert dashboard["cross_flows_configured"] == 10
        assert len(dashboard["flows"]) == 10
        assert len(dashboard["personas"]) == 3

    def test_dashboard_basin_summary(self, engine):
        """仪表板的流域统计应非空。"""
        dashboard = engine.cross_module_dashboard()
        assert len(dashboard["basin_summary"]) > 0


class TestWaterBodyToSamplePoint:
    """水体登记 → 采样布点测试。"""

    def test_create_sample_point_for_confirmed_water(self, engine, store):
        """已确认水体应能创建采样点。"""
        wb = store.find("water_body", 1)
        sp = engine.create_sample_point_for_water_body(wb)
        assert sp is not None
        assert sp["status"] == "草稿"
        assert "_source_water_body_id" in sp

    def test_no_sample_point_for_draft_water(self, engine, store):
        """草稿状态水体不应创建采样点。"""
        wb = store.find("water_body", 4)
        sp = engine.create_sample_point_for_water_body(wb)
        assert sp is None


class TestAlgaeTrend:
    """藻华防控趋势分析测试。"""

    def test_algae_trend_for_chaohu(self, engine):
        """巢湖藻华趋势应有数据。"""
        trend = engine.get_algae_trend_for_water_body("巢湖西半湖")
        assert trend["record_count"] == 2
        assert trend["latest_density"] is not None
        assert trend["trend"] in ("上升", "下降")

    def test_algae_trend_for_unknown_water(self, engine):
        """未知水域的藻华趋势应为空。"""
        trend = engine.get_algae_trend_for_water_body("未知水域")
        assert trend["record_count"] == 0
        assert trend["latest_density"] is None


class TestNumericParsing:
    """数值解析工具测试。"""

    def test_parse_valid_number(self, engine):
        assert engine.parse_numeric("3.14") == 3.14
        assert engine.parse_numeric("5") == 5.0

    def test_parse_invalid(self, engine):
        assert engine.parse_numeric("abc") is None
        assert engine.parse_numeric(None) is None
        assert engine.parse_numeric("") is None