"""检验记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class InspectService(BaseModuleService):
    MODULE = "inspect"
    ENTITY = "检验单"
    OPERATION_TERM = "登记检验"
    ACTION_HOLD = None
    LIST_FIELDS = ["检验单号", "批次编号", "检验项目", "检验结论", "检验人", "备注"]
    REQUIRED_FIELDS = ["检验单号", "批次编号", "检验项目"]
    STATUS_ORDER = ["待检验", "已检验", "不合格", "已复检"]
    ACTION_RULES = {"登记检验": "已检验", "判定不合格": "不合格", "发起复检": "已复检"}
    NEGATIVE_ACTIONS = []
