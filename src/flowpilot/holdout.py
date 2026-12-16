"""Independent synthetic documents and queries, never used in the demo index."""

from flowpilot.knowledge import CORPUS, Index, Passage

DOCUMENTS = [
    Passage(
        "H-01",
        "设备移交",
        ("归还", "设备移交", "return", "laptop"),
        "离职前归还电脑和充电器，资产管理员签收后关闭记录。",
    ),
    Passage(
        "H-02",
        "会议室预订",
        ("会议室", "预订", "booking", "room"),
        "选定时段和人数后提交预订，冲突时可查看其他空闲场地。",
    ),
    Passage(
        "H-03",
        "访客通行",
        ("访客", "门禁", "visitor", "badge"),
        "外部人员需由接待人预约，到访时在前台领取临时门禁卡。",
    ),
    Passage(
        "H-04",
        "差旅审批",
        ("差旅", "出差", "travel", "trip"),
        "预订机票前先提交行程与预算，由直属经理审批。",
    ),
    Passage(
        "H-05",
        "报销材料",
        ("报销", "垫付", "expense", "reimbursement"),
        "报销差旅费时请附电子发票、行程单和支付凭据。",
    ),
    Passage(
        "H-06",
        "工位调整",
        ("工位", "座位", "desk", "relocation"),
        "换座位前需登记原工位和目标编号，再由行政人员确认。",
    ),
    Passage(
        "H-07",
        "设备报修",
        ("报修", "维修", "repair", "broken"),
        "请说明故障现象和设备编号。硬件维修期间可申请备用机。",
    ),
    Passage(
        "H-08",
        "培训报名",
        ("培训", "课程", "training", "course"),
        "在学习中心选择课程，满员后可登记候补。",
    ),
]

QUERIES = [
    ("离职时电脑要归还给谁", "H-01"),
    ("hand back my notebook", "H-01"),
    ("会议室预订冲突", "H-02"),
    ("book a room tomorrow", "H-02"),
    ("外部访客需要办门禁吗", "H-03"),
    ("visitor badge expired", "H-03"),
    ("出差前谁审批预算", "H-04"),
    ("travel authorization", "H-04"),
    ("差旅费报销需要发票吗", "H-05"),
    ("expense receipt", "H-05"),
    ("如何换工位", "H-06"),
    ("move to another floor", "H-06"),
    ("笔记本坏了想报修", "H-07"),
    ("broken laptop repair", "H-07"),
    ("培训课程满员怎么办", "H-08"),
    ("join a course", "H-08"),
    ("食堂早餐几点开始", None),
    ("what is the weather", None),
    ("how to return a library book", None),
    ("生日福利怎么申请", None),
]


def holdout_report(mode: str = "bm25") -> dict:
    from flowpilot.vectors import VectorIndex

    index = (
        Index(CORPUS + DOCUMENTS) if mode == "bm25" else VectorIndex(CORPUS + DOCUMENTS)
    )
    rows = []
    for text, label in QUERIES:
        docs = (
            index.retrieve(text) if mode == "bm25" else index.retrieve(text, mode=mode)
        )
        hits = [p.source for p in docs]
        rank = hits.index(label) + 1 if label in hits else None
        rows.append({"query": text, "expected": label, "returned": hits, "rank": rank})
    ranks = [r["rank"] for r in rows if r["expected"]]
    negatives = [r for r in rows if not r["expected"]]
    return {
        "documents": len(DOCUMENTS),
        "distractors": len(CORPUS),
        "recall_at_3": sum(bool(r) for r in ranks) / len(ranks),
        "mrr": sum(1 / r for r in ranks if r) / len(ranks),
        "abstention_rate": sum(not r["returned"] for r in negatives) / len(negatives),
        "results": rows,
    }
