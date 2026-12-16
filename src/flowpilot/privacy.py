import re


def redact(value: str) -> str:
    value = re.sub(r"(?i)\b(?:bearer\s+|sk-)[\w.-]+", "[REDACTED]", value)
    value = re.sub(
        r"(?i)(password|api[_-]?key|密码)\s*[:：=]\s*\S+", "[REDACTED]", value
    )
    return re.sub(r"[\w.+-]+@[\w.-]+\.\w+", "[EMAIL]", value)


def clean(data):
    if isinstance(data, str):
        return redact(data)
    if isinstance(data, list):
        return [clean(item) for item in data]
    if isinstance(data, dict):
        return {key: clean(value) for key, value in data.items()}
    return data
