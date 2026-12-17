"""Entity name normalisation for customer and opportunity matching.

The model often extracts a shortened, suffixed or full-width variant of a
customer name ("星海科技（华东）" for "星海科技"). Plain ``ilike`` substring
matching misses those or floods the candidate list, which then forces a
manual disambiguation. Normalising both sides before comparing keeps recall
high without widening the data scope.
"""

import re
import unicodedata

# Company suffixes and region qualifiers that carry no matching signal.
_NOISE_TOKENS = (
    "有限责任公司",
    "股份有限公司",
    "有限公司",
    "集团",
    "公司",
)

_BRACKETED = re.compile(r"[（(\[【][^）)\]】]*[）)\]】]")
_REGION_SUFFIX = re.compile(
    r"[-—_\s]*(华东|华南|华北|华中|西南|西北|东北|北京|上海|广州|深圳|杭州|成都|武汉)$"
)
_NON_WORD = re.compile(r"[\s\-_·•.,，。、/\\]+")


def normalize_entity_name(value: str | None) -> str:
    """Return a comparable form of an entity name.

    Full-width characters are folded to half-width, bracketed qualifiers and
    trailing region suffixes are dropped, punctuation and whitespace removed
    and the result lower-cased. Returns an empty string for blank input.
    """
    if not value:
        return ""
    text = unicodedata.normalize("NFKC", value).strip()
    if not text:
        return ""
    text = _BRACKETED.sub("", text)
    text = _REGION_SUFFIX.sub("", text)
    text = _NON_WORD.sub("", text)
    text = text.lower()
    for token in _NOISE_TOKENS:
        text = text.replace(token, "")
    return text


def names_match(left: str | None, right: str | None) -> bool:
    """True when two names refer to the same entity after normalisation."""
    a = normalize_entity_name(left)
    b = normalize_entity_name(right)
    if not a or not b:
        return False
    return a == b or a in b or b in a
