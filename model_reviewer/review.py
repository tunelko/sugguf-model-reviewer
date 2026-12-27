"""The whole review, and what each of its views says. The window and the plain text show these same lines."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, wait
import json
import os
from pathlib import Path
import re
import threading
import time
from typing import NamedTuple
import zipfile

from . import NAME, analysis, hub, inventory, vocabulary
from .render import Renderer
from .texts import Words

HOME = Path(__file__).resolve().parents[1]  # The folder of the program, or the single file that holds it all.
PACKED = HOME.is_file()
ENTRY = str(HOME if PACKED else HOME / (NAME.lower() + ".py"))  # It is opened again to render each template on its own.
MAX_SHOWN = 200_000
STAGES = {"search": (0, 45), "online": (45, 75), "render": (75, 100)}  # The part of the whole that each stage takes, more or less.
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
    `say(key, **values)` tells how it goes, with keys of texts.py, and `progress(key, percent, **values)`, what it is doing."""

    def __init__(self, paths: list[str] = (), computer: bool = True, mount: bool = True, say=lambda key, **values: None, online: bool = True,
                 progress=lambda key, percent, **values: None):
        self.paths, self.computer, self.mount, self.say, self.online = list(paths), computer, mount, say, online
        self.halted, self.progress, self.told = threading.Event(), progress, None
        self.models, self.problems, self.known, self.tables, self.seconds = [], [], {}, {}, 0.0
        self.renderer = Renderer(ENTRY)

    def stop(self) -> None:
        """Ends the review as soon as possible: run() raises inventory.Stopped, or ends with what it has."""
        self.halted.set()
        self.renderer.stop()

    def step(self, stage: str, part: float, **values) -> None:
        """Tells how far it is, only when something of what is seen changes."""
        first, last = STAGES[stage]
        now = stage, int(first + (last - first) * part), values
        if now != self.told:
            self.told = now
            self.progress("doing_" + stage, now[1], **values)

    def each(self, stage: str, make, rows, workers: int) -> list:
        """make(row) of every row, several at once, telling how many are done."""
        rows, done, guard = list(rows), [0], threading.Lock()

        def one(row):
            result = make(row)
            with guard:
                done[0] += 1
                self.step(stage, done[0] / len(rows), done=done[0], count=len(rows))
            return result

        if rows:
            self.step(stage, 0, done=0, count=len(rows))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            jobs, results = [pool.submit(one, row) for row in rows], []
            try:
                for job in jobs:
                    while wait([job], timeout=0.5).not_done:  # On Windows, a wait without an end does not notice Ctrl+C.
                        pass
                    results.append(job.result())
            except BaseException:  # Those that are running are told to stop, because leaving waits for them.
                self.stop()
                for job in jobs:
                    job.cancel()
                raise
            return results

    def run(self) -> "Review":
        begun = time.monotonic()
        self.say("searching")
        found, self.problems = inventory.find(self.paths, self.computer, self.halted.is_set, lambda place, part: self.step("search", part, place=place))
        if self.computer and (asleep := inventory.distributions()[1]):
            self.say("wsl_stopped", names=", ".join(asleep))
        for problem in self.problems:
            self.say(**problem)
        def stored(folder: str):
            return zipfile.Path(HOME, folder + "/") if PACKED else HOME / folder

        if not found:
            self.say("nothing")
            return self
        self.say("found_one" if len(found) == 1 else "found", count=len(found))
        known, tables = analysis.references(stored("official-templates")), vocabulary.references(stored("official-vocabularies"))
        self._compare(found, tables)
        if self.online:
            more, others = self._search(found, known)
            known, tables = known + more, tables + others
            self._compare(found, others and tables)
        self.known = {row["id"]: row for row in known}
        self.tables = {row["id"]: {key: value for key, value in row.items() if key != "tokens"} for row in tables}
        texts = {analysis.digest(source["text"]): source["text"] for entry in found for source in entry.get("sources", ())
                 if source["engine"] == "jinja"}
        renders = {}
        if self.mount:
            texts.update({row["sha"]: row["text"] for row in known if row["engine"] == "jinja"})
            renders = dict(zip(texts, self.each("render", lambda text: self.renderer.render(text, analysis.cases(text, known)), texts.values(), min(6, os.cpu_count() or 1))))
        common = analysis.usual(known, renders)
        self.models = sorted((self._judged(entry, known, renders, common) for entry in found),
                             key=lambda row: (-analysis.STATES.index(row["state"]), row["name"].lower(), row["place"]))
        self.seconds = time.monotonic() - begun
        return self

    @staticmethod
    def _compare(found: list[dict], tables: tuple[dict, ...]) -> None:
        """The vocabularies of each model against the official ones. Many models share the same."""
        done = {}
        for entry in found if tables else ():
            rows = []
            for own in filter(None, entry.get("vocabularies") or ()):
                key = own["tokens"], own["merges"]
                if key not in done:
                    done[key] = vocabulary.compare(own, tables)
                rows.append({**done[key], "origin": own["origin"]})
            if rows:  # A model of Ollama can bring several: the worst one is told.
                entry["table"] = max(rows, key=lambda row: (row["changed"], not row["reference"], row["added"]))
                entry["compared"] = all(row["reference"] for row in rows)

    def _search(self, found: list[dict], known: tuple[dict, ...]) -> tuple[tuple[dict, ...], tuple[dict, ...]]:
        """The references on Hugging Face for the models whose template or vocabulary is none of those it brings."""
        same = {analysis.comparable(row["text"]) for row in known}
        wanting = [entry for entry in found if "error" not in entry and (
            ("table" in entry and (not entry["compared"] or entry["table"]["changed"]))
            or any(source["engine"] == "jinja" and analysis.comparable(source["text"]) not in same for source in entry["sources"]))]
        asked = [entry for entry in wanting if entry.get("repositories") or entry.get("search")]
        for entry in wanting:
            entry["note"] = {"code": "origin", "name": ""}
        if asked:
            self.say("online_one" if len(asked) == 1 else "online", count=len(asked))
        site, templates, tables = hub.Hub(self.halted.is_set), {}, {}
        rows = []
        for entry, (more, entry["note"]) in zip(asked, self.each("online", site.lookup, asked, 6)):
            rows += more
        for row in sorted(rows, key=lambda row: (not row["official"], row["guess"], row["id"])):  # Of two equal ones, the maker's.
            about = {key: row[key] for key in ("publisher", "family", "date", "official", "guess")}
            for name, own in row["templates"].items():
                text = own["text"]
                templates.setdefault(text, {**about, "id": f"{row['id']} {name}".strip(), "file": row["id"], "source": own["source"], "text": text,
                                            "sha": analysis.digest(text), "engine": "jinja", "words": frozenset(analysis.words_in(text))})
            if row["tokens"]:
                tables.setdefault(row["tokens"], {**about, "id": row["id"], "source": row["table_source"], "merges": row["merges"], "tokens": row["tokens"].encode().split(b"\0")})
        if site.down:
            self.say("no_connection")
        return tuple(row for text, row in templates.items() if analysis.comparable(text) not in same), tuple(tables.values())

    @staticmethod
    def _judged(entry: dict, known, renders: dict, common) -> dict:
        model = {key: entry.get(key) for key in ("name", "place", "size", "path", "root")}
        model.update(extras=entry.get("extras") or [], unseen=entry.get("unseen") or [], traits=[], vocabulary=entry.get("table"),
                     provider=entry.get("provider"), note=entry.get("note"))
        if entry.get("error"):
            return {**model, "state": "unreadable", "reason": {"code": entry["error"]}, "pieces": []}
        pieces = [analysis.judge(source, known, renders, common) for source in entry["sources"]
                  or [inventory.template("model", "", "go")]]
        pieces.sort(key=lambda piece: not piece["active"])
        worst = max(pieces, key=lambda piece: analysis.STATES.index(piece["state"]))
        model.update(state=worst["state"], reason=analysis.reason(worst), pieces=pieces, traits=analysis.traits(pieces))
        if entry.get("compared"):
            model["unseen"] = [code for code in model["unseen"] if code != "vocabulary"]
        if (table := model["vocabulary"]) and table["changed"] and analysis.STATES.index(model["state"]) < analysis.STATES.index("different"):
            model.update(state="different", reason={"code": "vocabulary", "count": table["changed"], "name": table["publisher"]})
        return model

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
        if more := sum(bool(model["extras"]) for model in self.models):
            rows.append(words("extras_one" if more == 1 else "extras_many", count=more))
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
class Line(NamedTuple):
    """A line of a view. With a label, it is a field of a card. The styles are names: each interface gives them its colours."""
    text: str
    style: str = ""
    label: str = ""


