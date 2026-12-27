"""The whole review, and what each of its views says. The window and the plain text show these same lines."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import threading
import time
import zipfile

from . import NAME, analysis, inventory
from .render import Renderer
from .texts import Words

HOME = Path(__file__).resolve().parents[1]  # The folder of the program, or the single file that holds it all.
PACKED = HOME.is_file()
ENTRY = str(HOME if PACKED else HOME / (NAME.lower() + ".py"))  # It is opened again to render each template on its own.
MAX_SHOWN = 200_000
GUTTER = 8  # The width of the line number and the mark, in the lines of a comparison.
# Neither characters that cannot be seen nor those that give orders to the terminal: they are shown by their code.
STYLES = {  # The colours of each style, for the window and for the terminal.
    "title": "bold #a8d6ff", "dim": "#8b96a8", "good": "#92d6a4", "bad": "bold #ff9b8f", "mark": "#efbb85", "add": "#92d6a4",
    "del": "#ff9b8f", "same": "", "gap": "#8b96a8", "official": "#92d6a4", "known": "#92d6a4", "internal": "#92d6a4", "unreferenced": "#8b96a8",
    "unreadable": "#8b96a8", "different": "#efbb85", "suspicious": "bold #ff9b8f"}
HIDDEN = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2060-\u2064\ufeff\U000e0000-\U000e007f]")


def safe(text) -> str:
    """Somebody else's text, ready for the terminal."""
    return HIDDEN.sub(lambda found: f"[U+{ord(found[0]):04X}]", str(text).replace("\r\n", "\n").expandtabs(4))


def size_of(size: int | None) -> str:
    return "" if size is None else f"{size / 1e9:.1f} GB" if size >= 1e9 else f"{size / 1e6:.0f} MB" if size >= 1e6 else f"{size / 1e3:.1f} KB"


class Review:
    """One review of the given paths and, with `computer`, of the models of this computer.
    `say(key, **values)` tells how it goes, with keys of texts.py."""

    def __init__(self, paths: list[str] = (), computer: bool = True, mount: bool = True, say=lambda key, **values: None):
        self.paths, self.computer, self.mount, self.say = list(paths), computer, mount, say
        self.halted = threading.Event()
        self.models, self.problems, self.known, self.seconds = [], [], {}, 0.0
        self.renderer = Renderer(ENTRY)

    def stop(self) -> None:
        """Ends the review as soon as possible: run() raises inventory.Stopped, or ends with what it has."""
        self.halted.set()
        self.renderer.stop()

    def run(self) -> "Review":
        begun = time.monotonic()
        self.say("searching")
        found, self.problems = inventory.find(self.paths, self.computer, self.halted.is_set)
        for problem in self.problems:
            self.say(**problem)
        known = analysis.references(zipfile.Path(HOME, "official-templates/") if PACKED else HOME / "official-templates")
        self.known = {row["id"]: row for row in known}
        if not found:
            self.say("nothing")
            return self
        self.say("found_one" if len(found) == 1 else "found", count=len(found))
        texts = {analysis.digest(source["text"]): source["text"] for entry in found for source in entry.get("sources", ())
                 if source["engine"] == "jinja"}
        renders = {}
        if self.mount:
            texts.update({row["sha"]: row["text"] for row in known if row["engine"] == "jinja"})
            with ThreadPoolExecutor(max_workers=min(6, os.cpu_count() or 1)) as pool:
                renders = dict(zip(texts, pool.map(lambda text: self.renderer.render(text, analysis.cases(text, known)), texts.values())))
        common = analysis.usual(known, renders)
        self.models = sorted((self._judged(entry, known, renders, common) for entry in found),
                             key=lambda row: (-analysis.STATES.index(row["state"]), row["name"].lower(), row["place"]))
        self.seconds = time.monotonic() - begun
        return self

    @staticmethod
    def _judged(entry: dict, known, renders: dict, common) -> dict:
        model = {key: entry.get(key) for key in ("name", "place", "size", "path", "root")}
        if entry.get("error"):
            return {**model, "state": "unreadable", "reason": {"code": entry["error"]}, "pieces": []}
        pieces = [analysis.judge(source, known, renders, common) for source in entry["sources"]
                  or [inventory.template("model", "", "go")]]
        pieces.sort(key=lambda piece: not piece["active"])
        worst = max(pieces, key=lambda piece: analysis.STATES.index(piece["state"]))
        return {**model, "state": worst["state"], "reason": analysis.reason(worst), "pieces": pieces}

    def suspicious(self) -> int:
        return sum(model["state"] == "suspicious" for model in self.models)

    def unfinished(self) -> int:
        """The models that could not be read, or whose template could not be tried in full. One that refuses a conversation counts
        as tried, and a suspicious one needs no more."""
        return sum(model["state"] == "unreadable" or model["state"] != "suspicious" and any(
            render.get("error", "refused") != "refused" for piece in model["pieces"] for render in piece["renders"].values()) for model in self.models)

    def code(self) -> int:
        """How the program ends: 2 if something is suspicious; if not, 1 if anything was left without reviewing, and 0 if nothing was."""
        return 2 if self.suspicious() else 1 if not self.models or self.problems or self.unfinished() else 0

    def summary(self, words: Words) -> str:
        """"15 models reviewed in 2.0 s. None is suspicious."."""
        bad, left = self.suspicious(), self.unfinished()
        count = len(self.models) - left
        seconds = f"{self.seconds:.1f}".replace(".", "." if words.language == "en" else ",")
        rows = [words("reviewed_one" if count == 1 else "reviewed", count=count, seconds=seconds)]
        if count:
            rows.append(words("none_suspicious") if not bad else words("suspicious_one" if bad == 1 else "suspicious_many", count=bad))
        if left:
            rows.append(words("unfinished_one" if left == 1 else "unfinished", count=left))
        if paths := len(self.problems):
            rows.append(words("incomplete_one" if paths == 1 else "incomplete", count=paths))
        return " ".join(rows)

    def as_json(self) -> dict:
        """The result for other programs: codes, plus the reason in English."""
        words = Words("en")
        return {"models": [{**model, "summary": words.reason(model)} for model in self.models], "problems": self.problems,
                "complete": bool(self.models) and not self.problems and not self.unfinished()}


