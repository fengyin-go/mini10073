"""批次报告领域服务：提交报告要本批次已有确认过的检验结论，审核通过会开出审计记录。

审核必须由编制人之外的人完成并留下审核意见；审核通过会在审计记录里留下一条待归档的凭据，
退回报告会把审核人记下来，方便编制人知道是谁退的。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, new_code, reject, text_of
from app.store import store


class ReportService(BaseModuleService):
    MODULE = "report"
    ENTITY = "报告"
    LIST_FIELDS = ["报告编号", "批次编号", "报告类型", "编制人", "审核人", "备注"]
    DETAIL_FIELDS = ["审核意见", "退回原因", "审核时间"]
    REQUIRED_FIELDS = ["报告编号", "批次编号", "报告类型", "编制人"]
    STATUS_ORDER = ["草稿", "已提交", "已审核", "已退回"]
    ACTION_RULES = {"提交报告": "已提交", "审核通过": "已审核", "退回报告": "已退回"}
    TRANSITIONS = {
        "提交报告": ["草稿", "已退回"],
        "审核通过": ["已提交"],
        "退回报告": ["已提交"],
    }
    NEGATIVE_ACTIONS = ["退回报告"]
    CLOSED_STATUSES = ["已审核"]
    LINKS = [
        {"label": "生产批次", "module": "batch", "field": "批次编号"},
        {"label": "本批次检验单", "module": "inspect", "field": "批次编号"},
    ]

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        code = text_of(record, "报告编号")
        if store.find_by("report", "报告编号", code) is not None:
            reject(f"报告编号 {code} 已经存在，不能重复登记")
        if store.find_by("batch", "批次编号", text_of(record, "批次编号")) is None:
            reject(f"批次 {text_of(record, '批次编号')} 不存在，报告编号 {code} 无法登记")

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        for field, default in (("审核意见", ""), ("退回原因", ""), ("审核时间", "")):
            entry.setdefault(field, default)

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "报告编号")
        batch_code = text_of(entry, "批次编号")
        if action == "提交报告":
            confirmed = [row for row in store.where("inspect", 批次编号=batch_code)
                         if row["status"] in ("已检验", "已复检")]
            if not confirmed:
                reject(f"批次 {batch_code} 还没有确认过的检验结论，报告编号 {code} 不能提交")
        elif action == "审核通过":
            if not operator:
                reject(f"报告编号 {code} 审核通过时必须带上审核人")
            if operator == text_of(entry, "编制人"):
                reject(
                    f"报告编号 {code} 的编制人是 {text_of(entry, '编制人')}，"
                    f"{operator} 不能审核自己编的报告"
                )
            opinion = str(values.get("审核意见") or entry.get("审核意见") or "").strip()
            if not opinion:
                reject(f"报告编号 {code} 审核通过时必须写明审核意见")
            reviewed_at = str(values.get("审核时间") or entry.get("审核时间") or "").strip()
            if not reviewed_at:
                reject(f"报告编号 {code} 审核通过时必须写明审核时间")
            entry["审核意见"] = opinion
            entry["审核时间"] = reviewed_at
            entry["审核人"] = operator
        elif action == "退回报告":
            reason = str(values.get("退回原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"报告编号 {code} 退回时必须写明退回原因")
            entry["退回原因"] = reason
            if operator:
                entry["审核人"] = operator

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "审核通过":
            return
        store.append("audit", {
            "status": "待归档",
            "pending": True,
            "abnormal": False,
            "审计编号": new_code("AUDI", "audit"),
            "操作对象": f"报告 {text_of(entry, '报告编号')}",
            "操作类型": "审核通过",
            "操作人": operator,
            "操作时间": text_of(entry, "审核时间"),
            "备注": f"批次 {text_of(entry, '批次编号')} 的{text_of(entry, '报告类型')}审核通过",
            "归档人": "",
            "作废原因": "",
        })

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
                "summary": f"已放行 {batch.get('已放行数量')}",
            })
        for row in store.where("inspect", 批次编号=batch_code):
            result.append({
                "module": "inspect",
                "label": f"检验单 {row['检验单号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"{row.get('检验项目')}：{row.get('检验结论') or '待出'}",
            })
        for row in store.where("audit", 操作对象=f"报告 {text_of(entry, '报告编号')}"):
            result.append({
                "module": "audit",
                "label": f"审计记录 {row['审计编号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": row.get("备注", ""),
            })
        return result