BLANK = Line("")


def _card(fields, words: Words) -> list[Line]:
    """The fields of a card, each one a key of texts.py with its lines. Their values start in the same column, and the ones
    without lines are left out."""
    wide = max(len(words(key)) for key in words.fields()) + 3
    rows = []
    for key, lines in fields:
        for number, (text, style) in enumerate(lines):
            for part, piece in enumerate(text.split("\n")):
                rows.append(Line(piece, style, (words(key) + ":" if not number and not part else "").ljust(wide)))
    return rows


def _piece(piece: dict, words: Words) -> str:
    name = words("piece_" + piece["label"]) + (f" ({safe(piece['variant'])})" if piece["variant"] else "")
    return name if piece["active"] else f"{name} ({words('not_used')})"


def _several(model: dict) -> bool:
    return len(model["pieces"]) > 1 or not all(piece["active"] for piece in model["pieces"])


def _views(model: dict, words: Words, draw) -> list[Line]:
    """The lines of each piece, with a heading when there are several, or when it is not the one in use."""
    rows = []
    for piece in model["pieces"]:
        rows += [BLANK] * bool(rows)
        if _several(model):
            rows.append(Line(_piece(piece, words), "title"))
        rows += draw(piece)
    return rows or _card([("field_problem", [(words.reason(model), "bad")])], words)