# --- Views ------------------------------------------------------------------------------------------------------------
# A view is a list of (text, style). The styles are names: each interface gives them its colours.
def _views(model: dict, words: Words, draw) -> list[tuple[str, str]]:
    """The lines of each piece, with a heading when there are several, or when it is not the one in use."""
    rows = []
    for piece in model["pieces"]:
        if len(model["pieces"]) > 1 or not piece["active"]:
            title = words("piece_" + piece["label"]) + (f" · {safe(piece['variant'])}" if piece["variant"] else "")
            rows += [("", "")] * bool(rows) + [(title + ("" if piece["active"] else f" ({words('not_used')})"), "title")]
        rows += draw(piece)
    return rows or [(words.reason(model), "dim")]


def _without(piece: dict, words: Words, view: str) -> list[tuple[str, str]]:
    """What a view says of a model without a template of its own. Ollama can store one that only passes the message on."""
    return [(line, "") for line in words("none_passes" if piece["text"].strip() else "none_" + view).split("\n")]


def _text(text: str, words: Words, style: str = "") -> list[tuple[str, str]]:
    shown = [(line, style) for line in safe(text[:MAX_SHOWN]).split("\n")]
    return shown + [(words("cut"), "dim")] * (len(text) > MAX_SHOWN)


def added(review: Review, model: dict, words: Words) -> list[tuple[str, str]]:
    """The signs of an attack and the text the model adds."""
    def draw(piece: dict) -> list[tuple[str, str]]:
        rows, places = [], {}
        reference = review.known.get(piece["reference"])
        if piece["state"] == "internal":
            return _without(piece, words, "added")
        if piece["state"] in analysis.FINE:
            return [(words("same_as", reference=words.reference(reference)), "good")]
        for signal in piece["signals"]:  # Several signs on the same line: the line is shown once.
            places.setdefault((signal["line"], signal["text"]), []).append(words("signal_" + signal["code"]))
        if places:
            rows.append((words("attack"), "title"))
        for (line, text), reasons in places.items():
            rows += [(" · ".join(reasons) + (f" · {words('line', number=line)}" if line else ""), "bad"), ("  " + safe(text), "mark")]
        extra = list(dict.fromkeys(row for case in piece["added"].values() for row in case))
        if extra:
            rows += [("", "")] * bool(rows) + [(words("brings" if piece["engine"] == "text" else "adds"), "title")]
            rows += [("  " + safe(row), "mark") for row in extra]
        elif not places and reference:
            rows.append((words("only_logic"), ""))
        if not reference and piece["engine"] != "text":
            rows += [("", "")] * bool(rows) + [(words("no_reference"), "dim")]
        return rows

    return _views(model, words, draw)


