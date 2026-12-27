"""The vocabulary of a model: the table that turns its numbers into text. With one entry changed, the model writes one
thing and the person reads another. It is compared, number by number, with the one the maker published.

A vocabulary travels as the texts in order, joined by a zero byte. An empty text is a number that the maker left free."""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
from pathlib import Path
import re

from .gguf_header import KEPT, Unreadable

MAX_FILE = 64 * 1024 * 1024
MAX_SHOWN = 200
MIN_LIKENESS = 0.5  # Below this the closest official vocabulary belongs to another family.
MIN_GUESSED = 0.99  # The same, for one found by its name.
FILLER = re.compile(rb"|\[PAD\d+\]|<\|?(?:reserved|extra|unused|placeholder|dummy)[\w ]*\|?>", re.IGNORECASE)
# How these vocabularies write each byte: the ones that can be seen as they are, and the rest from U+0100 on.
SEEN = [*range(33, 127), *range(161, 173), *range(174, 256)]
LETTERS = {**{byte: chr(byte) for byte in SEEN}, **{byte: chr(256 + place) for place, byte in enumerate(row for row in range(256) if row not in SEEN)}}
BYTES = {letter: byte for byte, letter in LETTERS.items()}


def pack(tokens: bytes, merges: bytes | None, origin: str) -> dict:
    """`merges` are the rules that join the entries. Only whether they are the same matters, so their hash is enough."""
    return {"tokens": tokens, "merges": hashlib.sha256(merges).hexdigest() if merges else None, "origin": origin}


def joined(numbered: dict[int, str]) -> bytes:
    size = max(numbered, default=-1) + 1
    if size > 10 * len(numbered) + 1000:
        raise ValueError("Numbers without sense")
    return b"\0".join(numbered.get(number, "").encode("utf-8", "replace") for number in range(size))


def of_header(values: dict, origin: str) -> dict | None:
    """That of a GGUF header."""
    if any(isinstance(values.get(key), str) for key in KEPT):
        raise Unreadable("header_type")  # A text where there should be a list: no program could load it.
    tokens = values.get("tokenizer.ggml.tokens")
    return pack(tokens, values.get("tokenizer.ggml.merges"), f"{origin} (tokenizer.ggml.tokens)") if tokens else None


def of_texts(vocab: str, merges: str, origin: str) -> dict:
    """That of a pair of vocab.json and merges.txt."""
    rules = [row for row in merges.splitlines() if row and not row.startswith("#version")]
    return pack(joined({number: text for text, number in json.loads(vocab).items()}), "\0".join(rules).encode(), origin)


def of_folder(folder: Path) -> dict | None:
    """That of a model in Hugging Face format: tokenizer.json, vocab.json or tiktoken.model."""
    def read(name: str) -> bytes:
        path = folder / name
        return path.read_bytes() if path.is_file() and path.stat().st_size <= MAX_FILE else b""

    whole, config = (json.loads(read(name) or b"{}") for name in ("tokenizer.json", "tokenizer_config.json"))
    late = {int(number): row["content"] for number, row in (config.get("added_tokens_decoder") or {}).items()}
    model = whole.get("model")
    if isinstance(model, dict) and isinstance(model.get("vocab"), dict):
        numbered = {**{number: text for text, number in model["vocab"].items()}, **late, **{row["id"]: row["content"] for row in whole.get("added_tokens") or ()}}
        rules = [row if isinstance(row, str) else " ".join(row) for row in model.get("merges") or ()]
        return pack(joined(numbered), "\0".join(rules).encode(), str(folder / "tokenizer.json"))
    if vocab := read("vocab.json"):
        found = of_texts(vocab.decode("utf-8", "replace"), read("merges.txt").decode("utf-8", "replace"), str(folder / "vocab.json"))
        rows = dict(enumerate(row.decode("utf-8", "replace") for row in found["tokens"].split(b"\0")))
        return {**found, "tokens": joined({**rows, **late})}
    if ranks := read("tiktoken.model"):
        pairs = [line.split() for line in ranks.splitlines() if line]
        numbered = {int(number): "".join(LETTERS[byte] for byte in base64.b64decode(text)) for text, number in pairs}
        return pack(joined({**numbered, **late}), None, str(folder / "tiktoken.model"))
    return None


def references(folder) -> tuple[dict, ...]:
    """The stored official vocabularies. One that does not match its hash is no reference: it is an error."""
    rows = []
    for row in json.loads((folder / "index.json").read_text(encoding="utf-8"))["vocabularies"]:
        tokens = gzip.decompress((folder / row["file"]).read_bytes())
        if hashlib.sha256(tokens).hexdigest() != row["sha256"]:
            raise RuntimeError(f"The stored official vocabulary {row['file']} has changed. Get a clean copy of this program")
        rows.append({**row, "id": row["file"], "tokens": tokens.split(b"\0")})
    return tuple(rows)


def readable(token: bytes) -> str:
    """The text that a person would see for an entry."""
    text = token.decode("utf-8", "replace")
    if all(letter in BYTES for letter in text):
        return bytes(BYTES[letter] for letter in text).decode("utf-8", "replace")
    return text


def compare(own: dict, known: tuple[dict, ...]) -> dict:
    """The entries that are not those of the closest official vocabulary. It is chosen by the entries: a name can lie. Many
    extend another one, so the closest is the one with the fewest differences, not the one with the most equal entries."""
    mine = own["tokens"].split(b"\0")
    result = {"origin": own["origin"], "size": len(mine), "reference": None, "publisher": "", "same": 0, "changed": 0, "rows": [], "added": 0, "names": [],
              "same_merges": None}
    best = None
    for row in known:
        official = row["tokens"]
        if sum(map(bytes.__eq__, official, mine)) < (MIN_GUESSED if row.get("guess") else MIN_LIKENESS) * len(official):
            continue
        changed = [(number, text) for number, text in enumerate(official) if text and (number >= len(mine) or mine[number] != text)]
        added = [text for number, text in enumerate(mine) if (number >= len(official) or not official[number]) and not FILLER.fullmatch(text)]
        distance = len(changed) + len(added), len(changed)  # Of two as close, none of what the longest one adds is here: it extends the other.
        if not best or distance < best[0]:
            best = distance, row, changed, added
    if not best:
        return result
    _distance, reference, changed, added = best
    return {**result, "reference": reference["id"], "publisher": reference.get("publisher", ""),
            "same": sum(map(bool, reference["tokens"])) - len(changed), "changed": len(changed), "added": len(added),
            "rows": [{"number": number, "official": readable(text), "own": readable(mine[number]) if number < len(mine) else None}
                     for number, text in changed[:MAX_SHOWN]],
            "names": [readable(text) for text in added[:MAX_SHOWN]],
            "same_merges": own["merges"] == reference["merges"] if own["merges"] and reference["merges"] else None}
