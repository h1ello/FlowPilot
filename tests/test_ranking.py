from flowpilot.knowledge import CORPUS, retrieve
from flowpilot.retrieval_eval import retrieval_report


def test_retrieval_set():
    assert len({doc.source for doc in CORPUS}) >= 20
    report = retrieval_report()
    assert report["recall_at_3"] >= 0.9
    assert report["abstention_rate"] == 1
    assert not retrieve("invoice", 0)
    assert len(retrieve("发票 退款 订单状态", 2)) == 2
