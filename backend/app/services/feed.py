"""投料记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class FeedService(BaseModuleService):
    MODULE = "feed"
    ENTITY = "投料记录"
    OPERATION_TERM = "确认投料"
    ACTION_HOLD = None
    LIST_FIELDS = ["投料编号", "批次编号", "原料批号", "投料数量", "操作人", "备注"]
    REQUIRED_FIELDS = ["投料编号", "批次编号", "原料批号"]
    STATUS_ORDER = ["待投料", "已投料", "已复核", "已撤回"]
    ACTION_RULES = {"确认投料": "已投料", "提交复核": "已复核", "撤回投料": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回投料"]
