"""偏差处理领域服务：给出结论会把批次挂起，关闭偏差会按剩余未结案单据重算挂起标记。

关闭偏差必须由责任人之外的人完成，结论内容必须写清楚；
关闭之后批次的质量挂起标记不是直接清零，而是按还剩哪些未关闭的偏差单和不合格结论重算。
"""
from __future__ import annotations

from typing import Any

from app.services.base import (
    BaseModuleService,
    refresh_batch_hold,
    reject,
    text_of,
)
from app.store import store


class DeviationService(BaseModuleService):
    MODULE = "deviation"
    ENTITY = "偏差单"
    LIST_FIELDS = ["偏差单号", "批次编号", "偏差描述", "影响范围", "责任人", "备注"]
    DETAIL_FIELDS = ["结论内容", "关闭人"]
    REQUIRED_FIELDS = ["偏差单号", "批次编号", "偏差描述", "责任人"]
    STATUS_ORDER = ["待调查", "调查中", "已结论", "已关闭"]
    ACTION_RULES = {"启动调查": "调查中", "给出结论": "已结论", "关闭偏差": "已关闭"}
    TRANSITIONS = {
        "启动调查": ["待调查"],
        "给出结论": ["调查中"],
        "关闭偏差": ["已结论"],
    }
    CLOSED_STATUSES = ["已关闭"]
    LINKS = [{"label": "生产批次", "module": "batch", "field": "批次编号"}]

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        code = text_of(record, "偏差单号")
        if store.find_by("deviation", "偏差单号", code) is not None:
            reject(f"偏差单号 {code} 已经存在，不能重复登记")
        if store.find_by("batch", "批次编号", text_of(record, "批次编号")) is None:
            reject(f"批次 {text_of(record, '批次编号')} 不存在，偏差单号 {code} 无法登记")

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        for field, default in (("结论内容", ""), ("关闭人", "")):
            entry.setdefault(field, default)
        refresh_batch_hold(text_of(entry, "批次编号"))

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "偏差单号")
        if action == "启动调查":
            if not operator:
                reject(f"偏差单号 {code} 启动调查时必须带上调查人")
            if not text_of(entry, "责任人"):
                reject(f"偏差单号 {code} 还没有责任人，不能启动调查")
        elif action == "给出结论":
            conclusion = str(values.get("结论内容") or entry.get("结论内容") or "").strip()
            if not conclusion:
                reject(f"偏差单号 {code} 给出结论时必须写明结论内容")
            entry["结论内容"] = conclusion
        elif action == "关闭偏差":
            if not operator:
                reject(f"偏差单号 {code} 关闭时必须带上关闭人")
            if operator == text_of(entry, "责任人"):
                reject(
                    f"偏差单号 {code} 的责任人是 {text_of(entry, '责任人')}，"
                    f"{operator} 不能自己关闭自己负责的偏差"
                )
            entry["关闭人"] = operator

    def after(self, entry, action, operator, snapshot) -> None:
        if action in ("给出结论", "关闭偏差"):
            refresh_batch_hold(text_of(entry, "批次编号"))

    def related(self, entry) -> list[dict[str, Any]]:
        batch_code = text_of(entry, "批次编号")
        result: list[dict[str, Any]] = []
        batch = store.find_by("batch", "批次编号", batch_code)
        if batch is not None:
            result.append({
                "module": "batch",
                "label": f"生产批次 {batch_code}",
                "id": batch["id"],
                "status": batch["status"],
                "summary": f"质量挂起：{'是' if batch.get('质量挂起') else '否'}",
            })
        for row in store.where("inspect", 批次编号=batch_code):
            result.append({
                "module": "inspect",
                "label": f"检验单 {row['检验单号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"{row.get('检验项目')}：{row.get('检验结论') or '待出'}",
            })
        for row in store.where("release", 批次编号=batch_code):
            result.append({
                "module": "release",
                "label": f"放行单 {row['放行单号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"放行 {row.get('放行数量')}",
            })
        return result
