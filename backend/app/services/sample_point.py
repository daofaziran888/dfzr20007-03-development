"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class SamplePointService(BaseModuleService):
    MODULE = "sample_point"
    ENTITY = "采样点位"
    OPERATION_TERM = "确认点位"
    LIST_FIELDS = ["点位坐标", "采样深度", "监测指标", "采样频次", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["点位坐标", "采样深度", "监测指标"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认点位": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
