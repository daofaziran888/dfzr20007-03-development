"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class PollutionSrcService(BaseModuleService):
    MODULE = "pollution_src"
    ENTITY = "污染源"
    OPERATION_TERM = "登记污染源"
    LIST_FIELDS = ["污染源名称", "排放口位置", "主要污染物", "排放规律", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["污染源名称", "排放口位置", "主要污染物"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记污染源": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
