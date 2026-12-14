"""灌装记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class FillService(BaseModuleService):
    MODULE = "fill"
    ENTITY = "灌装记录"
    OPERATION_TERM = "开始灌装"
    ACTION_HOLD = None
    LIST_FIELDS = ["灌装编号", "批次编号", "灌装线号", "灌装数量", "操作人", "备注"]
    REQUIRED_FIELDS = ["灌装编号", "批次编号", "灌装线号"]
    STATUS_ORDER = ["待灌装", "灌装中", "已完成", "已作废"]
    ACTION_RULES = {"开始灌装": "灌装中", "完成灌装": "已完成", "作废灌装": "已作废"}
    NEGATIVE_ACTIONS = ["作废灌装"]