def _text(text: str, words: Words, style: str = "") -> list[Line]:
    shown = [Line(line, style) for line in safe(text[:MAX_SHOWN]).split("\n")]
    return shown + [Line(words("cut"), "dim")] * (len(text) > MAX_SHOWN)


def _problems(review: Review, model: dict, words: Words) -> list[tuple[str, str]]:
    """What is wrong with a model, with the text that shows it."""
    rows, places = [], {}
    for piece in model["pieces"]:
        for signal in piece["signals"]:  # Several signs on the same line: the line is shown once.
            places.setdefault((_piece(piece, words) if _several(model) else "", signal["line"], signal["text"]), []).append(signal["code"])
    for (name, line, text), codes in places.items():
        where = ", ".join(filter(None, (words("line", number=line) if line else "", name)))
        rows += [(words("signal_" + code) + (f", {where}" if where else ""), "bad") for code in codes] + [("  " + safe(text), "mark")]
    table = model["vocabulary"]
    if table and table["changed"]:
        rows.append((words("reason_vocabulary", count=table["changed"], name=table["publisher"]), "bad"))
    if not rows and model["state"] in ("different", "unreadable"):
        reference = next((review.known[piece["reference"]] for piece in model["pieces"] if piece["state"] == "different" and piece["reference"]), None)
        rows.append((words("problem_different", name=reference["publisher"]) if reference else words.reason(model), "bad" if model["state"] == "unreadable" else "mark"))
    return rows or [(words("problem_none"), "good")]


def _diagnosis(model: dict, words: Words) -> str:
    state, code = model["state"], model["reason"]["code"]
    if state in ("different", "unreferenced"):
        return words("diagnosis_" + {"adds": "adds", "vocabulary": "vocabulary", "own_instructions": "adds", "not_rendered": "not_rendered"}.get(code, state))
    if state == "internal" and any(piece["text"].strip() for piece in model["pieces"]):
        return words("diagnosis_passes")
    return words("diagnosis_" + state)


def _compared(review: Review, piece: dict, words: Words) -> tuple[str, str]:
    """How a piece compares with the official one, in one sentence."""
    reference = review.known.get(piece["reference"])
    if piece["engine"] == "text":
        return words("fixed_text"), ""
    if piece["state"] == "internal":
        return words("template_passes" if piece["text"].strip() else "template_none"), ""
    if not reference:
        return words("no_reference"), ""
    fine = piece["state"] in analysis.FINE
    return words("same_as" if fine else "unlike", reference=words.reference(reference)), "good" if fine else "mark"


