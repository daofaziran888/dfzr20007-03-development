"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class AlertEventService(BaseModuleService):
    MODULE = "alert_event"
    ENTITY = "预警通知"
    OPERATION_TERM = "签发预警"
    LIST_FIELDS = ["超标指标", "实测数值", "所属水域", "触发时刻", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["超标指标", "实测数值", "所属水域"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"签发预警": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
