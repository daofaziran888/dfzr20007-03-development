"""领域服务注册表：通用资源路由按模块 key 分派到独立业务服务。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.water_body import WaterBodyService
from app.services.sample_point import SamplePointService
from app.services.water_quality import WaterQualityService
from app.services.alert_rule import AlertRuleService
from app.services.alert_event import AlertEventService
from app.services.pollution_src import PollutionSrcService
from app.services.discharge_rec import DischargeRecService
from app.services.rectify_order import RectifyOrderService
from app.services.rectify_prog import RectifyProgService
from app.services.eco_restore import EcoRestoreService
from app.services.restore_check import RestoreCheckService
from app.services.river_patrol import RiverPatrolService
from app.services.monitor_stn import MonitorStnService
from app.services.algae_ctrl import AlgaeCtrlService
from app.services.sediment import SedimentService
from app.services.wetland import WetlandService
from app.services.justice_case import JusticeCaseService
from app.services.public_report import PublicReportService

SERVICES: dict[str, BaseModuleService] = {
    "water_body": WaterBodyService(),
    "sample_point": SamplePointService(),
    "water_quality": WaterQualityService(),
    "alert_rule": AlertRuleService(),
    "alert_event": AlertEventService(),
    "pollution_src": PollutionSrcService(),
    "discharge_rec": DischargeRecService(),
    "rectify_order": RectifyOrderService(),
    "rectify_prog": RectifyProgService(),
    "eco_restore": EcoRestoreService(),
    "restore_check": RestoreCheckService(),
    "river_patrol": RiverPatrolService(),
    "monitor_stn": MonitorStnService(),
    "algae_ctrl": AlgaeCtrlService(),
    "sediment": SedimentService(),
    "wetland": WetlandService(),
    "justice_case": JusticeCaseService(),
    "public_report": PublicReportService(),
}


def service_for(module: str) -> BaseModuleService | None:
    return SERVICES.get(module)
