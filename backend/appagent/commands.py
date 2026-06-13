"""Pure parser for the 'apply' command. No I/O. Testable."""
import re


def parse_apply(text: str):
    """'Apply to Bosch internship #3' -> ('Bosch', 3). Returns None if not an apply command."""
    t = (text or "").strip()
    if not re.match(r"(?i)^apply\b", t):
        return None
    m = re.search(r"#\s*(\d+)", t) or re.search(r"\b(\d+)\b", t)
    index = int(m.group(1)) if m else 1
    body = re.sub(r"(?i)^apply\s+(to\s+)?", "", t)
    body = re.split(r"(?i)\binternship\b|\bjob\b|#|\d", body)[0]
    company = body.strip(" ,.").strip()
    return (company, index) if company else None
