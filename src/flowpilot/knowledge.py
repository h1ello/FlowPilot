"""Small bilingual support corpus and lexical passage retrieval."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Passage:
    source: str
    terms: tuple[str, ...]
    text: str


CORPUS = (
    Passage(
        "KB-101",
        ("登录", "登陆", "sign in", "login", "locked out"),
        "请提供受影响人数、首次失败时间和错误码。多人无法登录时，请按高优先级转交值班工程师。请勿提供密码。",
    ),
    Passage(
        "KB-202",
        ("发票", "invoice", "billing receipt"),
        "管理员可在账单中心下载已结算账单的发票。如需更正抬头，请附订单编号。",
    ),
    Passage(
        "KB-303",
        ("邀请", "invite", "invitation"),
        "请先检查垃圾邮件和邀请邮箱地址，再由管理员在成员管理中重新发送邀请。",
    ),
)


def search(query: str) -> str:
    """Return the best matching passage, or abstain without a keyword match."""
    text = query.casefold()
    scores = [(sum(term in text for term in doc.terms), doc) for doc in CORPUS]
    score, best = max(scores, key=lambda item: item[0])
    return f"[{best.source}] {best.text}" if score else ""
