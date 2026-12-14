"""原料批次领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class MaterialService(BaseModuleService):
    MODULE = "material"
    ENTITY = "原料批次"
    OPERATION_TERM = "登记检验"
    ACTION_HOLD = None
    LIST_FIELDS = ["原料批号", "原料名称", "供应商名称", "到货数量", "检验状态", "备注"]
    REQUIRED_FIELDS = ["原料批号", "原料名称", "供应商名称"]
    STATUS_ORDER = ["待检验", "已检验", "不合格", "已退货"]
    ACTION_RULES = {"登记检验": "已检验", "判定不合格": "不合格", "办理退货": "已退货"}
    NEGATIVE_ACTIONS = []
