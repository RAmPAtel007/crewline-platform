import re
from typing import List, Tuple


def extract_markdown_links(text: str) -> List[Tuple[str, str]]:
    """
    Extracts markdown links in the format [text](url).
    BUG: Regex requires non-empty text (.+) instead of (.*), failing on empty link text!
    """
    pattern = r"\[(.+)\]\((https?://[^\s\)]+)\)"
    return re.findall(pattern, text)
