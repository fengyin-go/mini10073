"""偏差处理领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class DeviationService(BaseModuleService):
    MODULE = "deviation"
    ENTITY = "偏差单"
    OPERATION_TERM = "启动调查"
    ACTION_HOLD = None
    LIST_FIELDS = ["偏差单号", "批次编号", "偏差描述", "影响范围", "责任人", "备注"]
    REQUIRED_FIELDS = ["偏差单号", "批次编号", "偏差描述"]
    STATUS_ORDER = ["待调查", "调查中", "已结论", "已关闭"]
    ACTION_RULES = {"启动调查": "调查中", "给出结论": "已结论", "关闭偏差": "已关闭"}
    NEGATIVE_ACTIONS = []
