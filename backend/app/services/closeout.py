"""督办销项领域服务：销项缺件看板、材料版本封存、销项复核回执与跨班结转。

设计要点：
- 材料按督办单归集为 material_pack，每次提交形成不可变的版本 packet；
  报告与水质复测在 packet 内绑定同一版本，复核时再次交叉校验。
- 销项复核回执（closeout_review）签发时深拷贝当时材料快照与办理时点，
  之后材料继续流转也不影响历史回查。
- 结转（shift_handover）只搬运“在途材料”的办理责任，不改变材料版本；
  下一班接续签发后结转单置为已接续。
"""
from __future__ import annotations

import copy
from datetime import datetime
from typing import Any

from app.store import store as _default_store  # noqa: F401  (保留启动期可用的默认仓库)

TIME_FMT = "%Y-%m-%d %H:%M:%S"
DATE_FMT = "%Y-%m-%d"


def _store():
    """延迟获取当前仓库，保证测试 reload 后引用最新数据。"""
    from app.store import store as current
    return current

# 材料包/结转/复核状态
PACK_IN_TRANSIT = "在途"
PACK_CLOSED = "已销项"
PACKET_RECEIVED = "已收件待签发"
PACKET_ISSUED = "已签发"
HANDOVER_OPEN = "已申请"
HANDOVER_TAKEN = "已接续"
REVIEW_ISSUED = "已签发"

PHASE_IN_ROUND = "本轮办理"
PHASE_AFTER_DEADLINE = "到期后复核"
NEXT_CONTINUE = "继续本轮"
NEXT_POST_DEADLINE = "开启到期后复核"


class CloseoutError(ValueError):
    """销项流程业务校验失败，路由层统一转成 400。"""


def _now(now: datetime | None) -> datetime:
    return now or datetime.now()


def _ts(now: datetime) -> str:
    return now.strftime(TIME_FMT)


def _parse_date(value: str) -> datetime:
    return datetime.strptime(value, DATE_FMT)


