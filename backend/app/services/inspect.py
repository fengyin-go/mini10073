"""检验记录领域服务：登记检验要本批次已经留样，判定不合格会开出偏差单并挂起批次。

发起复检不是把原单改个状态，而是为本批次开一张质量抽检单，
让复检有自己的单号、抽检人和结论，原检验单只留下复检单号作为指向。
"""
from __future__ import annotations

from typing import Any

from app.services.base import (
    BaseModuleService,
    new_code,
    open_deviation,
    reject,
    text_of,
)
from app.store import store


class InspectService(BaseModuleService):
    MODULE = "inspect"
    ENTITY = "检验单"
    LIST_FIELDS = ["检验单号", "批次编号", "检验项目", "检验结论", "检验人", "备注"]
    DETAIL_FIELDS = ["复检单号", "关联偏差"]
    REQUIRED_FIELDS = ["检验单号", "批次编号", "检验项目", "检验人"]
    STATUS_ORDER = ["待检验", "已检验", "不合格", "已复检"]
    ACTION_RULES = {"登记检验": "已检验", "判定不合格": "不合格", "发起复检": "已复检"}
    TRANSITIONS = {
        "登记检验": ["待检验"],
        "判定不合格": ["待检验", "已检验"],
        "发起复检": ["不合格"],
    }
    NEGATIVE_ACTIONS = ["判定不合格"]
    CLOSED_STATUSES = ["已检验", "已复检"]
    LINKS = [
        {"label": "生产批次", "module": "batch", "field": "批次编号"},
        {"label": "本批次留样", "module": "retain", "field": "批次编号"},
    ]

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        code = text_of(record, "检验单号")
        if store.find_by("inspect", "检验单号", code) is not None:
            reject(f"检验单号 {code} 已经存在，不能重复登记")
        if store.find_by("batch", "批次编号", text_of(record, "批次编号")) is None:
            reject(f"批次 {text_of(record, '批次编号')} 不存在，检验单号 {code} 无法登记")

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        for field, default in (("复检单号", ""), ("关联偏差", "")):
            entry.setdefault(field, default)

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "检验单号")
        batch_code = text_of(entry, "批次编号")
        if action == "登记检验":
            samples = [row for row in store.where("retain", 批次编号=batch_code)
                       if row["status"] in ("已留样", "已到期")]
            if not samples:
                reject(f"批次 {batch_code} 还没有登记留样，检验单号 {code} 不能登记检验")
            verdict = str(values.get("检验结论") or entry.get("检验结论") or "").strip()
            if verdict != "合格":
                reject(
                    f"检验单号 {code} 的检验结论是「{verdict or '空'}」，"
                    "登记检验只接受合格结论，不合格请走判定不合格"
                )
            entry["检验结论"] = verdict
        elif action == "判定不合格":
            verdict = str(values.get("检验结论") or entry.get("检验结论") or "").strip()
            if verdict != "不合格":
                reject(
                    f"检验单号 {code} 的检验结论是「{verdict or '空'}」，判定不合格必须写明不合格结论"
                )
            if not operator:
                reject(f"检验单号 {code} 判定不合格时必须带上检验人")
            entry["检验结论"] = verdict
            case = open_deviation(
                batch_code,
                f"{text_of(entry, '检验项目')}检验不合格",
                "全批次",
                operator,
                f"检验单 {code}",
            )
            entry["关联偏差"] = case["偏差单号"]
        elif action == "发起复检":
            if not operator:
                reject(f"检验单号 {code} 发起复检时必须带上复检人")
            recheck = store.append("quality", {
                "status": "待抽检",
                "pending": True,
                "abnormal": False,
                "抽检单号": new_code("QUAL", "quality"),
                "批次编号": batch_code,
                "抽检项目": text_of(entry, "检验项目"),
                "抽检结论": "",
                "抽检人": operator,
                "备注": f"由检验单 {code} 发起复检",
                "复检检验单": code,
                "关联偏差": text_of(entry, "关联偏差"),
            })
            entry["复检单号"] = recheck["抽检单号"]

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
        for row in store.where("retain", 批次编号=batch_code):
            result.append({
                "module": "retain",
                "label": f"留样 {row['留样编号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"{row.get('留样位置')} {row.get('留样数量')} 份",
            })
        for row in store.where("deviation", 批次编号=batch_code):
            result.append({
                "module": "deviation",
                "label": f"偏差单 {row['偏差单号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": row.get("偏差描述", ""),
            })
        return result
