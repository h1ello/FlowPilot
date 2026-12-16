import pytest

from flowpilot.knowledge import CORPUS
from flowpilot.vectors import VectorIndex


@pytest.mark.parametrize("mode", ["vector", "hybrid"])
def test_local_vectors(mode):
    index = VectorIndex(CORPUS)
    assert index.retrieve("企业发票", mode=mode)[0].source == "KB-202"
    assert index.retrieve("invoice", mode=mode)[0].source == "KB-202"
    assert index.retrieve("zzznosignal", mode=mode) == []
    assert index.retrieve("invoice", 0, mode=mode) == []
    assert len(index.retrieve("发票 订单状态 退款", 2, mode=mode)) <= 2
