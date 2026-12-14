"""留样记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class RetainService(BaseModuleService):
    MODULE = "retain"
    ENTITY = "留样"
    OPERATION_TERM = "登记留样"
    ACTION_HOLD = None
    LIST_FIELDS = ["留样编号", "批次编号", "留样数量", "留样位置", "留样人", "备注"]
    REQUIRED_FIELDS = ["留样编号", "批次编号", "留样数量"]
    STATUS_ORDER = ["待留样", "已留样", "已到期", "已销毁"]
    ACTION_RULES = {"登记留样": "已留样", "标记到期": "已到期", "销毁留样": "已销毁"}
    NEGATIVE_ACTIONS = []
