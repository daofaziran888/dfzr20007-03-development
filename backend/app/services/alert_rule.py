"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class AlertRuleService(BaseModuleService):
    MODULE = "alert_rule"
    ENTITY = "规则配置"
    OPERATION_TERM = "配置规则"
    LIST_FIELDS = ["指标名称", "预警阈值", "触发等级", "通知对象", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["指标名称", "预警阈值", "触发等级"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"配置规则": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
