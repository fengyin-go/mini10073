"""冷藏库领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ColdroomService(BaseModuleService):
    MODULE = "coldroom"
    ENTITY = "冷藏库"
    OPERATION_TERM = "启用库房"
    ACTION_HOLD = None
    LIST_FIELDS = ["库房编号", "库房名称", "设定温度", "当前温度", "责任人", "备注"]
    REQUIRED_FIELDS = ["库房编号", "库房名称", "设定温度"]
    STATUS_ORDER = ["待启用", "运行中", "温度异常", "已停用"]
    ACTION_RULES = {"启用库房": "运行中", "标记异常": "温度异常", "停用库房": "已停用"}
    NEGATIVE_ACTIONS = ["停用库房"]
