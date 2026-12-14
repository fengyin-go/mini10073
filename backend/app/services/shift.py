"""班次交接领域服务：提交交接会把当班未结案的偏差单和未出结论的检验单收进遗留事项。

确认接班必须由接班人本人完成，确认之后清单里列出的偏差单责任人会真正转到接班人名下，
撤回交接只能在还没有人确认接班时做，否则会出现两个人都以为自己接了这批活。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, reject, text_of
from app.store import store

OPEN_DEVIATION = ("待调查", "调查中", "已结论")


class ShiftService(BaseModuleService):
    MODULE = "shift"
    ENTITY = "班次交接单"
    LIST_FIELDS = ["交接单号", "班次名称", "交班人", "接班人", "遗留事项", "备注"]
    DETAIL_FIELDS = ["确认人", "遗留事项清单"]
    REQUIRED_FIELDS = ["交接单号", "班次名称", "交班人", "接班人"]
    STATUS_ORDER = ["待交接", "已交接", "已确认", "已撤回"]
    ACTION_RULES = {"提交交接": "已交接", "确认接班": "已确认", "撤回交接": "已撤回"}
    TRANSITIONS = {
        "提交交接": ["待交接"],
        "确认接班": ["已交接"],
        "撤回交接": ["待交接", "已交接"],
    }
    NEGATIVE_ACTIONS = ["撤回交接"]
    CLOSED_STATUSES = ["已确认", "已撤回"]
    LINKS = [{"label": "未结案偏差单", "module": "deviation", "field": "责任人"}]

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        code = text_of(record, "交接单号")
        if store.find_by("shift", "交接单号", code) is not None:
            reject(f"交接单号 {code} 已经存在，不能重复登记")
        if text_of(record, "交班人") == text_of(record, "接班人"):
            reject(f"交接单号 {code} 的交班人和接班人不能是同一个人")

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        for field, default in (("确认人", ""), ("遗留事项清单", "")):
            entry.setdefault(field, default)

    def open_items(self, owner: str) -> list[str]:
        items = [row["偏差单号"] for row in store.rows("deviation")
                 if row["status"] in OPEN_DEVIATION and text_of(row, "责任人") == owner]
        items += [row["检验单号"] for row in store.rows("inspect")
                  if row["status"] == "待检验" and text_of(row, "检验人") == owner]
        return items

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "交接单号")
        if action == "提交交接":
            if text_of(entry, "交班人") == text_of(entry, "接班人"):
                reject(f"交接单号 {code} 的交班人和接班人不能是同一个人")
            carried = self.open_items(text_of(entry, "交班人"))
            entry["遗留事项清单"] = "、".join(carried)
            entry["遗留事项"] = "、".join(carried) or "无"
        elif action == "确认接班":
            if not operator:
                reject(f"交接单号 {code} 确认接班时必须带上接班人")
            if operator != text_of(entry, "接班人"):
                reject(
                    f"交接单号 {code} 的接班人是 {text_of(entry, '接班人')}，"
                    f"{operator} 不能代确认"
                )
            entry["确认人"] = operator
        elif action == "撤回交接":
            if text_of(entry, "确认人"):
                reject(f"交接单号 {code} 已经有人确认接班，不能再撤回")

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "确认接班":
            return
        successor = text_of(entry, "接班人")
        for code in [item for item in text_of(entry, "遗留事项清单").split("、") if item]:
            case = store.find_by("deviation", "偏差单号", code)
            if case is not None and case["status"] in OPEN_DEVIATION:
                case["责任人"] = successor
                case["version"] = int(case.get("version", 1)) + 1
                continue
            order = store.find_by("inspect", "检验单号", code)
            if order is not None and order["status"] == "待检验":
                order["检验人"] = successor
                order["version"] = int(order.get("version", 1)) + 1

    def related(self, entry) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for code in [item for item in text_of(entry, "遗留事项清单").split("、") if item]:
            case = store.find_by("deviation", "偏差单号", code)
            if case is not None:
                result.append({
                    "module": "deviation",
                    "label": f"偏差单 {code}",
                    "id": case["id"],
                    "status": case["status"],
                    "summary": f"责任人 {case.get('责任人')}",
                })
                continue
            order = store.find_by("inspect", "检验单号", code)
            if order is not None:
                result.append({
                    "module": "inspect",
                    "label": f"检验单 {code}",
                    "id": order["id"],
                    "status": order["status"],
                    "summary": f"检验人 {order.get('检验人')}",
                })
        return result
