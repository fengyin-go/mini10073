"""生产线领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class LineService(BaseModuleService):
    MODULE = "line"
    ENTITY = "生产线"
    OPERATION_TERM = "启用产线"
    ACTION_HOLD = None
    LIST_FIELDS = ["产线编号", "产线名称", "设计产能", "负责人", "启用状态", "备注"]
    REQUIRED_FIELDS = ["产线编号", "产线名称", "设计产能"]
    STATUS_ORDER = ["待启用", "运行中", "停机清洗", "已停用"]
    ACTION_RULES = {"启用产线": "运行中", "转入清洗": "停机清洗", "停用产线": "已停用"}
    NEGATIVE_ACTIONS = ["停用产线"]
