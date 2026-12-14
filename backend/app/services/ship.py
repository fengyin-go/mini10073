"""发货交接领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ShipService(BaseModuleService):
    MODULE = "ship"
    ENTITY = "发货单"
    OPERATION_TERM = "确认发货"
    ACTION_HOLD = None
    LIST_FIELDS = ["发货单号", "批次编号", "收货单位", "发货数量", "发货人", "备注"]
    REQUIRED_FIELDS = ["发货单号", "批次编号", "收货单位"]
    STATUS_ORDER = ["待发货", "已发货", "已签收", "已退回"]
    ACTION_RULES = {"确认发货": "已发货", "登记签收": "已签收", "退回发货": "已退回"}
    NEGATIVE_ACTIONS = []
