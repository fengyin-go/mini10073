"""供应商领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class SupplierService(BaseModuleService):
    MODULE = "supplier"
    ENTITY = "供应商"
    OPERATION_TERM = "准入供应商"
    ACTION_HOLD = None
    LIST_FIELDS = ["供应商编号", "供应商名称", "供货品类", "资质状态", "联系人", "备注"]
    REQUIRED_FIELDS = ["供应商编号", "供应商名称", "供货品类"]
    STATUS_ORDER = ["待审核", "已准入", "已暂停", "已清退"]
    ACTION_RULES = {"准入供应商": "已准入", "暂停供应商": "已暂停", "清退供应商": "已清退"}
    NEGATIVE_ACTIONS = []
