"""Labeled queries kept separate from the article index."""

from flowpilot.knowledge import retrieve

QUERIES = {
    "同事今天无法登陆后台": 101,
    "sign in failed": 101,
    "重置密码的链接在哪": 104,
    "丢失了双因素设备": 105,
    "账号冻结如何排查": 106,
    "需要临时权限": 107,
    "SAML certificate": 108,
    "离职后文档交接": 109,
    "buy more seats": 110,
    "我想查询订单 A123": 201,
    "如何开票": 202,
    "申请退费需要什么": 203,
    "重复支付怎么办": 204,
    "关闭自动续费": 205,
    "downgrade plan": 206,
    "导出团队数据": 301,
    "误删的文件还能找回吗": 302,
    "invitation missing": 303,
    "上传提示失败": 304,
    "空间不足如何清理": 305,
    "接口报错 429": 401,
    "今天控制台响应慢": 402,
    "没收到消息通知": 403,
    "查看审计日志": 404,
    "DNS ownership": 405,
    "采购打印机": None,
    "book a flight": None,
    "员工年假还有几天": None,
    "office furniture": None,
    "天气预报": None,
}


def retrieval_report() -> dict:
    ranks = []
    abstained = 0
    unknown = 0
    failures = []
    for query, label in QUERIES.items():
        found = [doc.source for doc in retrieve(query)]
        if label is None:
            unknown += 1
            abstained += not found
            if found:
                failures.append(query)
        else:
            key = f"KB-{label}"
            rank = found.index(key) + 1 if key in found else 0
            ranks.append(rank)
            if rank != 1:
                failures.append(query)
    return {
        "queries": len(QUERIES),
        "recall_at_3": sum(bool(r) for r in ranks) / len(ranks),
        "mrr": sum(1 / r for r in ranks if r) / len(ranks),
        "abstention_rate": abstained / unknown,
        "misses": failures,
    }
