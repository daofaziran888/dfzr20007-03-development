"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class WaterQualityService(BaseModuleService):
    MODULE = "water_quality"
    ENTITY = "检测记录"
    OPERATION_TERM = "记录检测"
    LIST_FIELDS = ["采样日期", "pH值", "溶解氧", "氨氮浓度", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["采样日期", "pH值", "溶解氧"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"记录检测": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