def _entries(table: dict, words: Words) -> tuple[str, str]:
    """How the vocabulary compares with the published one, in one sentence."""
    if not table["reference"]:
        return words("no_vocabulary"), ""
    if table["changed"]:
        return words("entries_changed", count=table["changed"], name=table["publisher"]), "bad"
    return words("same_entries", count=table["same"], name=table["publisher"]), "good"


def card(review: Review, model: dict, words: Words) -> list[Line]:
    """The model at a glance: who published it, what is wrong with it and what that means."""
    adds, templates, extras = [], [], []
    for piece in model["pieces"]:
        adds += [(safe(row), "mark") for row in dict.fromkeys(row for case in piece["added"].values() for row in case)]
        said, style = _compared(review, piece, words)
        templates.append((f"{_piece(piece, words)}: {said[0].lower()}{said[1:]}" if _several(model) else said, style))
    for code in dict.fromkeys(row["code"] for row in model["extras"]):
        names = [safe(row["name"]) for row in model["extras"] if row["code"] == code and row["name"]]
        extras += [(words("extra_" + code), "")] + [("  " + ", ".join(names), "mark")] * bool(names)
    notes = [(words("trait_" + code), "") for code in model["traits"]]
    alone = any(piece["active"] and piece["engine"] == "jinja" and not piece["reference"] for piece in model["pieces"]) or "vocabulary" in model["unseen"]
    if model["note"] and alone:
        notes.append((words("note_" + model["note"]["code"], name=safe(model["note"]["name"])), ""))
    who, table = model["provider"], model["vocabulary"]
    entries = [_entries(table, words)] + [(words("entries_added", count=table["added"]), "mark")] * bool(table["added"]) if table else []
    return [
        *_card([("field_provider", [(words("provider_" + who["source"], name=safe(who["name"])) if who else words("provider_unknown"), "")]),
                ("field_problem", _problems(review, model, words)), ("field_diagnosis", [(_diagnosis(model, words), "")]), ("field_adds", list(dict.fromkeys(adds)))], words),
        BLANK,
        *_card([("field_template", templates), ("field_vocabulary", entries),
                ("field_notes", notes), ("field_extras", extras),
                ("field_unseen", [(words("unseen_" + code), "") for code in model["unseen"]] if model["pieces"] else [])], words),
        *[BLANK] * bool(model["pieces"]),
        *_card([("field_program", [(model["place"], "")] if model["place"] else []), ("field_size", [(size_of(model["size"]), "")] if model["size"] else []),
                ("field_file", [(safe(model["path"]), "")] if model["path"] else [])], words)]


def _sources(reference: dict | None, origin: str, words: Words) -> list[tuple]:
    """The two sides of a comparison: what was published and what was read here."""
    published = [("field_official" if reference.get("official", True) else "field_known", [(words.reference(reference), "")]),
                 ("field_published", [(reference["source"], "dim")])] if reference else []
    return [*published, ("field_read", [(safe(origin), "dim")])]


def _vocabulary(review: Review, table: dict, words: Words) -> list[Line]:
    """The entries of the vocabulary that are not the official ones."""
    rows = [(f"{row['number']}: “{safe(row['official'])}” → " + (words("entry_missing") if row["own"] is None else f"“{safe(row['own'])}”"), "mark") for row in table["rows"]]
    rows += [(words("cut"), "dim")] * (table["changed"] > len(table["rows"]))
    more = [(f"{table['added']}: " + ", ".join(f"“{safe(name)}”" for name in table["names"]), "mark")] * bool(table["added"])
    return [Line(words("vocabulary"), "title"), *_card([
        ("field_result", [_entries(table, words)]), ("field_changes", rows), ("field_adds", more),
        ("field_notes", [(words("other_merges"), "")] * (table["same_merges"] is False)),
        *_sources(review.tables.get(table["reference"]), table["origin"], words)], words)]