class CloseoutService:
    # ------------------------------------------------------------
    # 内部查询
    # ------------------------------------------------------------
    def _pack_for_order(self, rectify_order_id: int) -> dict[str, Any] | None:
        for pack in _store().workflow_rows("material_pack"):
            if int(pack.get("rectify_order_id", 0)) == rectify_order_id:
                return pack
        return None

    def _require_pack(self, pack_id: int) -> dict[str, Any]:
        pack = _store().find_workflow("material_pack", pack_id)
        if pack is None:
            raise CloseoutError(f"销项材料包 {pack_id} 不存在")
        return pack

    def _require_order(self, rectify_order_id: int) -> dict[str, Any]:
        order = _store().find("rectify_order", rectify_order_id)
        if order is None:
            raise CloseoutError(f"督办单 {rectify_order_id} 不存在")
        return order

    def _phase(self, pack: dict[str, Any], now: datetime) -> str:
        deadline = _parse_date(pack["deadline"]).date()
        return PHASE_AFTER_DEADLINE if now.date() > deadline else PHASE_IN_ROUND

    def _issued_packets(self, pack: dict[str, Any]) -> list[dict[str, Any]]:
        return [p for p in pack["packets"] if p["status"] == PACKET_ISSUED]

    def _pending_packets(self, pack: dict[str, Any]) -> list[dict[str, Any]]:
        return [p for p in pack["packets"] if p["status"] != PACKET_ISSUED]

    def _open_handover(self, pack_id: int) -> dict[str, Any] | None:
        for handover in _store().workflow_rows("shift_handover"):
            if int(handover.get("pack_id", 0)) == pack_id and handover["status"] == HANDOVER_OPEN:
                return handover
        return None

    def _reviews_for_pack(self, pack_id: int) -> list[dict[str, Any]]:
        return [
            review for review in _store().workflow_rows("closeout_review")
            if int(review.get("pack_id", 0)) == pack_id
        ]

    def _available_reviews(self, pack_id: int) -> list[dict[str, Any]]:
        return [
            review for review in self._reviews_for_pack(pack_id)
            if review["status"] == REVIEW_ISSUED and not review.get("used_at")
        ]

    # ------------------------------------------------------------
    # 销项缺件看板：按督办单列出材料签发进度
    # ------------------------------------------------------------
    def board(self) -> dict[str, Any]:
        items: list[dict[str, Any]] = []
        for order in _store().rows("rectify_order"):
            pack = self._pack_for_order(int(order["id"]))
            today = datetime.now().date()
            try:
                deadline = _parse_date(str(order.get("整改期限", ""))).date()
                days_remaining = (deadline - today).days
            except ValueError:
                deadline = None
                days_remaining = None

            if pack is None:
                items.append({
                    "rectify_order_id": order["id"],
                    "rectify_code": order.get("登记编号", ""),
                    "problem": order.get("污染问题", ""),
                    "owner": order.get("负责人", ""),
                    "deadline": order.get("整改期限", ""),
                    "days_remaining": days_remaining,
                    "pack_id": None,
                    "material_code": None,
                    "pack_status": "缺件",
                    "current_round": 0,
                    "phase": PHASE_IN_ROUND,
                    "packets": [],
                    "issued_versions": [],
                    "pending_versions": [],
                    "missing_items": ["尚未建立销项材料包，无验收材料"],
                    "can_apply_review": False,
                    "can_request_handover": False,
                    "open_handover": None,
                    "review_receipts": [],
                })
                continue

            phase = self._phase(pack, datetime.now())
            issued = [p["version"] for p in self._issued_packets(pack)]
            pending = self._pending_packets(pack)
            missing_items = [
                f"{p['version']}版补正材料（验收报告 REST-{p['restore_check_id']:04d}）已收件待签发"
                for p in pending
            ]
            if not pack["packets"]:
                missing_items.append("材料包内尚无任何验收材料")
            handover = self._open_handover(int(pack["id"]))
            items.append({
                "rectify_order_id": order["id"],
                "rectify_code": order.get("登记编号", ""),
                "problem": order.get("污染问题", ""),
                "owner": pack.get("owner", order.get("负责人", "")),
                "deadline": pack.get("deadline", ""),
                "days_remaining": days_remaining,
                "pack_id": pack["id"],
                "material_code": pack["material_code"],
                "pack_status": pack["status"],
                "current_round": pack["current_round"],
                "phase": phase,
                "packets": copy.deepcopy(pack["packets"]),
                "issued_versions": issued,
                "pending_versions": [p["version"] for p in pending],
                "missing_items": missing_items,
                "can_apply_review": bool(self._issued_packets(pack)) and pack["status"] != PACK_CLOSED,
                "can_request_handover": pack["status"] != PACK_CLOSED and handover is None,
                "open_handover": copy.deepcopy(handover) if handover else None,
                "review_receipts": [
                    {
                        "review_code": r["review_code"],
                        "material_version": r["material_version"],
                        "status": r["status"],
                        "next_step": r["next_step"],
                        "applied_at": r["applied_at"],
                        "used_at": r.get("used_at"),
                    }
                    for r in self._reviews_for_pack(int(pack["id"]))
                ],
            })

        pending_count = sum(1 for item in items if item["missing_items"])
        in_transit_count = sum(1 for item in items if item["pack_status"] == PACK_IN_TRANSIT)
        return {
            "items": items,
            "total": len(items),
            "missing_packs": pending_count,
            "in_transit_packs": in_transit_count,
        }

    # ------------------------------------------------------------
    # 实验室/修复验收提交补正：收件即形成新版本 packet，到期不消失
    # ------------------------------------------------------------
    def submit_correction(
        self,
        rectify_order_id: int,
        restore_check_id: int,
        water_quality_id: int,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        now = _now(now)
        order = self._require_order(rectify_order_id)
        check = _store().find("restore_check", restore_check_id)
        wq = _store().find("water_quality", water_quality_id)
        if check is None:
            raise CloseoutError(f"验收报告 {restore_check_id} 不存在")
        if wq is None:
            raise CloseoutError(f"水质复测 {water_quality_id} 不存在")
        if check.get("status") == "已撤回" or wq.get("status") == "已撤回":
            raise CloseoutError("已撤回的材料不能作为补正提交")

        check_version = str(check.get("_material_version", ""))
        wq_version = str(wq.get("_material_version", ""))
        if not check_version or not wq_version:
            raise CloseoutError("验收报告或水质复测未挂接材料版本，无法归入销项材料包")
        # 同一次材料：报告与水质复测必须属于同一版
        if check_version != wq_version:
            raise CloseoutError(
                f"验收报告版本 {check_version} 与水质复测版本 {wq_version} 不一致，禁止拼版销项"
            )

        pack = self._pack_for_order(rectify_order_id)
        if pack is None:
            pack = self._create_pack(order, now)
        if pack["status"] == PACK_CLOSED:
            raise CloseoutError("该督办已销项，不能再提交补正")
        if int(check.get("_material_id", 0)) != int(pack["id"]) or \
                int(wq.get("_material_id", 0)) != int(pack["id"]):
            raise CloseoutError("材料未挂接到本督办的销项材料包")
        if any(p["restore_check_id"] == restore_check_id for p in pack["packets"]):
            raise CloseoutError("该验收报告已在材料包中，不能重复收件")

        phase = self._phase(pack, now)
        if phase == PHASE_AFTER_DEADLINE:
            # 到期后提交属于新一轮复核材料
            pack["current_round"] = int(pack["current_round"]) + 1
        round_no = int(pack["current_round"])

        issued = check.get("status") == "已确认"
        packet = {
            "version": check_version,
            "round": round_no,
            "restore_check_id": restore_check_id,
            "water_quality_id": water_quality_id,
            "issued_at": _ts(now) if issued else None,
            "received_at": _ts(now),
            "status": PACKET_ISSUED if issued else PACKET_RECEIVED,
        }
        pack["packets"].append(packet)
        pack["status"] = PACK_IN_TRANSIT
        return {"ok": True, "pack": copy.deepcopy(pack), "packet": copy.deepcopy(packet)}

    def _create_pack(self, order: dict[str, Any], now: datetime) -> dict[str, Any]:
        pack_id = _store().next_id("material_pack", workflow=True)
        pack = {
            "id": pack_id,
            "material_code": f"M-{pack_id:04d}",
            "rectify_order_id": order["id"],
            "rectify_code": order.get("登记编号", ""),
            "owner": order.get("负责人", ""),
            "deadline": order.get("整改期限", now.strftime(DATE_FMT)),
            "status": PACK_IN_TRANSIT,
            "current_round": 1,
            "packets": [],
            "remark": "由补正提交自动建立销项材料包",
        }
        _store().workflow_rows("material_pack").append(pack)
        return pack

    # ------------------------------------------------------------
    # 当日结转：报告签发之前即可申请，下一班接续在途材料
    # ------------------------------------------------------------
    def request_handover(
        self,
        pack_id: int,
        applicant: str,
        next_shift: str,
        reason: str = "",
        now: datetime | None = None,
    ) -> dict[str, Any]:
        now = _now(now)
        pack = self._require_pack(pack_id)
        if pack["status"] == PACK_CLOSED:
            raise CloseoutError("材料包已销项，无需结转")
        if self._open_handover(pack_id) is not None:
            raise CloseoutError("该材料包已有一笔待接续的结转申请")
        if not self._pending_packets(pack):
            raise CloseoutError("材料均已签发，没有需要结转的在途材料")

        handover_id = _store().next_id("shift_handover", workflow=True)
        handover = {
            "id": handover_id,
            "handover_code": f"JZ-{handover_id:04d}",
            "pack_id": pack_id,
            "material_code": pack["material_code"],
            "rectify_order_id": pack["rectify_order_id"],
            "rectify_code": pack["rectify_code"],
            "applicant": applicant,
            "next_shift": next_shift,
            "reason": reason or "当日结转，在途材料交下一班接续",
            "requested_at": _ts(now),
            "carry_date": now.strftime(DATE_FMT),
            "pending_versions": [p["version"] for p in self._pending_packets(pack)],
            "status": HANDOVER_OPEN,
            "taken_at": None,
        }
        _store().workflow_rows("shift_handover").append(handover)
        return copy.deepcopy(handover)

    def list_handovers(self, *, only_open: bool = False) -> list[dict[str, Any]]:
        rows = _store().workflow_rows("shift_handover")
        if only_open:
            rows = [r for r in rows if r["status"] == HANDOVER_OPEN]
        return copy.deepcopy(rows)

    # ------------------------------------------------------------
    # 销项复核：只能基于已签发的完整验收材料，回执固化当时材料与时点
    # ------------------------------------------------------------
    def apply_review(
        self,
        pack_id: int,
        applicant: str,
        material_version: str | None = None,
        remark: str = "",
        now: datetime | None = None,
    ) -> dict[str, Any]:
        now = _now(now)
        pack = self._require_pack(pack_id)
        if pack["status"] == PACK_CLOSED:
            raise CloseoutError("材料包已销项，无需再次复核")
        issued_packets = self._issued_packets(pack)
        if not issued_packets:
            raise CloseoutError("缺少已签发的完整验收材料，不能发起销项复核")

        if material_version is None:
            packet = issued_packets[-1]
        else:
            packet = next((p for p in issued_packets if p["version"] == material_version), None)
            if packet is None:
                raise CloseoutError(f"版本 {material_version} 没有已签发的验收材料")

        check = _store().find("restore_check", packet["restore_check_id"])
        wq = _store().find("water_quality", packet["water_quality_id"])
        if check is None or wq is None:
            raise CloseoutError("材料包引用的验收报告或水质复测已缺失")
        # 再次交叉校验：同一次复核的报告与复测必须同版
        if check.get("_material_version") != packet["version"] or \
                wq.get("_material_version") != packet["version"]:
            raise CloseoutError("报告与水质复测不属于同一版材料，复核驳回")
        if check.get("status") != "已确认" or wq.get("status") != "已确认":
            raise CloseoutError("只能对已签发确认的完整材料发起复核")

        phase = self._phase(pack, now)
        next_step = NEXT_CONTINUE if phase == PHASE_IN_ROUND else NEXT_POST_DEADLINE
        review_id = _store().next_id("closeout_review", workflow=True)
        applied_at = _ts(now)
        review = {
            "id": review_id,
            "review_code": f"XF-{review_id:04d}",
            "pack_id": pack_id,
            "material_code": pack["material_code"],
            "rectify_order_id": pack["rectify_order_id"],
            "rectify_code": pack["rectify_code"],
            "material_version": packet["version"],
            "round": packet["round"],
            "applicant": applicant,
            "applied_at": applied_at,
            "phase": phase,
            "next_step": next_step,
            "status": REVIEW_ISSUED,
            "remark": remark,
            "used_at": None,
            # 回执快照：深拷贝当时材料与办理时点，后续流转不影响回查
            "snapshot": {
                "snapshot_at": applied_at,
                "phase": phase,
                "deadline": pack["deadline"],
                "packet": copy.deepcopy(packet),
                "restore_check": copy.deepcopy(check),
                "water_quality": copy.deepcopy(wq),
            },
        }
        _store().workflow_rows("closeout_review").append(review)
        return copy.deepcopy(review)

    def list_reviews(self) -> list[dict[str, Any]]:
        return copy.deepcopy(_store().workflow_rows("closeout_review"))

    def get_review(self, review_id: int) -> dict[str, Any]:
        review = _store().find_workflow("closeout_review", review_id)
        if review is None:
            raise CloseoutError(f"销项复核回执 {review_id} 不存在")
        return copy.deepcopy(review)

    # ------------------------------------------------------------
    # 修复验收凭回执继续签发补正，并把结论交回督办整改
    # ------------------------------------------------------------
    def issue_correction(
        self,
        pack_id: int,
        review_id: int,
        operator: str,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        now = _now(now)
        pack = self._require_pack(pack_id)
        review = _store().find_workflow("closeout_review", review_id)
        if review is None:
            raise CloseoutError(f"销项复核回执 {review_id} 不存在")
        if int(review["pack_id"]) != pack_id:
            raise CloseoutError("复核回执不属于该材料包")
        if review["status"] != REVIEW_ISSUED:
            raise CloseoutError("复核回执未签发，不能作为签发依据")
        if review.get("used_at"):
            raise CloseoutError("该复核回执已用于签发，不能重复使用")

        # 回执依据的已签发完整材料必须仍在包内且版本一致
        basis = next(
            (p for p in self._issued_packets(pack) if p["version"] == review["material_version"]),
            None,
        )
        if basis is None:
            raise CloseoutError("回执所依据的已签发材料已不在材料包中")

        pending = self._pending_packets(pack)
        if not pending:
            raise CloseoutError("没有待签发的补正材料")

        issued_checks: list[dict[str, Any]] = []
        for packet in pending:
            check = _store().find("restore_check", packet["restore_check_id"])
            wq = _store().find("water_quality", packet["water_quality_id"])
            if check is None or wq is None:
                raise CloseoutError("补正材料引用的报告或复测缺失")
            if check.get("_material_version") != wq.get("_material_version") \
                    or check.get("_material_version") != packet["version"]:
                raise CloseoutError(f"{packet['version']}版报告与复测版本不一致，停止签发")
            check["status"] = "已确认"
            check["pending"] = False
            packet["status"] = PACKET_ISSUED
            packet["issued_at"] = _ts(now)
            issued_checks.append(check)

        review["used_at"] = _ts(now)
        review["issue_operator"] = operator

        handover = self._open_handover(pack_id)
        if handover is not None:
            handover["status"] = HANDOVER_TAKEN
            handover["taken_at"] = _ts(now)
            handover["taker"] = operator

        phase = self._phase(pack, now)
        conclusion = (
            f"凭销项复核回执{review['review_code']}签发补正材料"
            f"（{ '、'.join(p['version'] for p in pending) }版）；"
            f"回执办理时点 {review['applied_at']}，下一步："
            f"{NEXT_CONTINUE if phase == PHASE_IN_ROUND else NEXT_POST_DEADLINE}"
        )
        prog = None
        if phase == PHASE_AFTER_DEADLINE:
            # 到期后复核轮次签发完成，销项闭环并把结论交回督办整改
            pack["status"] = PACK_CLOSED
            prog = self._append_rectify_prog(pack, review, conclusion, now)
        else:
            pack["status"] = PACK_IN_TRANSIT
            pack["remark"] = f"{pack.get('remark', '')}；{conclusion}".strip("；")

        return {
            "ok": True,
            "phase": phase,
            "next_step": NEXT_CONTINUE if phase == PHASE_IN_ROUND else NEXT_POST_DEADLINE,
            "pack": copy.deepcopy(pack),
            "review": copy.deepcopy(review),
            "issued_checks": copy.deepcopy(issued_checks),
            "handover": copy.deepcopy(handover) if handover else None,
            "rectify_prog": copy.deepcopy(prog) if prog else None,
        }

    def _append_rectify_prog(
        self,
        pack: dict[str, Any],
        review: dict[str, Any],
        conclusion: str,
        now: datetime,
    ) -> dict[str, Any]:
        rows = _store().rows("rectify_prog")
        prog_id = _store().next_id("rectify_prog")
        prog = {
            "id": prog_id,
            "status": "已确认",
            "pending": False,
            "abnormal": False,
            "对应督办": pack["rectify_code"],
            "进展描述": conclusion,
            "附件材料": f"销项复核回执{review['review_code']}、验收材料{pack['material_code']}",
            "完成比例": "100%",
            "登记编号": f"RECT-P{prog_id:04d}",
            "负责人": review.get("issue_operator", pack.get("owner", "")),
            "生效版本": review["material_version"],
            "备注说明": f"销项闭环，复核号{review['review_code']}，办结时点{_ts(now)}",
            "_rectify_order_id": pack["rectify_order_id"],
            "_review_id": review["id"],
        }
        rows.append(prog)
        return prog

    # ------------------------------------------------------------
    # 两处工作台待办：修复验收 / 水质检测
    # ------------------------------------------------------------
    def workbench_todos(self, workbench: str) -> dict[str, Any]:
        if workbench not in ("restore_check", "water_quality"):
            raise CloseoutError(f"未知工作台：{workbench}")
        todos: list[dict[str, Any]] = []
        for pack in _store().workflow_rows("material_pack"):
            handover = self._open_handover(int(pack["id"]))
            available = [r["review_code"] for r in self._available_reviews(int(pack["id"]))]
            can_continue = bool(self._issued_packets(pack))
            # 两处工作台的待办都只挂在尚未签发的在途 packet 上。
            for packet in self._pending_packets(pack):
                if workbench == "restore_check":
                    entry_id = packet["restore_check_id"]
                    entry = _store().find("restore_check", entry_id)
                else:
                    entry_id = packet["water_quality_id"]
                    entry = _store().find("water_quality", entry_id)
                if entry is None:
                    continue
                todos.append({
                    "workbench": workbench,
                    "entry_id": entry_id,
                    "entry_code": entry.get("登记编号", ""),
                    "owner": pack.get("owner", ""),
                    "rectify_order_id": pack["rectify_order_id"],
                    "rectify_code": pack["rectify_code"],
                    "pack_id": pack["id"],
                    "material_code": pack["material_code"],
                    "material_version": packet["version"],
                    "round": packet["round"],
                    "packet_status": packet["status"],
                    "phase": self._phase(pack, datetime.now()),
                    "can_continue": can_continue,
                    "available_review_codes": available,
                    "handover_code": handover["handover_code"] if handover else None,
                    "handover_status": handover["status"] if handover else None,
                    "received_at": packet["received_at"],
                })
        return {"workbench": workbench, "total": len(todos), "items": todos}


closeout_service = CloseoutService()
