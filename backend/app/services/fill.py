"""灌装记录领域服务：开工要产线在运行、有已复核的清洗单，批次已杀菌且正在生产。

完成灌装会把数量累加到批次已灌装数量上，并且不能超过本批次的计划产量；
开工时会把产线最近一次复核过的清洗单号记到本单上，方便事后回查这批货是在哪次清洗后灌的。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_int, reject, text_of
from app.store import store


class FillService(BaseModuleService):
    MODULE = "fill"
    ENTITY = "灌装记录"
    LIST_FIELDS = ["灌装编号", "批次编号", "灌装线号", "灌装数量", "操作人", "备注"]
    DETAIL_FIELDS = ["清洗单号", "完成时间", "作废原因"]
    REQUIRED_FIELDS = ["灌装编号", "批次编号", "灌装线号", "操作人"]
    INT_FIELDS = ["灌装数量"]
    STATUS_ORDER = ["待灌装", "灌装中", "已完成", "已作废"]
    ACTION_RULES = {"开始灌装": "灌装中", "完成灌装": "已完成", "作废灌装": "已作废"}
    TRANSITIONS = {
        "开始灌装": ["待灌装"],
        "完成灌装": ["灌装中"],
        "作废灌装": ["待灌装", "灌装中"],
    }
    NEGATIVE_ACTIONS = ["作废灌装"]
    CLOSED_STATUSES = ["已完成", "已作废"]
    LINKS = [
        {"label": "生产批次", "module": "batch", "field": "批次编号"},
        {"label": "生产线", "module": "line", "field": "产线编号"},
    ]

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        code = text_of(record, "灌装编号")
        if store.find_by("fill", "灌装编号", code) is not None:
            reject(f"灌装编号 {code} 已经存在，不能重复登记")
        if store.find_by("batch", "批次编号", text_of(record, "批次编号")) is None:
            reject(f"批次 {text_of(record, '批次编号')} 不存在，灌装编号 {code} 无法登记")
        if store.find_by("line", "产线编号", text_of(record, "灌装线号")) is None:
            reject(f"产线 {text_of(record, '灌装线号')} 不存在，灌装编号 {code} 无法登记")

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        for field, default in (("清洗单号", ""), ("完成时间", ""), ("作废原因", "")):
            entry.setdefault(field, default)

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "灌装编号")
        batch_code = text_of(entry, "批次编号")
        line_code = text_of(entry, "灌装线号")
        if action == "开始灌装":
            line = store.find_by("line", "产线编号", line_code)
            if line is None:
                reject(f"产线 {line_code} 不存在，灌装编号 {code} 无法开工")
            if line["status"] != "运行中":
                reject(
                    f"产线 {line_code} 当前是「{line['status']}」，只有运行中的产线才能灌装"
                )
            reviewed = [row for row in store.where("clean", 产线编号=line_code)
                        if row["status"] == "已复核"]
            if not reviewed:
                reject(f"产线 {line_code} 还没有已复核的清洗记录，灌装编号 {code} 不能开工")
            batch = store.find_by("batch", "批次编号", batch_code)
            if batch is None:
                reject(f"批次 {batch_code} 不存在，灌装编号 {code} 无法开工")
            if batch["status"] != "生产中":
                reject(
                    f"批次 {batch_code} 当前是「{batch['status']}」，只有生产中的批次才能灌装"
                )
            if not batch.get("杀菌完成"):
                reject(f"批次 {batch_code} 还没有完成的杀菌记录，灌装编号 {code} 不能开工")
            entry["清洗单号"] = reviewed[-1]["清洗编号"]
        elif action == "完成灌装":
            quantity = as_int(entry.get("灌装数量"))
            if quantity <= 0:
                reject(f"灌装编号 {code} 的灌装数量必须大于 0")
            batch = store.find_by("batch", "批次编号", batch_code)
            if batch is None:
                reject(f"批次 {batch_code} 不存在，灌装编号 {code} 无法完成")
            allowance = as_int(batch.get("计划产量")) - as_int(batch.get("已灌装数量"))
            if quantity > allowance:
                reject(
                    f"灌装编号 {code} 要灌 {quantity}，批次 {batch_code} 的计划产量只剩 "
                    f"{max(0, allowance)} 可灌"
                )
            batch["已灌装数量"] = as_int(batch.get("已灌装数量")) + quantity
            batch["version"] = int(batch.get("version", 1)) + 1
            entry["完成时间"] = str(values.get("完成时间") or entry.get("完成时间") or "").strip()
        elif action == "作废灌装":
            reason = str(values.get("作废原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"灌装编号 {code} 作废时必须写明作废原因")
            entry["作废原因"] = reason

    def related(self, entry) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        batch = store.find_by("batch", "批次编号", text_of(entry, "批次编号"))
        if batch is not None:
            result.append({
                "module": "batch",
                "label": f"生产批次 {batch['批次编号']}",
                "id": batch["id"],
                "status": batch["status"],
                "summary": f"已灌装 {batch.get('已灌装数量')}",
            })
        line = store.find_by("line", "产线编号", text_of(entry, "灌装线号"))
        if line is not None:
            result.append({
                "module": "line",
                "label": f"生产线 {line['产线编号']}",
                "id": line["id"],
                "status": line["status"],
                "summary": f"最近清洗单 {line.get('最近清洗单') or '无'}",
            })
        return result