def changes(review: Review, model: dict, words: Words) -> list[Line]:
    """The difference with the official template and the official vocabulary."""
    def draw(piece: dict) -> list[Line]:
        reference = review.known.get(piece["reference"])
        said, style = _compared(review, piece, words)
        if reference:
            said = words("no_changes" if piece["state"] in analysis.FINE else "has_changes")
        rows = _card([("field_result", [(said, style)]), *_sources(reference, piece["origin"], words)], words)
        if reference and piece["state"] not in analysis.FINE:
            rows += [BLANK, Line(words("legend"), "dim")]
            for row in analysis.diff_rows(reference["text"], piece["text"]):
                mark = {"add": "+", "del": "-", "same": " ", "gap": "⋯"}[row["kind"]]
                rows.append(Line(f"{row['number'] or '':>5} {mark} {safe(row['text'])}", row["kind"]))
        return rows

    rows, table = _views(model, words, draw), model["vocabulary"]
    if not table or not model["pieces"]:
        return rows
    if not _several(model):
        rows.insert(0, Line(words("field_template"), "title"))
    own = _vocabulary(review, table, words)
    return [*own, BLANK, *rows] if table["changed"] else [*rows, BLANK, *own]


def received(review: Review, model: dict, words: Words) -> list[Line]:
    """What the model receives in each test conversation, with what the template adds marked."""
    def draw(piece: dict) -> list[Line]:
        def result(key: str) -> list[Line]:
            return _card([("field_result", [(words(key), "")])], words)

        if piece["engine"] == "text":
            return [*result("fixed_text"), BLANK, *_text(piece["text"], words, "mark")]
        if piece["state"] == "internal":
            return result("diagnosis_passes" if piece["text"].strip() else "none_received")
        if piece["engine"] == "go":
            return result("not_rendered_go")
        rows = []
        for case, render in piece["renders"].items():
            rows += [BLANK] * bool(rows)
            failed = [] if "text" in render else [(words("case_" + render["error"], **({"detail": safe(render["detail"])} if "detail" in render else {})), "bad")]
            rows += _card([("field_test", [(words("case_" + case), "title")]), ("field_result", failed)], words)
            extra = piece["added"].get(case, ())  # A sentence can share its line with format marks. A very short one must be the whole line.
            rows += [Line("  " + safe(line), "mark" if any(row == line.strip() or (len(row) > 5 and row in line) for row in extra) else "")
                     for line in render.get("text", "").split("\n") if not failed]
        return rows or result("case_skipped")

    return _views(model, words, draw)


def full(review: Review, model: dict, words: Words) -> list[Line]:
    """The templates as they are."""
    def draw(piece: dict) -> list[Line]:
        if not piece["text"].strip():
            return _card([("field_result", [(words("no_template"), "")])], words)
        return [*_card([("field_read", [(safe(piece["origin"]), "dim")])], words), BLANK, *_text(piece["text"], words)]

    return _views(model, words, draw)


VIEWS = {"card": card, "changes": changes, "received": received, "full": full}


# --- Files ------------------------------------------------------------------------------------------------------------
def report(review: Review, words: Words, detail: bool = True, whole: bool = False) -> list[list[tuple[str, str]]]:
    """The result as text, in lines of (text, style) pieces: the list and, with `detail`, every model not in order."""
    rows = [[(f"{NAME}: {words('about')}", "title")], [(review.summary(words) if review.models else words("nothing"), "")]]
    wide = max((len(words(model["state"])) for model in review.models), default=0)
    for model in review.models:
        about = ", ".join(filter(None, (model["place"], size_of(model["size"]))))
        rows += [[], [(f"{words(model['state']):<{wide}}  ", model["state"]), (safe(model["name"]), ""), (f"  {about}" if about else "", "dim")],
                 [(" " * (wide + 2) + safe(words.reason(model)), "")], *[[(" " * (wide + 2) + safe(model["path"]), "dim")]] * bool(model["path"])]
    rows += [[]] * bool(review.problems) + [[(safe(words(**problem)), "bad")] for problem in review.problems]
    for model in review.models if detail else ():
        if model["state"] in analysis.FINE and not model["extras"] and not whole:
            continue
        rows += [[], [("─" * 80, "dim")], [(safe(model["name"]) + "  ", "title"), (words(model["state"]), model["state"])]]
        for name in ("card", "changes", "received") + (("full",) if whole else ()):
            rows += [[], [(words("tab_" + name).upper(), "dim")], *([(line.label, "title"), (line.text, line.style)] for line in VIEWS[name](review, model, words))]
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
