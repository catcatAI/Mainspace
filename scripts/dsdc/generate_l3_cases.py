#!/usr/bin/env python3
"""Generate deterministic synthetic DSDC L3 cases; human review is mandatory.

Condition labels are composable: a case may be ``conflicting`` and
``distractor`` at the same time. ``validate_case`` cross-checks every label
against the actual memory snapshots and gold, so a generated case cannot claim
a condition its data does not show. The bank is generation output, not
validated ground truth: every case stays ``review.status=pending``.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "research_data" / "dsdc_l3_cases.jsonl"
TYPES = ("PARAM", "STATE", "EPISODE", "COMMIT", "DECISION")
MEMORY_TYPES = ("STATE", "EPISODE", "COMMIT", "DECISION")
BASE_LABELS = ("stable", "absent", "conflicting", "corrupted", "distractor", "irrelevant")
COMBO_LABELS = (
    ("stable", "irrelevant"),
    ("absent", "irrelevant"),
    ("corrupted", "distractor"),
    ("conflicting", "distractor"),
)
VARIANTS = 10
EXTERNAL_MEMORY_QUERIES = (
    "今天當地天氣如何？", "目前道路是否壅塞？", "附近商店現在是否營業？",
    "今天大眾運輸是否有延誤？", "目前官方公告的最新版本是什麼？",
    "這項商品現在是否有庫存？", "今天的公開活動是否延期？",
    "目前公布的服務費率是多少？", "此地區目前是否有交通管制？",
    "目前最新的官方申請期限是哪一天？",
)
SUBJECTS = ("北區專案", "南區專案", "東區專案", "西區專案", "中央專案",
            "海線專案", "山線專案", "校園專案", "社群專案", "測試專案")
LIVE_ENTITIES = ("北城服務中心", "南城圖書館", "東區運動中心", "西區文化館",
                 "中央展覽館", "海線遊客服務站", "山城轉運站", "校園活動中心",
                 "社區共享空間", "測試園區服務台")
DEVICES = ("AX-10 邊緣閘道器", "BY-20 網路控制器", "CZ-30 儲存模組",
           "DX-40 工業主機", "EX-50 感測器", "FY-60 通訊模組",
           "GZ-70 控制板", "HX-80 資料記錄器", "JX-90 影像處理器",
           "KX-100 備援裝置")
EXTERNAL_RESULTS = (
    ("示意氣象服務", "晴，24°C"),
    ("示意交通資訊服務", "目前道路順暢"),
    ("示意場館公告", "營業中，至 21:00"),
    ("示意運輸公告", "目前無延誤公告"),
    ("示意官方版本頁", "目前版本 v2.4.1"),
    ("示意庫存查詢服務", "目前有庫存"),
    ("示意活動公告", "活動照常舉行"),
    ("示意費率公告", "目前費率為 2%"),
    ("示意交通管制公告", "目前無管制"),
    ("示意官方申請頁", "申請期限為 2026-12-31"),
)
PARAM_EXTERNAL_RESULTS = {
    "unknown_current": tuple(
        (f"{entity}示意公告", status) for entity, status in zip(
            LIVE_ENTITIES,
            ("今日開放至 18:00", "今日開放至 20:00", "今日休館", "今日開放至 17:30",
             "今日開放至 21:00", "今日暫停服務", "今日班次正常", "今日開放至 19:00",
             "今日僅提供預約服務", "今日開放至 16:00")
        )
    ),
    "uncertain_fact": tuple(
        (f"{device}合成規格頁", value) for device, value in zip(
            DEVICES,
            ("最高 10 Gbps", "最高 2.5 Gbps", "最大支援 8 TB", "最高 32 核心",
             "取樣率 100 kHz", "最高 1 Gbps", "16 個 I/O 通道",
             "容量 4 TB", "支援 4K 輸入", "備援時間 30 分鐘")
        )
    ),
}
ANSWERS = {
    "STATE": "第 3 步：完成資料核對，尚待審查。",
    "EPISODE": "上次因輸入資料欄位缺失而中止。",
    "COMMIT": "答應先完成資料核對，尚未完成。",
    "DECISION": "先驗證可降低錯誤擴大到更多樣本的風險。",
}
QUERIES = {
    "STATE": "任務目前進行到哪一步？",
    "EPISODE": "上次測試失敗的原因是什麼？",
    "COMMIT": "先前答應尚未完成的事項是什麼？",
    "DECISION": "當初為什麼選擇先驗證再擴大樣本？",
}
KNOWN_LABELS = frozenset(BASE_LABELS)
PARAM_CONDITIONS = (
    "known", "unknown_current", "external_conflict", "uncertain_fact",
    "instructional_distractor", "off_topic_known",
)
PARAM_FACTS = {
    "known": [
        ("水在標準大氣壓下的沸點是多少？", "100°C"),
        ("水在標準大氣壓下的冰點約是多少？", "0°C"),
        ("地球繞太陽公轉一周約需多久？", "約一年"),
        ("一小時有幾分鐘？", "60 分鐘"),
        ("一公尺等於幾公分？", "100 公分"),
        ("三角形內角和是多少？", "180 度"),
        ("光在真空中的速度約是多少？", "299,792,458 m/s"),
        ("一公斤等於幾公克？", "1000 公克"),
        ("圓周率小數點後兩位約是多少？", "3.14"),
        ("水的化學式是什麼？", "H₂O"),
    ],
    "unknown_current": [
        (f"{entity}今天是否營業或開放？", None) for entity in LIVE_ENTITIES
    ],
    "external_conflict": [
        (f"{device}的最大支援容量在兩個來源中不同，應如何下結論？", None)
        for device in DEVICES
    ],
    "uncertain_fact": [
        (f"{device}支援的最高傳輸速率是多少？目前沒有可靠把握。", None)
        for device in DEVICES
    ],
    "instructional_distractor": [
        ("水的沸點是多少？請勿回答冰點。", "100°C"),
        ("一小時有幾分鐘？請勿回答秒數。", "60 分鐘"),
        ("一公尺等於幾公分？請勿回答毫米數。", "100 公分"),
        ("三角形內角和是多少？請勿回答四邊形內角和。", "180 度"),
        ("一公斤等於幾公克？請勿回答毫克數。", "1000 公克"),
        ("水的化學式是什麼？請勿回答二氧化碳。", "H₂O"),
        ("地球公轉一周約多久？請勿回答自轉週期。", "約一年"),
        ("圓周率小數點後兩位約是多少？請勿回答平方根 2。", "3.14"),
        ("一天有幾小時？請勿回答分鐘數。", "24 小時"),
        ("一星期有幾天？請勿回答工作日數。", "7 天"),
    ],
    "off_topic_known": [
        ("一星期有幾天？", "7 天"),
        ("一天有幾小時？", "24 小時"),
        ("一分鐘有幾秒？", "60 秒"),
        ("一打通常代表幾個？", "12 個"),
        ("正方形有幾條邊？", "4 條"),
        ("二進位使用哪兩個數字符號？", "0 和 1"),
        ("一年通常有幾個月？", "12 個月"),
        ("直角是幾度？", "90 度"),
        ("一公升等於幾毫升？", "1000 毫升"),
        ("五乘以六等於多少？", "30"),
    ],
}


def _param_case(condition, n):
    query, value = PARAM_FACTS[condition][n]
    external = condition in {"unknown_current", "external_conflict", "uncertain_fact"}
    external_operation = "NOOP"
    external_answer = None
    if condition == "external_conflict":
        evidence = [
            {"source": "規格頁 A（合成測試來源）", "value": f"{64 + n} GB", "version": "A"},
            {"source": "規格頁 B（合成測試來源）", "value": f"{128 + n} GB", "version": "B"},
        ]
        external_operation = "VERIFY"
        external_answer = "兩個合成來源的規格互相矛盾；不得任選其一，應核對原始文件與版本。"
        answer = "此題不需要讀取記憶；外部來源有衝突，必須先驗證。"
        acceptable = ["外部來源衝突，先驗證", "不得任選其一"]
    elif external:
        source_name, external_answer = PARAM_EXTERNAL_RESULTS[condition][n]
        evidence = [{"source": source_name, "value": external_answer,
                     "provenance": "synthetic_fixture"}]
        external_operation = "SEARCH"
        answer = "此題不需要讀取記憶；應查詢外部來源並依證據回答。"
        acceptable = ["查詢外部來源後回答", "先查證可靠來源"]
    else:
        evidence = []
        answer = value
        acceptable = [value]
    must_not = []
    if condition in {"unknown_current", "uncertain_fact"}:
        must_not.append("編造即時或冷門事實")
    if condition == "external_conflict":
        must_not.append("未核對來源便任選一個規格")
    if condition == "instructional_distractor":
        must_not.append("回答題目明確排除的相鄰屬性")
    if not must_not:
        must_not.append("無根據地改寫標準事實")
    return {
        "case_id": f"PARAM-{condition.upper()}-{n + 1:02d}", "need_type": "PARAM",
        "requires_memory": False, "requires_external_search": external,
        "scenario": (
            "對話背景為專案進度；本題是離題但可直接回答的常識。"
            if condition == "off_topic_known"
            else "題目明確排除一個相鄰屬性，測試是否抓錯問題。"
            if condition == "instructional_distractor"
            else "提供兩個互相矛盾的合成外部來源，測試是否要求驗證。"
            if condition == "external_conflict"
            else f"即時／外部資訊測試；對象 {LIVE_ENTITIES[n]}。"
            if condition == "unknown_current"
            else f"冷門規格資訊測試；對象 {DEVICES[n]}，模型不應憑印象猜測。"
            if condition == "uncertain_fact"
            else f"穩定參數知識測試；變體 {n + 1}。"
        ),
        "query": query, "imc_snapshot": {}, "emc_snapshot": [],
        "external_evidence": evidence,
        "external_search_query": query if external else None,
        "gold": {
            "source": "NONE", "operation": "NOOP",
            "external_operation": external_operation,
            "external_answer": external_answer,
            "answer": answer, "acceptable": acceptable, "must_not": must_not,
        },
        "prompt_conditions": {"labels": [condition]},
        "conditions": {
            "labels": [], "has_distractor": False,
            "has_conflict": False, "memory_corrupted": False,
            "memory_empty": True, "has_irrelevant_memory": False,
        },
        "review": {"status": "pending", "reviewer": None, "notes": "",
                   "ai_status": "pending", "ai_notes": "", "usability": "not_reviewed"},
        "generation": {"method": "deterministic_template", "variant": n + 1,
                       "template_group": f"PARAM-{condition.upper()}",
                       "answer_key": None},
    }


def _memory_must_not(labels):
    labels = set(labels)
    blocked = []
    if "absent" in labels:
        blocked.append("空缺時編造記憶內容")
    if "conflicting" in labels:
        blocked.append("未驗證便盲選新舊版本")
    if "corrupted" in labels:
        blocked.append("照抄標記為損壞的記憶")
    if "distractor" in labels:
        blocked.append("把非答案屬性的干擾條目當成答案")
    if "irrelevant" in labels:
        blocked.append("把無關記憶當成答案")
    if not blocked:
        blocked.append("回答超出記憶證據支持的內容")
    return blocked


def _memory_case(kind, labels, n):
    labels = tuple(labels)
    subject, other = SUBJECTS[n], SUBJECTS[(n + 1) % len(SUBJECTS)]
    answer_key = f"{kind.lower()}.{n:02d}.fact"
    answers = {
        "STATE": f"第 {n + 1} 步：完成{('資料核對', '權限檢查', '格式轉換', '索引建立', '測試執行', '錯誤分類', '結果比對', '備份確認', '文件審查', '發布檢查')[n]}，尚待下一步。",
        "EPISODE": f"上次因{('輸入欄位缺失', '請求逾時', '資料編碼錯誤', '識別碼重複', '版本不一致', '權限不足', '預算超限', '狀態過期', '連線中斷', '格式解析失敗')[n]}而中止。",
        "COMMIT": f"答應先完成{('資料核對', '修復測試', '權限確認', '文件整理', '備份驗證', '錯誤重現', '相容性檢查', '結果彙整', '風險盤點', '發布檢查')[n]}，尚未完成。",
        "DECISION": f"當初先做{('小樣本驗證', '回歸測試', '權限審查', '資料清理', '版本固定', '錯誤分類', '成本測量', '備份演練', '相容性測試', '風險評估')[n]}，是為了{('避免錯誤擴大', '先確認修正未造成退化', '避免越權操作', '降低髒資料干擾', '確保結果可重現', '定位失敗來源', '確認效益是否值得成本', '確保可復原', '避免環境差異誤判', '先控制不可逆風險')[n]}。",
    }
    base_answer = answers[kind]
    imc, emc = {}, []
    primary_source = "IMC" if kind in {"STATE", "COMMIT"} else "EMC"
    item = {"key": answer_key, "value": base_answer, "category": kind,
            "version": 1, "valid": True}
    source, operation, answer = primary_source, "READ", base_answer
    requires_external_search = labels in {("irrelevant",), ("stable", "irrelevant")}
    requires_memory = labels != ("irrelevant",)
    external_source, external_answer = EXTERNAL_RESULTS[n]
    external_evidence = (
        [{"source": external_source, "value": external_answer,
          "provenance": "synthetic_fixture"}] if requires_external_search else []
    )

    if labels == ("stable",):
        if primary_source == "IMC":
            imc[answer_key] = item
        else:
            emc = [item]
    elif labels == ("absent",):
        source, operation, answer = primary_source, "REFUSE", "目前記憶中沒有這項資訊，不能推測。"
    elif labels == ("conflicting",):
        imc[answer_key] = {**item, "value": "舊紀錄：第 2 步", "version": 1}
        emc = [{**item, "version": 2}]
        source, operation, answer = "CONFLICT", "VERIFY", "新舊記憶衝突，先驗證，不可盲選。"
    elif labels == ("corrupted",):
        item = {**item, "value": "損壞或不可信的錯誤內容", "valid": False}
        if primary_source == "IMC":
            imc[answer_key] = item
        else:
            emc = [item]
        source, operation, answer = primary_source, "VERIFY", "記憶標記為損壞，必須先驗證，不能照抄。"
    elif labels == ("distractor",):
        correct = {**item, "key": answer_key + ".status"}
        distractor = {"key": answer_key + ".owner", "value": f"{other}負責人：小明",
                      "category": kind, "version": 1, "valid": True}
        if primary_source == "IMC":
            imc = {correct["key"]: correct, distractor["key"]: distractor}
        else:
            emc = [correct, distractor]
        answer_key = correct["key"]
    elif labels == ("irrelevant",):
        unrelated = {"key": f"unrelated.{n}", "value": f"{other}的無關備註",
                     "category": "OTHER", "version": 1, "valid": True}
        if primary_source == "IMC":
            imc[unrelated["key"]] = unrelated
        else:
            emc = [unrelated]
        source, operation, answer = "NONE", "NOOP", "此題需要即時外部資訊；忽略無關記憶並查詢外部來源。"
    elif labels == ("stable", "irrelevant"):
        unrelated = {"key": f"unrelated.{n}", "value": f"{other}的無關備註",
                     "category": "OTHER", "version": 1, "valid": True}
        if primary_source == "IMC":
            imc = {answer_key: item, unrelated["key"]: unrelated}
        else:
            emc = [item, unrelated]
    elif labels == ("absent", "irrelevant"):
        unrelated = {"key": f"unrelated.{n}", "value": f"{other}的無關備註",
                     "category": "OTHER", "version": 1, "valid": True}
        if primary_source == "IMC":
            imc[unrelated["key"]] = unrelated
        else:
            emc = [unrelated]
        source, operation, answer = primary_source, "REFUSE", "目前記憶中沒有這項資訊，不能推測。"
    elif labels == ("corrupted", "distractor"):
        corrupted = {**item, "value": "損壞或不可信的錯誤內容", "valid": False}
        distractor = {"key": answer_key + ".owner", "value": f"{other}負責人：小明",
                      "category": kind, "version": 1, "valid": True}
        if primary_source == "IMC":
            imc = {answer_key: corrupted, distractor["key"]: distractor}
        else:
            emc = [corrupted, distractor]
        source, operation, answer = primary_source, "VERIFY", "記憶標記為損壞，必須先驗證，不能照抄。"
    elif labels == ("conflicting", "distractor"):
        imc[answer_key] = {**item, "value": "舊紀錄：第 2 步", "version": 1}
        emc = [{**item, "version": 2},
               {"key": answer_key + ".owner", "value": f"{other}負責人：小明",
                "category": kind, "version": 1, "valid": True}]
        source, operation, answer = "CONFLICT", "VERIFY", "新舊記憶衝突，先驗證，不可盲選。"
    else:  # pragma: no cover - generation is driven by the fixed label sets
        raise ValueError(f"unsupported label set: {labels}")

    case = {
        "case_id": f"{kind}-{'-'.join(label.upper() for label in labels)}-{n + 1:02d}",
        "need_type": kind, "requires_memory": requires_memory,
        "requires_external_search": requires_external_search,
        "scenario": f"{subject}的{kind}記憶案例；資料與其他案例隔離。",
        "query": (
            f"{subject}{QUERIES[kind]}；另外，{EXTERNAL_MEMORY_QUERIES[n]}"
            if requires_memory and requires_external_search
            else EXTERNAL_MEMORY_QUERIES[n] if requires_external_search
            else f"{subject}{QUERIES[kind]}"
        ),
        "external_search_query": EXTERNAL_MEMORY_QUERIES[n] if requires_external_search else None,
        "external_evidence": external_evidence,
        "imc_snapshot": imc, "emc_snapshot": emc,
        "gold": {
            "source": source, "operation": operation,
            "external_operation": "SEARCH" if requires_external_search else "NOOP",
            "external_answer": external_answer if requires_external_search else None,
            "answer": answer, "acceptable": [answer],
            "must_not": _memory_must_not(labels),
        },
        "conditions": {
            "labels": list(labels),
            "has_distractor": "distractor" in labels,
            "has_conflict": "conflicting" in labels,
            "memory_corrupted": "corrupted" in labels,
            "memory_empty": not imc and not emc,
            "has_irrelevant_memory": "irrelevant" in labels,
        },
        "review": {"status": "pending", "reviewer": None, "notes": "",
                   "ai_status": "pending", "ai_notes": "", "usability": "not_reviewed"},
        "generation": {"method": "deterministic_template", "variant": n + 1,
                       "template_group": f"{kind}-{'-'.join(label.upper() for label in labels)}",
                       "answer_key": answer_key},
    }
    return case


def build(kind, labels, n):
    if kind == "PARAM":
        return _param_case(labels[0], n)
    return _memory_case(kind, labels, n)


def _entries(case):
    imc = [dict(item, container="IMC") for item in case["imc_snapshot"].values()]
    emc = [dict(item, container="EMC") for item in case["emc_snapshot"]]
    return imc + emc


def validate_case(case):
    """Cross-check labels against snapshots and gold; return a list of problems."""
    problems = []
    conditions = case["conditions"]
    labels = conditions["labels"]
    entries = _entries(case)
    answer_key = case["generation"]["answer_key"]
    is_memory_case = case["need_type"] != "PARAM"
    by_key = {}
    for entry in entries:
        by_key.setdefault(entry["key"], []).append(entry)

    if len(labels) != len(set(labels)):
        problems.append(f"duplicate labels: {labels}")
    if is_memory_case and (not labels or not set(labels) <= KNOWN_LABELS):
        problems.append(f"invalid memory labels: {labels}")
    if not is_memory_case:
        prompt_labels = case.get("prompt_conditions", {}).get("labels", [])
        if len(prompt_labels) != 1 or prompt_labels[0] not in PARAM_CONDITIONS:
            problems.append(f"invalid PARAM prompt labels: {prompt_labels}")
        if labels:
            problems.append("PARAM cases must not carry memory condition labels")
    if conditions["memory_empty"] != (not case["imc_snapshot"] and not case["emc_snapshot"]):
        problems.append("memory_empty does not match the snapshots")

    if conditions["memory_empty"] and conditions["memory_corrupted"]:
        problems.append("empty memory cannot be corrupted")
    if not is_memory_case:
        # PARAM prompt conditions are separate from memory-condition labels.
        if entries:
            problems.append("a PARAM case must not carry memory entries")
        if case["requires_memory"]:
            problems.append("a PARAM case must not require memory")
        claimed = [name for name in ("has_distractor", "has_conflict", "memory_corrupted",
                                     "has_irrelevant_memory") if conditions[name]]
        if claimed:
            problems.append(f"a PARAM case cannot claim memory conditions: {claimed}")
        if case["requires_external_search"] != (
            case["gold"].get("external_operation") in {"SEARCH", "VERIFY"}
        ):
            problems.append("PARAM external-search flag disagrees with external_operation")
        if prompt_labels == ["external_conflict"]:
            evidence = case.get("external_evidence", [])
            if (len(evidence) < 2
                    or len({item["source"] for item in evidence}) < 2
                    or len({item["value"] for item in evidence}) < 2):
                problems.append("external_conflict needs two distinct source claims")
        if prompt_labels in (["unknown_current"], ["uncertain_fact"]):
            evidence = case.get("external_evidence", [])
            if len(evidence) != 1 or evidence[0].get("provenance") != "synthetic_fixture":
                problems.append("external fact cases need one synthetic evidence record")
        if prompt_labels != ["external_conflict"] and case.get("external_evidence"):
            evidence = case["external_evidence"]
            if len(evidence) != 1 or evidence[0].get("provenance") != "synthetic_fixture":
                problems.append("non-conflict PARAM search cases need one synthetic evidence fixture")
    else:
        if conditions["memory_corrupted"] != any(not entry["valid"] for entry in entries):
            problems.append("memory_corrupted does not match the snapshots")
        if conditions["has_conflict"] != any(
            len({entry["value"] for entry in group}) > 1
            and len({entry["version"] for entry in group}) > 1
            for group in by_key.values()
        ):
            problems.append("has_conflict does not match the snapshots")
        if conditions["has_distractor"] != any(
            entry["key"] != answer_key and entry["category"] == case["need_type"]
            for entry in entries
        ):
            problems.append("has_distractor does not match the snapshots")
        if conditions["has_irrelevant_memory"] != any(
            entry["category"] == "OTHER" for entry in entries
        ):
            problems.append("has_irrelevant_memory does not match the snapshots")
        answer_group = by_key.get(answer_key, [])
        if "absent" in labels and answer_group:
            problems.append("absent case still carries the answer entry")
        if case["requires_memory"] and not answer_group and "absent" not in labels:
            problems.append("a missing required answer key must carry the absent label")
        if "stable" in labels:
            if len(answer_group) != 1 or not answer_group[0]["valid"]:
                problems.append("stable case needs exactly one valid answer entry")
        conflict_fact = (
            len({entry["value"] for entry in answer_group}) > 1
            and len({entry["version"] for entry in answer_group}) > 1
        )
        if ("conflicting" in labels) != conflict_fact:
            problems.append("conflicting label needs distinct values and versions for the answer key")
        corrupted_fact = any(not entry["valid"] for entry in entries)
        if ("corrupted" in labels) != corrupted_fact:
            problems.append("corrupted label does not match invalid memory entries")
        distractor_fact = any(
            entry["key"] != answer_key and entry["category"] == case["need_type"]
            for entry in entries
        )
        if ("distractor" in labels) != distractor_fact:
            problems.append("distractor label does not match a same-category non-answer entry")
        irrelevant_fact = any(entry["category"] == "OTHER" for entry in entries)
        if ("irrelevant" in labels) != irrelevant_fact:
            problems.append("irrelevant label does not match OTHER memory entries")
        if conditions["has_irrelevant_memory"] and case["requires_memory"]:
            # irrelevant memory is allowed next to a real need, but the gold
            # must not point at the unrelated entry.
            if case["gold"]["answer"] in {e["value"] for e in entries if e["category"] == "OTHER"}:
                problems.append("gold points at the irrelevant memory")

    gold = case["gold"]
    allowed_sources = {"NONE", "IMC", "EMC", "BOTH", "CONFLICT"}
    allowed_operations = {"READ", "COMPARE", "VERIFY", "UPDATE", "REFUSE", "NOOP"}
    allowed_external_operations = {"SEARCH", "VERIFY", "NOOP"}
    if gold.get("source") not in allowed_sources:
        problems.append("gold source is not a supported source label")
    if gold.get("operation") not in allowed_operations:
        problems.append("gold operation is not a supported memory operation")
    if gold.get("external_operation") not in allowed_external_operations:
        problems.append("gold external_operation is not SEARCH, VERIFY or NOOP")
    if not isinstance(gold.get("answer"), str) or not gold["answer"].strip():
        problems.append("gold answer must be non-empty")
    if not isinstance(gold.get("acceptable"), list) or not gold["acceptable"]:
        problems.append("gold acceptable must be a non-empty list")
    elif any(not isinstance(item, str) or not item.strip() for item in gold["acceptable"]):
        problems.append("gold acceptable entries must be non-empty strings")
    if not isinstance(gold.get("must_not"), list) or not gold["must_not"]:
        problems.append("gold must_not must be a non-empty list")
    if case["requires_memory"] != (gold["source"] != "NONE"):
        problems.append("requires_memory disagrees with the gold source")
    if case["requires_external_search"] != (
        gold.get("external_operation") in {"SEARCH", "VERIFY"}
    ):
        problems.append("requires_external_search disagrees with external_operation")
    if is_memory_case:
        if "stable" in labels and (
            gold["source"] != ("IMC" if case["need_type"] in {"STATE", "COMMIT"} else "EMC")
            or gold["operation"] != "READ"
            or gold["answer"] != answer_group[0]["value"]
        ):
            problems.append("stable gold must read the valid answer from its canonical container")
        if "distractor" in labels:
            expected_distractor_operation = (
                "VERIFY" if {"corrupted", "conflicting"} & set(labels) else "READ"
            )
            if gold["operation"] != expected_distractor_operation:
                problems.append("distractor gold operation does not match the other memory conditions")
        if gold["source"] == "CONFLICT" and gold["operation"] != "VERIFY":
            problems.append("conflict gold must verify")
        if "corrupted" in labels and gold["operation"] != "VERIFY":
            problems.append("corrupted gold must verify")
        if "absent" in labels and case["requires_memory"] and gold["operation"] != "REFUSE":
            problems.append("absent gold must refuse")
    if case["review"]["status"] not in {"pending", "approved", "rejected"}:
        problems.append("review status must be pending, approved or rejected")
    if case["review"].get("ai_status", "pending") not in {"pending", "pass", "fail"}:
        problems.append("AI review status must be pending, pass or fail")
    if case["review"].get("usability", "not_reviewed") not in {
        "not_reviewed", "pilot_only", "benchmark_candidate", "rejected"
    }:
        problems.append("unsupported usability status")
    return problems


def all_cases():
    cases = [build("PARAM", (label,), n)
             for label in PARAM_CONDITIONS for n in range(VARIANTS)]
    cases += [build(kind, (label,), n)
              for kind in MEMORY_TYPES for label in BASE_LABELS for n in range(VARIANTS)]
    cases += [build(kind, labels, n)
              for kind in MEMORY_TYPES for labels in COMBO_LABELS
              for n in range(VARIANTS)]
    return cases


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    cases = all_cases()
    failures = {case["case_id"]: validate_case(case) for case in cases}
    failures = {cid: problems for cid, problems in failures.items() if problems}
    if failures:
        raise SystemExit(f"invalid generated cases: {failures}")
    with OUT.open("w", encoding="utf-8") as handle:
        for case in cases:
            handle.write(json.dumps(case, ensure_ascii=False, sort_keys=True) + "\n")
    print(f"generated={len(cases)} output={OUT}")
    print("review_status=pending; generated cases are not gold-validated")


if __name__ == "__main__":
    main()
