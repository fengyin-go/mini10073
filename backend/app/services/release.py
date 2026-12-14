"""出厂放行领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ReleaseService(BaseModuleService):
    MODULE = "release"
    ENTITY = "放行单"
    OPERATION_TERM = "批准放行"
    ACTION_HOLD = None
    LIST_FIELDS = ["放行单号", "批次编号", "放行数量", "放行人", "放行时间", "备注"]
    REQUIRED_FIELDS = ["放行单号", "批次编号", "放行数量"]
    STATUS_ORDER = ["待放行", "已放行", "已扣留", "已撤回"]
    ACTION_RULES = {"批准放行": "已放行", "扣留批次": "已扣留", "撤回放行": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回放行"]
