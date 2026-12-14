"""质量抽检领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class QualityService(BaseModuleService):
    MODULE = "quality"
    ENTITY = "抽检单"
    OPERATION_TERM = "登记抽检"
    ACTION_HOLD = None
    LIST_FIELDS = ["抽检单号", "批次编号", "抽检项目", "抽检结论", "抽检人", "备注"]
    REQUIRED_FIELDS = ["抽检单号", "批次编号", "抽检项目"]
    STATUS_ORDER = ["待抽检", "已抽检", "不合格", "已复检"]
    ACTION_RULES = {"登记抽检": "已抽检", "判定不合格": "不合格", "发起复检": "已复检"}
    NEGATIVE_ACTIONS = []
