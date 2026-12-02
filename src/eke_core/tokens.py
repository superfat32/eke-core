"""Compact evidence serialization and a local token estimate."""
import json
import re


def wire(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _text_tokens(text):
    # Count words and numbers separately from punctuation and non-Latin scripts.
    words = re.finditer(r"[A-Za-z]+|[0-9]+|[^\x00-\x7f]|[^\w\s]|_+|\s+", text)
    total = 0
    for match in words:
        word = match[0]
        if not word.isascii():
            total += 2
        elif word.isalpha() or word.isdigit() or word.isspace():
            total += (len(word) + 3) // 4
        else:
            total += len(word)
    return total
