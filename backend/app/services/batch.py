"""生产批次领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class BatchService(BaseModuleService):
    MODULE = "batch"
    ENTITY = "生产批次"
    OPERATION_TERM = "开始投料"
    ACTION_HOLD = None
    LIST_FIELDS = ["批次编号", "产品名称", "计划产量", "生产日期", "责任人", "备注"]
    REQUIRED_FIELDS = ["批次编号", "产品名称", "计划产量"]
    STATUS_ORDER = ["待投料", "生产中", "待放行", "已放行"]
    ACTION_RULES = {"开始投料": "生产中", "转入待放行": "待放行", "批准放行": "已放行"}
    NEGATIVE_ACTIONS = []
