"""领域服务注册表：通用资源路由按模块 key 分派到独立业务服务。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.batch import BatchService
from app.services.material import MaterialService
from app.services.feed import FeedService
from app.services.kill import KillService
from app.services.fill import FillService
from app.services.retain import RetainService
from app.services.inspect import InspectService
from app.services.release import ReleaseService
from app.services.ship import ShipService
from app.services.line import LineService
from app.services.clean import CleanService
from app.services.deviation import DeviationService
from app.services.supplier import SupplierService
from app.services.shift import ShiftService
from app.services.quality import QualityService
from app.services.report import ReportService
from app.services.audit import AuditService
from app.services.trace import TraceService
from app.services.recall import RecallService
from app.services.coldroom import ColdroomService

SERVICES: dict[str, BaseModuleService] = {
    "batch": BatchService(),
    "material": MaterialService(),
    "feed": FeedService(),
    "kill": KillService(),
    "fill": FillService(),
    "retain": RetainService(),
    "inspect": InspectService(),
    "release": ReleaseService(),
    "ship": ShipService(),
    "line": LineService(),
    "clean": CleanService(),
    "deviation": DeviationService(),
    "supplier": SupplierService(),
    "shift": ShiftService(),
    "quality": QualityService(),
    "report": ReportService(),
    "audit": AuditService(),
    "trace": TraceService(),
    "recall": RecallService(),
    "coldroom": ColdroomService(),
}


def service_for(module: str) -> BaseModuleService | None:
    return SERVICES.get(module)
