"""召回单领域服务：发起召回会把本批次已经出厂的单据全部拉到回收状态。

发起召回要本批次确实有货出厂，并且召回数量不能超过已经发出去的数量；
发起之后发货单退回、追溯记录冻结、放行单扣留，批次上的召回标记和已发货数量一起改写，
完成召回要求这些发货单都已经回到退回状态。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_int, reject, text_of
from app.store import store


class RecallService(BaseModuleService):
    MODULE = "recall"
    ENTITY = "召回单"
    LIST_FIELDS = ["召回单号", "批次编号", "召回原因", "召回数量", "发起人", "备注"]
    DETAIL_FIELDS = ["追回数量", "关闭说明"]
    REQUIRED_FIELDS = ["召回单号", "批次编号", "召回原因", "发起人"]
    INT_FIELDS = ["召回数量"]
    STATUS_ORDER = ["待发起", "召回中", "已完成", "已关闭"]
    ACTION_RULES = {"发起召回": "召回中", "完成召回": "已完成", "关闭召回": "已关闭"}
    TRANSITIONS = {
        "发起召回": ["待发起"],
        "完成召回": ["召回中"],
        "关闭召回": ["已完成"],
    }
    NEGATIVE_ACTIONS = ["发起召回"]
    CLOSED_STATUSES = ["已完成", "已关闭"]
    LINKS = [
        {"label": "生产批次", "module": "batch", "field": "批次编号"},
        {"label": "本批次发货单", "module": "ship", "field": "批次编号"},
    ]

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        code = text_of(record, "召回单号")
        if store.find_by("recall", "召回单号", code) is not None:
            reject(f"召回单号 {code} 已经存在，不能重复登记")
        if store.find_by("batch", "批次编号", text_of(record, "批次编号")) is None:
            reject(f"批次 {text_of(record, '批次编号')} 不存在，召回单号 {code} 无法登记")

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        for field, default in (("追回数量", 0), ("关闭说明", "")):
            entry.setdefault(field, default)

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "召回单号")
        batch_code = text_of(entry, "批次编号")
        if action == "发起召回":
            batch = store.find_by("batch", "批次编号", batch_code)
            if batch is None:
                reject(f"批次 {batch_code} 不存在，召回单号 {code} 无法发起")
            outgoing = [row for row in store.where("ship", 批次编号=batch_code)
                        if row["status"] in ("已发货", "已签收")]
            if not outgoing:
                reject(f"批次 {batch_code} 没有任何已出厂的发货单，召回单号 {code} 不能发起召回")
            quantity = as_int(entry.get("召回数量"))
            if quantity <= 0:
                reject(f"召回单号 {code} 的召回数量必须大于 0")
            shipped = as_int(batch.get("已发货数量"))
            if quantity > shipped:
                reject(
                    f"召回单号 {code} 要召回 {quantity}，批次 {batch_code} 实际只发出 {shipped}"
                )
            for row in outgoing:
                row["status"] = "已退回"
                row["pending"] = False
                row["abnormal"] = True
                row["退回原因"] = f"召回单 {code} 追回"
                row["version"] = int(row.get("version", 1)) + 1
            for row in store.where("trace", 批次编号=batch_code):
                if row["status"] != "已生成":
                    continue
                row["status"] = "已冻结"
                row["pending"] = False
                row["abnormal"] = True
                row["冻结原因"] = f"召回单 {code} 冻结"
                row["version"] = int(row.get("version", 1)) + 1
            for row in store.where("release", 批次编号=batch_code):
                if row["status"] != "已放行":
                    continue
                row["status"] = "已扣留"
                row["pending"] = False
                row["abnormal"] = True
                row["扣留原因"] = f"召回单 {code} 扣留"
                row["version"] = int(row.get("version", 1)) + 1
            batch["召回标记"] = True
            batch["质量挂起"] = True
            batch["已发货数量"] = 0
            batch["version"] = int(batch.get("version", 1)) + 1
        elif action == "完成召回":
            outstanding = [row for row in store.where("ship", 批次编号=batch_code)
                           if row["status"] in ("待发货", "已发货")]
            if outstanding:
                reject(
                    f"批次 {batch_code} 还有 {len(outstanding)} 张发货单没有退回"
                    f"（{'、'.join(row['发货单号'] for row in outstanding[:3])}），不能完成召回"
                )
            entry["追回数量"] = sum(
                as_int(row.get("发货数量")) for row in store.where("ship", 批次编号=batch_code)
            )
        elif action == "关闭召回":
            note = str(values.get("关闭说明") or values.get("备注") or "").strip()
            if not note:
                reject(f"召回单号 {code} 关闭时必须写明关闭说明")
            entry["关闭说明"] = note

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
                "summary": f"召回标记：{'是' if batch.get('召回标记') else '否'}",
            })
        for row in store.where("ship", 批次编号=batch_code):
            result.append({
                "module": "ship",
                "label": f"发货单 {row['发货单号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"{row.get('收货单位')} {row.get('发货数量')}",
            })
        for row in store.where("trace", 批次编号=batch_code):
            result.append({
                "module": "trace",
                "label": f"追溯记录 {row['追溯编号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"原料批号 {row.get('原料批号')}",
            })
        return result
