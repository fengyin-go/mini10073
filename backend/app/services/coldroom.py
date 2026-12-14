"""冷藏库领域服务：温度偏离设定值才能标记异常，异常会给库内留样批次开出偏差单。

启用库房要求当前温度已经回到设定值附近；标记异常必须写明原因，
并且会为每一批留在这间库里的批次开一张偏差单，让质量工程师能立刻看到受影响的批次；
停用库房要求库里已经没有在架的留样。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_float, open_deviation, reject, text_of
from app.store import store

TOLERANCE = 2.0


class ColdroomService(BaseModuleService):
    MODULE = "coldroom"
    ENTITY = "冷藏库"
    LIST_FIELDS = ["库房编号", "库房名称", "设定温度", "当前温度", "责任人", "备注"]
    DETAIL_FIELDS = ["异常原因", "停用原因"]
    REQUIRED_FIELDS = ["库房编号", "库房名称", "设定温度", "当前温度", "责任人"]
    NUMERIC_FIELDS = ["设定温度", "当前温度"]
    STATUS_ORDER = ["待启用", "运行中", "温度异常", "已停用"]
    ACTION_RULES = {"启用库房": "运行中", "标记异常": "温度异常", "停用库房": "已停用"}
    TRANSITIONS = {
        "启用库房": ["待启用", "温度异常"],
        "标记异常": ["运行中"],
        "停用库房": ["运行中", "温度异常"],
    }
    NEGATIVE_ACTIONS = ["标记异常", "停用库房"]
    CLOSED_STATUSES = ["已停用"]
    LINKS = [{"label": "库内留样", "module": "retain", "field": "留样位置"}]

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        code = text_of(record, "库房编号")
        if store.find_by("coldroom", "库房编号", code) is not None:
            reject(f"库房编号 {code} 已经存在，不能重复登记")
        if store.find_by("coldroom", "库房名称", text_of(record, "库房名称")) is not None:
            reject(f"库房名称 {text_of(record, '库房名称')} 已经存在，不能重复登记")

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        for field, default in (("异常原因", ""), ("停用原因", "")):
            entry.setdefault(field, default)

    def drift(self, entry: dict[str, Any]) -> float:
        return as_float(entry.get("当前温度")) - as_float(entry.get("设定温度"))

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "库房编号")
        drift = self.drift(entry)
        if action == "启用库房":
            if abs(drift) > TOLERANCE:
                reject(
                    f"库房 {code} 的当前温度偏离设定值 {drift} 度，超过 {TOLERANCE} 度不能启用"
                )
            entry["异常原因"] = ""
            entry["停用原因"] = ""
        elif action == "标记异常":
            if abs(drift) <= TOLERANCE:
                reject(
                    f"库房 {code} 的当前温度偏离设定值只有 {drift} 度，没有超过 {TOLERANCE} 度，"
                    "不能标记异常"
                )
            reason = str(values.get("异常原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"库房 {code} 标记异常时必须写明异常原因")
            if not operator:
                reject(f"库房 {code} 标记异常时必须带上责任人")
            entry["异常原因"] = reason
        elif action == "停用库房":
            reason = str(values.get("停用原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"库房 {code} 停用时必须写明停用原因")
            stored = [row for row in store.where("retain", 留样位置=text_of(entry, "库房名称"))
                      if row["status"] in ("待留样", "已留样", "已到期")]
            if stored:
                reject(
                    f"库房 {code} 里还有 {len(stored)} 份在架留样"
                    f"（{'、'.join(row['留样编号'] for row in stored[:3])}），不能停用"
                )
            entry["停用原因"] = reason

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "标记异常":
            return
        name = text_of(entry, "库房名称")
        seen: set[str] = set()
        for row in store.where("retain", 留样位置=name):
            batch_code = text_of(row, "批次编号")
            if not batch_code or batch_code in seen:
                continue
            seen.add(batch_code)
            open_deviation(
                batch_code,
                f"留样库 {name} 温度偏离设定值",
                "留样保存条件",
                operator,
                f"冷藏库 {text_of(entry, '库房编号')} 标记异常",
            )

    def related(self, entry) -> list[dict[str, Any]]:
        return [
            {
                "module": "retain",
                "label": f"留样 {row['留样编号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"批次 {row.get('批次编号')}，{row.get('留样数量')} 份",
            }
            for row in store.where("retain", 留样位置=text_of(entry, "库房名称"))
        ]
