"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class SedimentService(BaseModuleService):
    MODULE = "sediment"
    ENTITY = "清淤工程"
    OPERATION_TERM = "登记清淤"
    LIST_FIELDS = ["清淤河段", "淤泥厚度", "清淤方量", "处置去向", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["清淤河段", "淤泥厚度", "清淤方量"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记清淤": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
