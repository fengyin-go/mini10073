"""杀菌记录领域服务：杀菌方式决定允许的温度区间，完成杀菌会把批次标记成已杀菌。

作废一张杀菌记录时，如果本批次已经没有其它已完成的杀菌记录，批次的杀菌完成标记会一起回退，
避免批次带着一个假的杀菌结论进入灌装。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_float, reject, text_of
from app.store import store

TEMP_RANGE = {
    "巴氏杀菌": (60.0, 100.0),
    "超高温瞬时": (100.0, 140.0),
}


class KillService(BaseModuleService):
    MODULE = "kill"
    ENTITY = "杀菌记录"
    LIST_FIELDS = ["杀菌编号", "批次编号", "杀菌方式", "杀菌温度", "操作人", "备注"]
    DETAIL_FIELDS = ["完成时间", "作废原因"]
    REQUIRED_FIELDS = ["杀菌编号", "批次编号", "杀菌方式", "杀菌温度", "操作人"]
    NUMERIC_FIELDS = ["杀菌温度"]
    STATUS_ORDER = ["待杀菌", "杀菌中", "已完成", "已作废"]
    ACTION_RULES = {"开始杀菌": "杀菌中", "完成杀菌": "已完成", "作废杀菌": "已作废"}
    TRANSITIONS = {
        "开始杀菌": ["待杀菌"],
        "完成杀菌": ["杀菌中"],
        "作废杀菌": ["待杀菌", "杀菌中", "已完成"],
    }
    NEGATIVE_ACTIONS = ["作废杀菌"]
    CLOSED_STATUSES = ["已完成", "已作废"]
    LINKS = [{"label": "生产批次", "module": "batch", "field": "批次编号"}]

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        code = text_of(record, "杀菌编号")
        if store.find_by("kill", "杀菌编号", code) is not None:
            reject(f"杀菌编号 {code} 已经存在，不能重复登记")
        if store.find_by("batch", "批次编号", text_of(record, "批次编号")) is None:
            reject(f"批次 {text_of(record, '批次编号')} 不存在，杀菌编号 {code} 无法登记")

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        for field, default in (("完成时间", ""), ("作废原因", "")):
            entry.setdefault(field, default)

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "杀菌编号")
        batch_code = text_of(entry, "批次编号")
        if action == "开始杀菌":
            batch = store.find_by("batch", "批次编号", batch_code)
            if batch is None:
                reject(f"批次 {batch_code} 不存在，杀菌编号 {code} 无法开始")
            if batch["status"] != "生产中":
                reject(
                    f"批次 {batch_code} 当前是「{batch['status']}」，只有生产中的批次才能杀菌"
                )
            method = text_of(entry, "杀菌方式")
            low, high = TEMP_RANGE.get(method, (60.0, 140.0))
            temperature = as_float(entry.get("杀菌温度"))
            if not low <= temperature <= high:
                reject(
                    f"杀菌编号 {code} 的{method}温度 {temperature} 度不在 {low} 到 {high} 度之间"
                )
        elif action == "完成杀菌":
            if not operator:
                reject(f"杀菌编号 {code} 完成杀菌时必须带上操作人")
            entry["完成时间"] = str(values.get("完成时间") or entry.get("完成时间") or "").strip()
            batch = store.find_by("batch", "批次编号", batch_code)
            if batch is not None:
                batch["杀菌完成"] = True
                batch["version"] = int(batch.get("version", 1)) + 1
        elif action == "作废杀菌":
            reason = str(values.get("作废原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"杀菌编号 {code} 作废时必须写明作废原因")
            filled = [row for row in store.where("fill", 批次编号=batch_code)
                      if row["status"] == "已完成"]
            if filled:
                reject(
                    f"批次 {batch_code} 已经有 {len(filled)} 张完成的灌装记录"
                    f"（{'、'.join(row['灌装编号'] for row in filled[:3])}），杀菌编号 {code} 不能作废"
                )
            entry["作废原因"] = reason
            others = [row for row in store.where("kill", 批次编号=batch_code)
                      if row["id"] != entry["id"] and row["status"] == "已完成"]
            batch = store.find_by("batch", "批次编号", batch_code)
            if batch is not None and not others:
                batch["杀菌完成"] = False
                batch["version"] = int(batch.get("version", 1)) + 1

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
                "summary": f"杀菌完成：{'是' if batch.get('杀菌完成') else '否'}",
            })
        for row in store.where("fill", 批次编号=batch_code):
            result.append({
                "module": "fill",
                "label": f"灌装记录 {row['灌装编号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"产线 {row.get('灌装线号')}，数量 {row.get('灌装数量')}",
            })
        return result
