"""发货交接领域服务：发货要批次已放行且没有扣留单，签收会按实际投料生成追溯记录。

登记签收必须由发货人之外的人完成；签收后本批次用过的每一批原料都会生成一条追溯记录，
退回发货会把已经占用的发货数量还回批次，并把这张发货单带出来的追溯记录一并作废。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_int, new_code, reject, text_of
from app.store import store


class ShipService(BaseModuleService):
    MODULE = "ship"
    ENTITY = "发货单"
    LIST_FIELDS = ["发货单号", "批次编号", "收货单位", "发货数量", "发货人", "备注"]
    DETAIL_FIELDS = ["签收人", "退回原因", "追溯编号"]
    REQUIRED_FIELDS = ["发货单号", "批次编号", "收货单位", "发货人"]
    INT_FIELDS = ["发货数量"]
    STATUS_ORDER = ["待发货", "已发货", "已签收", "已退回"]
    ACTION_RULES = {"确认发货": "已发货", "登记签收": "已签收", "退回发货": "已退回"}
    TRANSITIONS = {
        "确认发货": ["待发货"],
        "登记签收": ["已发货"],
        "退回发货": ["待发货", "已发货", "已签收"],
    }
    NEGATIVE_ACTIONS = ["退回发货"]
    CLOSED_STATUSES = ["已签收", "已退回"]
    LINKS = [
        {"label": "生产批次", "module": "batch", "field": "批次编号"},
        {"label": "随货追溯记录", "module": "trace", "field": "批次编号"},
    ]

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        code = text_of(record, "发货单号")
        if store.find_by("ship", "发货单号", code) is not None:
            reject(f"发货单号 {code} 已经存在，不能重复登记")
        if store.find_by("batch", "批次编号", text_of(record, "批次编号")) is None:
            reject(f"批次 {text_of(record, '批次编号')} 不存在，发货单号 {code} 无法登记")

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        for field, default in (("签收人", ""), ("退回原因", ""), ("追溯编号", "")):
            entry.setdefault(field, default)

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "发货单号")
        batch_code = text_of(entry, "批次编号")
        quantity = as_int(entry.get("发货数量"))
        if action == "确认发货":
            batch = store.find_by("batch", "批次编号", batch_code)
            if batch is None:
                reject(f"批次 {batch_code} 不存在，发货单号 {code} 无法发货")
            if batch["status"] != "已放行":
                reject(
                    f"批次 {batch_code} 当前是「{batch['status']}」，只有已放行的批次才能发货"
                )
            if batch.get("召回标记"):
                reject(f"批次 {batch_code} 正在召回，发货单号 {code} 不能发货")
            held = [row for row in store.where("release", 批次编号=batch_code)
                    if row["status"] == "已扣留"]
            if held:
                reject(
                    f"批次 {batch_code} 还有 {len(held)} 张扣留的放行单"
                    f"（{'、'.join(row['放行单号'] for row in held[:3])}），不能发货"
                )
            if quantity <= 0:
                reject(f"发货单号 {code} 的发货数量必须大于 0")
            allowance = as_int(batch.get("已放行数量")) - as_int(batch.get("已发货数量"))
            if quantity > allowance:
                reject(
                    f"发货单号 {code} 要发 {quantity}，批次 {batch_code} 只剩 "
                    f"{max(0, allowance)} 可发"
                )
            batch["已发货数量"] = as_int(batch.get("已发货数量")) + quantity
            batch["version"] = int(batch.get("version", 1)) + 1
        elif action == "登记签收":
            if not operator:
                reject(f"发货单号 {code} 登记签收时必须带上签收人")
            if operator == text_of(entry, "发货人"):
                reject(
                    f"发货单号 {code} 的发货人是 {text_of(entry, '发货人')}，"
                    f"{operator} 不能自己签收自己发的货"
                )
            entry["签收人"] = operator
            fed = {text_of(row, "原料批号") for row in store.where("feed", 批次编号=batch_code)
                   if row["status"] in ("已投料", "已复核")}
            if not fed:
                reject(f"批次 {batch_code} 没有任何已确认的投料记录，发货单号 {code} 无法生成追溯")
            codes = []
            for material_code in sorted(fed):
                trace = store.append("trace", {
                    "status": "已生成",
                    "pending": False,
                    "abnormal": False,
                    "追溯编号": new_code("TRAC", "trace"),
                    "批次编号": batch_code,
                    "原料批号": material_code,
                    "生成时间": str(values.get("签收时间") or "").strip(),
                    "扫码次数": 0,
                    "备注": f"由发货单 {code} 签收生成",
                    "冻结原因": "",
                    "来源发货单": code,
                })
                codes.append(trace["追溯编号"])
            entry["追溯编号"] = "、".join(codes)
        elif action == "退回发货":
            reason = str(values.get("退回原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"发货单号 {code} 退回时必须写明退回原因")
            entry["退回原因"] = reason
            batch = store.find_by("batch", "批次编号", batch_code)
            if batch is not None and entry["status"] in ("已发货", "已签收"):
                batch["已发货数量"] = max(0, as_int(batch.get("已发货数量")) - quantity)
                batch["version"] = int(batch.get("version", 1)) + 1
            for row in store.where("trace", 来源发货单=code):
                if row["status"] != "已生成":
                    continue
                row["status"] = "已作废"
                row["pending"] = False
                row["abnormal"] = True
                row["version"] = int(row.get("version", 1)) + 1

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
                "summary": f"已放行 {batch.get('已放行数量')}，已发货 {batch.get('已发货数量')}",
            })
        for row in store.where("trace", 来源发货单=text_of(entry, "发货单号")):
            result.append({
                "module": "trace",
                "label": f"追溯记录 {row['追溯编号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"原料批号 {row.get('原料批号')}",
            })
        return result
