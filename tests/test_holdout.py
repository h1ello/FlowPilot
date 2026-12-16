from flowpilot.holdout import DOCUMENTS, holdout_report
from flowpilot.knowledge import CORPUS, retrieve


def test_holdout_never_enters_production_index():
    assert not set(DOCUMENTS).intersection(CORPUS)
    assert not retrieve("访客门禁")
    result = holdout_report()
    assert len(result["results"]) == 20
    assert result["results"][0]["rank"] == 1
    assert result == holdout_report()
    assert not retrieve("访客门禁")
