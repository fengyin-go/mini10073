"""清洗记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class CleanService(BaseModuleService):
    MODULE = "clean"
    ENTITY = "清洗记录"
    OPERATION_TERM = "开始清洗"
    ACTION_HOLD = None
    LIST_FIELDS = ["清洗编号", "产线编号", "清洗方式", "清洗时长", "操作人", "备注"]
    REQUIRED_FIELDS = ["清洗编号", "产线编号", "清洗方式"]
    STATUS_ORDER = ["待清洗", "清洗中", "已完成", "已复核"]
    ACTION_RULES = {"开始清洗": "清洗中", "完成清洗": "已完成", "提交复核": "已复核"}
    NEGATIVE_ACTIONS = []