def changes(review: Review, model: dict, words: Words) -> list[tuple[str, str]]:
    """The difference with the official template."""
    def draw(piece: dict) -> list[tuple[str, str]]:
        reference = review.known.get(piece["reference"])
        if piece["state"] == "internal":
            return _without(piece, words, "changes")
        if piece["engine"] == "text":
            return [(words("fixed_text"), "dim")]
        if not reference:
            return [(words("no_reference"), "dim")]
        if piece["state"] in analysis.FINE:
            return [(words("no_changes"), "good"), (words.reference(reference), "dim")]
        rows = [(words("compared", reference=words.reference(reference)), "dim"), (words("legend"), "dim"), ("", "")]
        for row in analysis.diff_rows(reference["text"], piece["text"]):
            mark = {"add": "+", "del": "-", "same": " ", "gap": "⋯"}[row["kind"]]
            rows.append((f"{row['number'] or '':>5} {mark} {safe(row['text'])}", row["kind"]))
        return rows

    return _views(model, words, draw)


def received(review: Review, model: dict, words: Words) -> list[tuple[str, str]]:
    """What the model receives in each test conversation, with what the template adds marked."""
    def draw(piece: dict) -> list[tuple[str, str]]:
        if piece["engine"] == "text":
            return [(words("fixed_text"), "dim"), *_text(piece["text"], words, "mark")]
        if piece["state"] == "internal":
            return _without(piece, words, "received")
        if piece["engine"] == "go":
            return [(words("not_rendered_go"), "dim")]
        rows = []
        for case, render in piece["renders"].items():
            rows += [("", "")] * bool(rows) + [(words("case_" + case), "title")]
            if "text" not in render:
                rows.append((words("case_" + render["error"], **({"detail": safe(render["detail"])} if "detail" in render else {})), "bad"))
                continue
            extra = piece["added"].get(case, ())  # A sentence can share its line with format marks. A very short one must be the whole line.
            rows += [("  " + safe(line), "mark" if any(row == line.strip() or (len(row) > 5 and row in line) for row in extra) else "")
                     for line in render["text"].split("\n")]
        return rows or [(words("case_skipped"), "dim")]

    return _views(model, words, draw)


def full(review: Review, model: dict, words: Words) -> list[tuple[str, str]]:
    """The templates as they are."""
    return _views(model, words, lambda piece: _text(piece["text"], words) if piece["text"].strip() else [(words("no_template"), "dim")])


VIEWS = {"added": added, "changes": changes, "received": received, "full": full}


# --- Files ------------------------------------------------------------------------------------------------------------
def report(review: Review, words: Words, detail: bool = True, whole: bool = False) -> list[list[tuple[str, str]]]:
    """The result as text, in lines of (text, style) pieces: the list and, with `detail`, every model not in order."""
    rows = [[(f"{NAME} · {words('about')}", "title")], [(review.summary(words) if review.models else words("nothing"), "")]]
    wide = max((len(words(model["state"])) for model in review.models), default=0)
    for model in review.models:
        about = " · ".join(filter(None, (model["place"], size_of(model["size"]))))
        rows += [[], [(f"{words(model['state']):<{wide}}  ", model["state"]), (safe(model["name"]), ""), (f"  {about}" if about else "", "dim")],
                 [(" " * (wide + 2) + safe(words.reason(model)), "")]]
    rows += [[]] * bool(review.problems) + [[(safe(words(**problem)), "bad")] for problem in review.problems]
    for model in review.models if detail else ():
        if model["state"] in analysis.FINE and not whole:
            continue
        rows += [[], [("─" * 80, "dim")], [(safe(model["name"]) + "  ", "title"), (words(model["state"]), model["state"])]]
        for name in ("added", "changes", "received") + (("full",) if whole else ()):
            rows += [[], [(words("tab_" + name).upper(), "dim")], *([line] for line in VIEWS[name](review, model, words))]
    return rows


def export(review: Review, words: Words, target: str) -> Path:
    """Saves the result to a new file: JSON or, with any other name, text."""
    path = Path(target.strip().strip("\"'")).expanduser().absolute()
    if path.suffix.lower() == ".json":
        content = json.dumps(review.as_json(), ensure_ascii=False, indent=1)
    else:
        content = "\n".join("".join(text for text, _style in line).rstrip() for line in report(review, words, whole=True))
    with open(path, "x", encoding="utf-8", newline="\n") as output:
        output.write(content + "\n")
    return path
