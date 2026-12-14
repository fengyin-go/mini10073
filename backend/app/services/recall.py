"""召回单领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class RecallService(BaseModuleService):
    MODULE = "recall"
    ENTITY = "召回单"
    OPERATION_TERM = "发起召回"
    ACTION_HOLD = None
    LIST_FIELDS = ["召回单号", "批次编号", "召回原因", "召回数量", "发起人", "备注"]
    REQUIRED_FIELDS = ["召回单号", "批次编号", "召回原因"]
    STATUS_ORDER = ["待发起", "召回中", "已完成", "已关闭"]
    ACTION_RULES = {"发起召回": "召回中", "完成召回": "已完成", "关闭召回": "已关闭"}
    NEGATIVE_ACTIONS = []
