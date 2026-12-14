"""杀菌记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class KillService(BaseModuleService):
    MODULE = "kill"
    ENTITY = "杀菌记录"
    OPERATION_TERM = "开始杀菌"
    ACTION_HOLD = None
    LIST_FIELDS = ["杀菌编号", "批次编号", "杀菌方式", "杀菌温度", "操作人", "备注"]
    REQUIRED_FIELDS = ["杀菌编号", "批次编号", "杀菌方式"]
    STATUS_ORDER = ["待杀菌", "杀菌中", "已完成", "已作废"]
    ACTION_RULES = {"开始杀菌": "杀菌中", "完成杀菌": "已完成", "作废杀菌": "已作废"}
    NEGATIVE_ACTIONS = ["作废杀菌"]
