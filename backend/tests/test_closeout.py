"""督办销项流程测试：缺件看板、材料版本、复核回执、跨班结转与补正签发。"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime

import pytest

from app.services.closeout import (
    HANDOVER_OPEN,
    HANDOVER_TAKEN,
    PACK_CLOSED,
    PACKET_ISSUED,
    PACKET_RECEIVED,
    PHASE_AFTER_DEADLINE,
    PHASE_IN_ROUND,
    NEXT_CONTINUE,
    NEXT_POST_DEADLINE,
    CloseoutError,
    closeout_service,
)

O1_ORDER_ID = 1          # RECT-0001，整改期限 2026-12-05
O1_PACK_ID = 1           # M-0001
V1_CHECK_ID = 3          # REST-0003 已签发
V1_WQ_ID = 1             # WATE-0001 已签发
V2_CHECK_ID = 4          # REST-0004 已收件待签发
V2_WQ_ID = 7             # WATE-0007 已确认，验收未签发
BEFORE_DEADLINE = datetime(2026, 12, 4, 10, 0, 0)
AFTER_DEADLINE = datetime(2026, 12, 10, 9, 0, 0)


def _add_material_pair(store, *, version, check_status="草稿", wq_status="已确认"):
    """在 O1 材料包下补一组同版的验收报告与水质复测。"""
    check_id = store.next_id("restore_check")
    store.rows("restore_check").append({
        "id": check_id, "status": check_status, "pending": check_status != "已确认",
        "abnormal": False,
        "验收日期": "2026-12-04", "水质复测": "pH7.3 DO6.9 NH3-N0.30",
        "植被覆盖率": "87%", "生态评分": "84",
        "登记编号": f"REST-{check_id:04d}", "负责人": "赵六",
        "生效版本": "v1.0", "备注说明": "测试补正验收",
        "_eco_restore_id": 3, "_restore_water": "长江南京段",
        "_material_id": O1_PACK_ID, "_material_version": version,
    })
    wq_id = store.next_id("water_quality")
    store.rows("water_quality").append({
        "id": wq_id, "status": wq_status, "pending": wq_status != "已确认",
        "abnormal": False,
        "采样日期": "2026-12-04", "pH值": "7.3", "溶解氧": "6.9",
        "氨氮浓度": "0.30", "登记编号": f"WATE-{wq_id:04d}",
        "负责人": "陈九", "生效版本": "v2.0", "所属水域": "长江南京段",
        "备注说明": "测试补正复测",
        "_sample_point_id": 2,
        "_material_id": O1_PACK_ID, "_material_version": version,
    })
    return check_id, wq_id


class TestMissingBoard:
    """销项缺件看板按督办单列出材料签发进度。"""

    def test_board_lists_o1_issue_progress(self, store):
        board = closeout_service.board()
        o1 = next(item for item in board["items"] if item["rectify_code"] == "RECT-0001")
        assert o1["material_code"] == "M-0001"
        assert o1["pack_status"] == "在途"
        assert o1["issued_versions"] == ["v1"]
        assert o1["pending_versions"] == ["v2"]
        assert o1["phase"] == PHASE_IN_ROUND
        assert o1["can_apply_review"] is True       # 已有签发材料，可发起复核
        assert o1["can_request_handover"] is True   # 有在途材料，可申请结转
        assert any("已收件待签发" in text for text in o1["missing_items"])

    def test_board_keeps_received_correction_visible(self, store):
        """已收件的补正不能在到期时消失：看板与材料包都必须保留 v2。"""
        board = closeout_service.board()
        o1 = next(item for item in board["items"] if item["rectify_code"] == "RECT-0001")
        versions = {p["version"]: p["status"] for p in o1["packets"]}
        assert versions == {"v1": PACKET_ISSUED, "v2": PACKET_RECEIVED}
        pack = store.find_workflow("material_pack", O1_PACK_ID)
        assert len(pack["packets"]) == 2

    def test_board_marks_order_without_pack_as_missing(self, store):
        board = closeout_service.board()
        no_pack = next(item for item in board["items"] if item["rectify_code"] == "RECT-0002")
        assert no_pack["pack_id"] is None
        assert no_pack["pack_status"] == "缺件"
        assert no_pack["can_apply_review"] is False


class TestCorrectionSubmission:
    """补正提交与同版校验。"""

    def test_same_day_correction_is_received_as_new_version(self, store):
        check_id, wq_id = _add_material_pair(store, version="v3")
        result = closeout_service.submit_correction(
            O1_ORDER_ID, check_id, wq_id, now=BEFORE_DEADLINE)
        packet = result["packet"]
        assert packet["version"] == "v3"
        assert packet["status"] == PACKET_RECEIVED
        assert packet["round"] == 1                  # 期限内提交，仍是本轮
        assert packet["issued_at"] is None
        assert packet["received_at"].startswith("2026-12-04")

    def test_mismatched_report_and_retest_versions_rejected(self, store):
        check_id, wq_id = _add_material_pair(store, version="v3")
        store.find("water_quality", wq_id)["_material_version"] = "v2"
        with pytest.raises(CloseoutError, match="不一致"):
            closeout_service.submit_correction(O1_ORDER_ID, check_id, wq_id, now=BEFORE_DEADLINE)

    def test_duplicate_correction_rejected(self, store):
        with pytest.raises(CloseoutError, match="不能重复收件"):
            closeout_service.submit_correction(
                O1_ORDER_ID, V2_CHECK_ID, V2_WQ_ID, now=BEFORE_DEADLINE)

    def test_after_deadline_correction_starts_new_round(self, store):
        check_id, wq_id = _add_material_pair(store, version="v3")
        result = closeout_service.submit_correction(
            O1_ORDER_ID, check_id, wq_id, now=AFTER_DEADLINE)
        assert result["packet"]["round"] == 2
        assert result["pack"]["current_round"] == 2


class TestShiftHandover:
    """结转请求必须在报告签发之前到达，下一班接续在途材料。"""

    def test_handover_arrives_before_issuance(self, store):
        handover = closeout_service.request_handover(
            O1_PACK_ID, "李四", "夜班-王五", "签发结果迟到，当日结转", now=BEFORE_DEADLINE)
        assert handover["status"] == HANDOVER_OPEN
        assert handover["pending_versions"] == ["v2"]
        assert handover["carry_date"] == "2026-12-04"

    def test_second_open_handover_rejected(self, store):
        closeout_service.request_handover(O1_PACK_ID, "李四", "夜班-王五", now=BEFORE_DEADLINE)
        with pytest.raises(CloseoutError, match="已有一笔待接续"):
            closeout_service.request_handover(O1_PACK_ID, "李四", "夜班-赵六", now=BEFORE_DEADLINE)

    def test_handover_requires_pending_material(self, store):
        pack = store.find_workflow("material_pack", O1_PACK_ID)
        for packet in pack["packets"]:
            packet["status"] = PACKET_ISSUED
        with pytest.raises(CloseoutError, match="没有需要结转"):
            closeout_service.request_handover(O1_PACK_ID, "李四", "夜班-王五", now=BEFORE_DEADLINE)

    def test_handover_taken_after_next_shift_issues(self, store):
        handover = closeout_service.request_handover(
            O1_PACK_ID, "李四", "夜班-王五", now=BEFORE_DEADLINE)
        review = closeout_service.apply_review(O1_PACK_ID, "李四", now=BEFORE_DEADLINE)
        result = closeout_service.issue_correction(
            O1_PACK_ID, review["id"], "王五", now=BEFORE_DEADLINE)
        assert result["handover"]["status"] == HANDOVER_TAKEN
        assert result["handover"]["taken_at"].startswith("2026-12-04")
        assert result["handover"]["taker"] == "王五"
        taken = next(h for h in closeout_service.list_handovers() if h["id"] == handover["id"])
        assert taken["status"] == HANDOVER_TAKEN


class TestCloseoutReview:
    """销项复核只能使用已签发的完整同版材料，并签发可回查的回执。"""

    def test_review_requires_issued_material(self, store):
        # 新建一个没有任何签发材料的材料包
        order_id = store.next_id("rectify_order")
        store.rows("rectify_order").append({
            "id": order_id, "status": "已确认", "pending": False, "abnormal": True,
            "污染问题": "测试无材料督办", "责任单位": "测试单位",
            "整改期限": "2026-12-20", "执法依据": "测试法",
            "登记编号": f"RECT-{order_id:04d}", "负责人": "李四",
            "生效版本": "v1.0", "备注说明": "",
        })
        order = store.find("rectify_order", order_id)
        pack = closeout_service._create_pack(order, BEFORE_DEADLINE)
        check_id, wq_id = _add_material_pair(store, version="v1")
        store.find("restore_check", check_id)["_material_id"] = pack["id"]
        store.find("water_quality", wq_id)["_material_id"] = pack["id"]
        closeout_service.submit_correction(order_id, check_id, wq_id, now=BEFORE_DEADLINE)
        with pytest.raises(CloseoutError, match="缺少已签发"):
            closeout_service.apply_review(pack["id"], "李四", now=BEFORE_DEADLINE)

    def test_review_uses_issued_complete_material_only(self, store):
        review = closeout_service.apply_review(O1_PACK_ID, "李四", now=BEFORE_DEADLINE)
        # 已收件但未签发的 v2 不能被选为复核材料
        assert review["material_version"] == "v1"
        assert review["phase"] == PHASE_IN_ROUND
        assert review["next_step"] == NEXT_CONTINUE
        with pytest.raises(CloseoutError, match="没有已签发"):
            closeout_service.apply_review(O1_PACK_ID, "李四", "v2", now=BEFORE_DEADLINE)

    def test_report_and_retest_must_share_same_version(self, store):
        # 篡改已签发报告的版本标记，复核必须被同版校验拦下
        store.find("restore_check", V1_CHECK_ID)["_material_version"] = "v2"
        with pytest.raises(CloseoutError, match="同一版材料"):
            closeout_service.apply_review(O1_PACK_ID, "李四", now=BEFORE_DEADLINE)

    def test_receipt_snapshot_freezes_material_and_time(self, store):
        review = closeout_service.apply_review(O1_PACK_ID, "李四", now=BEFORE_DEADLINE)
        snapshot = deepcopy(review["snapshot"])
        # 之后材料继续流转，回执快照必须保持办理时点的原样
        store.find("restore_check", V1_CHECK_ID)["备注说明"] = "事后被修改的备注"
        store.find("restore_check", V1_CHECK_ID)["生态评分"] = "99"
        looked_up = closeout_service.get_review(review["id"])
        assert looked_up["snapshot"] == snapshot
        assert looked_up["snapshot"]["snapshot_at"] == "2026-12-04 10:00:00"
        assert looked_up["snapshot"]["restore_check"]["生态评分"] == "88"
        assert looked_up["snapshot"]["packet"]["version"] == "v1"

    def test_after_deadline_review_points_to_post_deadline_phase(self, store):
        review = closeout_service.apply_review(O1_PACK_ID, "李四", now=AFTER_DEADLINE)
        assert review["phase"] == PHASE_AFTER_DEADLINE
        assert review["next_step"] == NEXT_POST_DEADLINE


class TestIssueCorrection:
    """修复验收凭回执继续签发补正，并把结论交回督办整改。"""

    def test_issue_flips_pending_packet_and_marks_receipt_used(self, store):
        review = closeout_service.apply_review(O1_PACK_ID, "李四", now=BEFORE_DEADLINE)
        result = closeout_service.issue_correction(
            O1_PACK_ID, review["id"], "王五", now=BEFORE_DEADLINE)
        assert result["phase"] == PHASE_IN_ROUND
        assert result["next_step"] == NEXT_CONTINUE
        assert result["pack"]["status"] == "在途"
        assert all(p["status"] == PACKET_ISSUED for p in result["pack"]["packets"])
        assert store.find("restore_check", V2_CHECK_ID)["status"] == "已确认"
        assert result["review"]["used_at"].startswith("2026-12-04")
        # 本轮继续，不向督办整改回交办结结论
        assert result["rectify_prog"] is None

    def test_receipt_cannot_be_reused(self, store):
        review = closeout_service.apply_review(O1_PACK_ID, "李四", now=BEFORE_DEADLINE)
        closeout_service.issue_correction(O1_PACK_ID, review["id"], "王五", now=BEFORE_DEADLINE)
        with pytest.raises(CloseoutError, match="不能重复使用"):
            closeout_service.issue_correction(O1_PACK_ID, review["id"], "王五", now=BEFORE_DEADLINE)

    def test_receipt_must_belong_to_pack(self, store):
        review = closeout_service.apply_review(O1_PACK_ID, "李四", now=BEFORE_DEADLINE)
        other_order = store.find("rectify_order", 2)
        other_pack = closeout_service._create_pack(other_order, BEFORE_DEADLINE)
        with pytest.raises(CloseoutError, match="不属于该材料包"):
            closeout_service.issue_correction(
                other_pack["id"], review["id"], "王五", now=BEFORE_DEADLINE)

    def test_post_deadline_issue_closes_pack_and_reports_back(self, store):
        review = closeout_service.apply_review(O1_PACK_ID, "李四", now=AFTER_DEADLINE)
        result = closeout_service.issue_correction(
            O1_PACK_ID, review["id"], "王五", now=AFTER_DEADLINE)
        assert result["phase"] == PHASE_AFTER_DEADLINE
        assert result["next_step"] == NEXT_POST_DEADLINE
        assert result["pack"]["status"] == PACK_CLOSED
        prog = result["rectify_prog"]
        assert prog is not None
        assert prog["对应督办"] == "RECT-0001"
        assert review["review_code"] in prog["进展描述"]
        assert prog["_rectify_order_id"] == O1_ORDER_ID
        # 结论已交回督办整改工作台
        assert any(p.get("_review_id") == review["id"] for p in store.rows("rectify_prog"))

    def test_issue_without_pending_packet_rejected(self, store):
        first = closeout_service.apply_review(O1_PACK_ID, "李四", now=BEFORE_DEADLINE)
        closeout_service.issue_correction(O1_PACK_ID, first["id"], "王五", now=BEFORE_DEADLINE)
        # 材料全部签发后，再申请的复核没有可签发的补正
        second = closeout_service.apply_review(O1_PACK_ID, "李四", now=BEFORE_DEADLINE)
        with pytest.raises(CloseoutError, match="没有待签发"):
            closeout_service.issue_correction(O1_PACK_ID, second["id"], "王五", now=BEFORE_DEADLINE)


class TestWorkbenchTodos:
    """交班后两处工作台重新打开时的待办展示。"""

    def test_todos_show_owner_continuity_and_review_codes(self, store):
        # 结转先到、复核随后签发，两处工作台都应能接到这笔在途材料
        closeout_service.request_handover(O1_PACK_ID, "李四", "夜班-王五", now=BEFORE_DEADLINE)
        review = closeout_service.apply_review(O1_PACK_ID, "李四", now=BEFORE_DEADLINE)

        for workbench, entry_id in (("restore_check", V2_CHECK_ID), ("water_quality", V2_WQ_ID)):
            payload = closeout_service.workbench_todos(workbench)
            assert payload["total"] == 1
            todo = payload["items"][0]
            assert todo["entry_id"] == entry_id
            assert todo["owner"] == "李四"                 # 待办展示的责任人
            assert todo["can_continue"] is True            # 此次申请能否继续
            assert todo["handover_code"] == "JZ-0001"
            assert todo["available_review_codes"] == [review["review_code"]]
            assert todo["material_version"] == "v2"
            assert todo["phase"] == PHASE_IN_ROUND

    def test_todos_cleared_after_issuance(self, store):
        review = closeout_service.apply_review(O1_PACK_ID, "李四", now=BEFORE_DEADLINE)
        closeout_service.issue_correction(O1_PACK_ID, review["id"], "王五", now=BEFORE_DEADLINE)
        assert closeout_service.workbench_todos("restore_check")["total"] == 0
        assert closeout_service.workbench_todos("water_quality")["total"] == 0

    def test_unknown_workbench_rejected(self):
        with pytest.raises(CloseoutError, match="未知工作台"):
            closeout_service.workbench_todos("rectify_order")


class TestCloseoutApi:
    """路由层契约与错误码。"""

    def test_board_endpoint(self, client):
        response = client.get("/api/closeout/board")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 4
        assert any(i["rectify_code"] == "RECT-0001" for i in data["items"])

    def test_handover_and_review_flow_endpoint(self, client):
        handover = client.post("/api/closeout/handovers", json={
            "pack_id": O1_PACK_ID, "applicant": "李四", "next_shift": "夜班-王五",
        }).json()
        assert handover["status"] == HANDOVER_OPEN

        review = client.post("/api/closeout/reviews", json={
            "pack_id": O1_PACK_ID, "applicant": "李四",
        }).json()
        assert review["review_code"].startswith("XF-")
        assert review["snapshot"]["packet"]["version"] == "v1"

        receipt = client.get(f"/api/closeout/reviews/{review['id']}")
        assert receipt.status_code == 200
        assert receipt.json()["applied_at"] == review["applied_at"]

        issue = client.post("/api/closeout/issues", json={
            "pack_id": O1_PACK_ID, "review_id": review["id"], "operator": "王五",
        })
        assert issue.status_code == 200
        assert issue.json()["handover"]["status"] == HANDOVER_TAKEN

    def test_review_bad_request_returns_400(self, client):
        response = client.post("/api/closeout/reviews", json={
            "pack_id": 999, "applicant": "李四",
        })
        assert response.status_code == 400

    def test_workbench_endpoint(self, client):
        response = client.get("/api/closeout/workbench/restore_check")
        assert response.status_code == 200
        todo = response.json()["items"][0]
        assert todo["entry_code"] == "REST-0004"
        assert todo["owner"] == "李四"
