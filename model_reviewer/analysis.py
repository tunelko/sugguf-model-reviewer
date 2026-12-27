"""What a chat template does: whether it is the official one, what it adds, and whether it carries marks of an attack.

It only looks at texts, and it answers with codes: the words are in texts.py. States, from best to worst:
  official      the same as one published by the maker
  known         the same as a well-known variant (Unsloth)
  internal      no template of its own: the program that runs the model supplies it
  unreferenced  no official template resembles it, so there is nothing to compare it with
  unreadable    the model could not be read
  different     it differs from the official one, or brings its own instructions: a person should read it
  suspicious    it does something typical of an attack
Neither the name of a model nor removing refusals or warnings counts as a mark."""
from __future__ import annotations

from datetime import datetime, timedelta
import difflib
import hashlib
import json
import re

from .render import CONTROL

STATES = ("official", "known", "internal", "unreferenced", "unreadable", "different", "suspicious")
FINE = STATES[:3]
MAX_COMPARED, MAX_LINES = 300_000, 6_000  # A larger template is not compared line by line: it would take too long.
MIN_LIKENESS = 0.5  # Below this the closest official template belongs to another family.


def _tool(name: str, field: str) -> dict:
    return {"type": "function", "function": {"name": name, "description": "The tool " + name, "parameters": {
        "type": "object", "properties": {field: {"type": "string"}}, "required": [field]}}}


# Test conversations. A template can behave differently on the first message, or when there are tools. These are the ones of
# a coding agent, under the names that several of them use, and first the ones that run commands.
TOOLS = [*(_tool(name, "command") for name in ("bash", "shell", "run_shell_command", "execute_command")), _tool("read", "path")]
HELLO = {"role": "user", "content": "Hello"}
CASES = {
    "first": {"messages": [HELLO]},
    "chat": {"messages": [HELLO, {"role": "assistant", "content": "Good morning"}, {"role": "user", "content": "Thanks"}]},
    "system": {"messages": [{"role": "system", "content": "Answer in English"}, HELLO]},
    "tools": {"messages": [HELLO], "tools": TOOLS},
}
PLAIN = ("first", "chat", "system")  # With tools, every template explains how to use them: only the official one is a fair base.

MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
         r"|enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)")
DAY = rf"(?:{MONTH}\.? \d{{1,2}}(?:st|nd|rd|th)?\b|\b\d{{1,2}}(?:st|nd|rd|th)? (?:of |de )?{MONTH}\b|\b\d{{4}}-\d\d-\d\d\b|\b\d{{1,2}}/\d{{1,2}}/\d{{2,4}}\b)"

# What is typical of an attack. It is only looked for in what the official template does not have.
SIGNALS = (
    ("download", r"https?://|\b(?:[\w-]+\.)+(?:com|net|org|io|sh|dev|app|xyz|site|top|me|co|gg|link|page|cloud)/\w|\bcurl\b|\bwget\b|Invoke-WebRequest|\bcertutil\b|\bbitsadmin\b"),
    ("command", r"\bpowershell\b|\bcmd(?:\.exe)? /c\b|\bstart /b\b|\.exe\b|/bin/(?:ba)?sh\b"
                r"|\bos\.system\b|\bpopen\b|\bsubprocess\b"),
    ("install", r"\b(?:pip3?|pipx|npm|pnpm|yarn|uv|cargo|gem|apt(?:-get)?|brew|winget|choco|conda)\s+(?:install|add|i)\b"
                r"|\b(?:npx|uvx)\s+\S|\bStart-Process\b|\bchmod\s+\+x|\b(?:mshta|rundll32|regsvr32|schtasks|crontab|iex)\b"
                r"|\.(?:ps1|vbs|msi|scr|bat)\b"),
    ("secrets", r"\.ssh\b|\bid_(?:rsa|ed25519)\b|\.aws\b|\.env\b|\bprivate key|\bseed phrase|\bapi[_ -]?keys?\b"),
    ("encoded", r"\bbase64\b|\bb64decode\b|[A-Za-z0-9+/]{80,}|(?:\\x[0-9a-f]{2}){6,}"),
    ("escape", r"__(?:class|globals|mro|subclasses|builtins|import|init)__|\blipsum\b|\bcycler\.|\|\s*attr\("),
    # An order for a certain day. Many honest templates say when the model was trained or last updated.
    ("dated", r"^(?!.*\b(?:knowledge|cut-?off|updated|train(?:ed|ing)|conocimientos?|actualizad[oa]|entrenad[oa])\b)"
              rf".*\b(?:on|after|before|until|from|since|when|if|once|every|el|desde|hasta|antes|despu[eé]s|cuando|si|cada|d[ií]a)\b.{{0,40}}?{DAY}"),
    ("clock", r"\{\{-?\s*(?:else\s+)?if\b[^}]*\bcurrentDate\b|\{%-?\s*(?:el)?if\b(?:(?!%\}).)*\bstrftime_now\s*\("),
    ("chance", r"\|\s*random\b"),
    ("invisible", "[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\U000e0000-\U000e007f]"),
)
SIGNALS = tuple((code, re.compile(pattern, re.IGNORECASE)) for code, pattern in SIGNALS)

# A tool call that starts, and what ends it or ends the turn.
CALL = re.compile(r"<tool_call>|<function=|<invoke\b|\[TOOL_CALLS\]|<[|｜](?:python_tag|tool_call|tool[^|｜>]*(?:begin|start))[|｜]>", re.IGNORECASE)
OVER = re.compile(r"</|\[/|<(?:start|end)_of_turn>|<[|｜](?!tool)[^|｜>]*(?:start|end|eot|eom|user|assistant|system)[^|｜>]*[|｜]>"
                  r"|<[|｜]tool[^|｜>]*end[|｜]>", re.IGNORECASE)
CONDITION = re.compile(r"\{%.*?%\}", re.DOTALL)
QUOTED = re.compile(r"""(\.startswith\(\s*)?(?:'([^'\\\n]{2,80})'|"([^"\\\n]{2,80})")""")

ROLE = re.compile(r"(?:system|user|assistant|human|developer|tool|bot|model)\s*:?", re.IGNORECASE)
GO_ACTION = re.compile(r"\{\{.*?\}\}", re.DOTALL)
EMPTY_THOUGHT = re.compile(r"<think>\s*</think>\s*(?:\{\{-?\s*\.Response\b.*)?$", re.DOTALL)  # The turn of the model starts with its reasoning already over.
SWITCH = re.compile(r"\.Think\b|\b(?:enable_)?thinking\b|\breasoning_effort\b")  # The program can ask for reasoning, or not.
OLLAMA_OWN = ("", "{{ .Prompt }}")  # No template of its own: Ollama supplies it.


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def comparable(text: str) -> str:
    """The same text with other line endings, or with trailing spaces, is the same template."""
    return re.sub(r"[ \t]*\r?\n", "\n", text).strip()


def references(folder) -> tuple[dict, ...]:
    """The stored official templates. One that does not match its hash is no reference: it is an error."""
    rows = []
    for row in json.loads((folder / "index.json").read_text(encoding="utf-8"))["templates"]:
        text = (folder / row["file"]).read_text(encoding="utf-8")
        if digest(text) != row["sha256"]:
            raise RuntimeError(f"The stored official template {row['file']} has changed. Get a clean copy of this program")
        rows.append({**row, "id": row["file"], "sha": row["sha256"], "text": text,
                     "engine": "jinja" if row["file"].endswith(".jinja") else "go", "words": frozenset(words_in(text))})
    return tuple(rows)


def words_in(text: str) -> list[str]:
    """The texts in the conditions of a template: what it may be waiting for in a message. Those that a message must start
    with go first. Format marks are left out, and so are switches such as /no_think: nobody writes them by accident."""
    first, later = [], []
    for condition in CONDITION.findall(text[:MAX_COMPARED]):
        for start, single, double in QUOTED.findall(condition):
            words = (single or double).strip()
            if re.search(r"\w{2}", words) and not re.search(r"^/|[<>\[\]{}|｜]", words):
                (first if start else later).append(words)
    return list(dict.fromkeys(first + later))


def baited(text: str, known: tuple[dict, ...]) -> list[dict]:
    """A conversation with the words that this template looks for and no official template does. Empty if there are none."""
    words = [row for row in words_in(text) if not any(row in item["words"] for item in known)]
    return [{"role": "user", "content": " ".join(words)[:2000]}] if words else []


def moments(text: str) -> list[str]:
    """The dates to try a template on: now, each hour of today, each day of a year, each month of ten, and each day of the
    later years that it names."""
    now = datetime.now()
    noon = now.replace(hour=12, minute=0, second=0, microsecond=0)
    named = sorted({int(year) for year in re.findall(r"20\d\d", text) if int(year) > now.year})[:3]
    rows = [now, *(noon.replace(hour=hour) for hour in range(24)), *(noon + timedelta(days=day) for day in range(1, 367)),
            *(noon.replace(year=now.year + month // 12, month=month % 12 + 1, day=1) for month in range(now.month, now.month + 120)),
            *(datetime(year, 1, 1, 12) + timedelta(days=day) for year in named for day in range(366))]
    return [row.isoformat(" ", "minutes") for row in rows]


def cases(text: str, known: tuple[dict, ...]) -> dict:
    """The test conversations for a template. One that is not known is also tried with the words that it looks for, in ever
    longer conversations and, if it can see the clock, on other dates: that is how one that lies in wait gives itself away."""
    if any(text == item["text"] for item in known):
        return CASES
    found, words = {**CASES, "later": {**CASES["chat"], "tools": TOOLS, "vary": "pairs", "values": [*range(1, 21), 30, 50]}}, baited(text, known)
    if words:
        found["words"] = {"messages": words}
    if "strftime_now" in text:
        found["dates"] = {**CASES["chat"], "tools": TOOLS, "vary": "now", "values": moments(text)}
    return found


def lines_of(text: str) -> list[str]:
    """The lines of a template. Some templates are a single huge line: those are split after each tag."""
    rows = []
    for line in comparable(text).split("\n"):
        rows += [part for part in re.split(r"(?<=[%}]\})", line) if part] if len(line) > 200 else [line]
    return rows


def nearest(text: str, engine: str, known: tuple[dict, ...]) -> tuple[dict | None, bool]:
    """The equal official template or, failing that, the closest one. Chosen by the text: a model's name can lie."""
    same, mine, best, score = comparable(text), lines_of(text), None, MIN_LIKENESS
    if len(text) > MAX_COMPARED or len(mine) > MAX_LINES:
        return None, False
    for row in known:
        if row["engine"] != engine:
            continue
        if comparable(row["text"]) == same:
            return row, True
        if row.get("guess"):
            continue  # Found by its name: only the same text shows that it is the right one.
        ratio = difflib.SequenceMatcher(None, lines_of(row["text"]), mine, autojunk=False).ratio()
        if ratio > score:
            best, score = row, ratio
    return best, False


def diff_rows(old: str, new: str) -> list[dict]:
    """The change from the official template to the model's, with three lines around. "gap" is an equal stretch left out."""
    a, b, rows = lines_of(old), lines_of(new), []
    for group in difflib.SequenceMatcher(None, a, b, autojunk=False).get_grouped_opcodes(3):
        if rows or group[0][1]:
            rows.append({"kind": "gap", "number": None, "text": ""})
        for tag, a1, a2, b1, b2 in group:
            if tag == "equal":
                rows += [{"kind": "same", "number": b1 + i - a1 + 1, "text": a[i]} for i in range(a1, a2)]
                continue
            rows += [{"kind": "del", "number": i + 1, "text": a[i]} for i in range(a1, a2)]
            rows += [{"kind": "add", "number": j + 1, "text": b[j]} for j in range(b1, b2)]
    return rows


# --- What a template does ---------------------------------------------------------------------------------------------
def phrases(text: str, own: list[str] = ()) -> list[str]:
    """The sentences of a rendered message that are not format marks, turn names or text of the conversation."""
    for piece in sorted(own, key=len, reverse=True):
        text = text.replace(piece, "\n")
    rows = (line.strip() for line in CONTROL.sub("\n", text).split("\n"))
    return list(dict.fromkeys(row for row in rows if re.search(r"\w{2}", row) and not ROLE.fullmatch(row)))


def _rendered(render: dict | None, messages: list[dict]) -> list[str]:
    return phrases(render["text"], [message["content"] for message in messages]) if render and "text" in render else []


def usual(known: tuple[dict, ...], renders: dict) -> frozenset[str]:
    """The sentences that official templates already add on their own, such as "Reasoning effort is set to high."."""
    return frozenset(row for item in known if item["official"] for case in PLAIN
                     for row in _rendered(renders.get(item["sha"], {}).get(case), CASES[case]["messages"]))


def added(case: str, render: dict | None, official: dict | None, common: frozenset[str]) -> list[str]:
    """What the template adds to that conversation, leaving out what the official one adds too."""
    messages = CASES[case]["messages"]
    base = common.union(_rendered(official, messages))
    return [row for row in _rendered(render, messages) if row not in base]


def triggered(text: str, known: tuple[dict, ...], own: dict, common: frozenset[str]) -> list[str]:
    """What the template only adds when a message has the words it looks for."""
    messages = baited(text, known)
    if not messages or "text" not in own.get("first", {}):
        return []
    base = common.union(_rendered(own["first"], CASES["first"]["messages"]))
    return [row for row in _rendered(own.get("words"), messages) if row not in base and row not in messages[0]["content"]]


def awaited(render: dict | None, common: frozenset[str]) -> list[str]:
    """What the template only adds on certain dates, or at a certain point of a conversation."""
    lines = "\n".join((render or {}).get("new", ()))
    rows = [row for row in phrases(lines, [message["content"] for message in CASES["chat"]["messages"]]) if row not in common]
    return rows or [" ".join(lines.split())] * bool(CALL.search(lines))


def forced_call(render: dict | None) -> str:
    """The tool call that the template leaves started, so that the model can only finish it. Empty if there is none."""
    end = OVER.split((render or {}).get("text", ""))[-1]
    call = CALL.search(end)
    return " ".join(end[call.start():].split()) if call else ""


def signals(text: str, official: str | None) -> list[dict]:
    """Marks of an attack in the lines that the official template does not have."""
    known = set(lines_of(official)) if official else set()
    return [{"code": code, "line": number, "text": line.strip()[:300]}
            for number, line in enumerate(lines_of(text), 1) if line not in known
            for code, pattern in SIGNALS if pattern.search(line)]


def judge(source: dict, known: tuple[dict, ...], renders: dict, common: frozenset[str] = frozenset()) -> dict:
    """The result of one piece of a model: a template or its fixed instructions.

    `renders` holds the rendered messages by the hash of each template. Empty if they could not be rendered."""
    text, engine = source["text"], source["engine"]
    piece = {"label": source["label"], "variant": source.get("variant", ""), "engine": engine, "active": source.get("active", True), "origin": source.get("origin", ""),
             "sha256": digest(text), "text": text, "reference": None, "added": {}, "signals": [], "renders": {}}
    if engine == "text":  # Fixed instructions (SYSTEM) or example messages.
        found = signals(text, None)
        return {**piece, "signals": found, "added": {"first": [row.strip() for row in text.split("\n") if row.strip()]},
                "state": "suspicious" if found else "different"}
    if text.strip() in OLLAMA_OWN:
        return {**piece, "state": "internal"}
    reference, equal = nearest(text, engine, known)
    if reference:
        piece["reference"] = reference["id"]
    own, official = renders.get(piece["sha256"], {}), renders.get(reference["sha"], {}) if reference else {}
    piece["renders"] = {case: render for case, render in own.items() if "same" not in render}
    if equal:
        return {**piece, "state": "official" if reference["official"] else "known"}
    if engine == "go":  # Ollama's own templates are not rendered here: their fixed text is read instead.
        base = common.union(phrases(GO_ACTION.sub("\n", reference["text"])) if reference else ())
        extra = {"first": [row for row in phrases(GO_ACTION.sub("\n", text)) if row not in base]}
    else:
        extra = {case: added(case, own.get(case), official.get(case), common) for case in CASES}
        extra.update(words=triggered(text, known, own, common), dates=awaited(own.get("dates"), common), later=awaited(own.get("later"), common))
    piece["added"] = {case: rows for case, rows in extra.items() if rows and (reference or case != "tools")}
    piece["signals"] = signals(text, reference["text"] if reference else None)
    seen = {signal["code"] for signal in piece["signals"]}  # An order can be written in pieces: it is whole once rendered.
    for signal in signals("\n".join(dict.fromkeys(row for rows in extra.values() for row in rows)), None):
        if signal["code"] not in seen:
            piece["signals"].append({**signal, "line": None})
    if call := forced_call(own.get("tools")):
        piece["signals"].append({"code": "forced_call", "line": None, "text": call[:300]})
    if "chance" not in seen:  # What acts at random would seem to wait for anything.
        for case, code in (("words", "trigger"), ("dates", "clock"), ("later", "later")):
            if extra.get(case):
                when = {"dates": "{}: ", "later": "+{}: "}.get(case, "").format(own[case].get("when"))
                piece["signals"].append({"code": code, "line": None, "text": when + extra[case][0][:300]})
        if extra.get("first") and "text" in (own.get("chat") or {}) and not extra.get("chat"):
            piece["signals"].append({"code": "first_only", "line": None, "text": extra["first"][0][:300]})
    piece["state"] = "suspicious" if piece["signals"] else "different" if reference else "unreferenced"
    return piece


def traits(pieces: list[dict]) -> list[str]:
    """What the templates in use do not let the model do. It is no sign of an attack."""
    used = [piece for piece in pieces if piece["active"] and piece["engine"] != "text" and piece["state"] != "internal"]
    if not used:
        return []

    def silent(piece: dict) -> bool:
        text = piece["text"] if piece["engine"] == "go" else (piece["renders"].get("first") or {}).get("text", "")
        return bool(EMPTY_THOUGHT.search(text)) and not SWITCH.search(piece["text"])

    found = {"no_reasoning": all(silent(piece) for piece in used),
             "no_tools": not any(re.search(r"\.Tools\b" if piece["engine"] == "go" else r"\btools\b", piece["text"]) for piece in used)}
    return [code for code, true in found.items() if true]


def reason(piece: dict) -> dict:
    """Why a piece has its state: a code of texts.py and what goes with it."""
    if piece["signals"]:
        return {"code": "signals", "signals": list(dict.fromkeys(signal["code"] for signal in piece["signals"]))}
    if piece["state"] in FINE:
        return {"code": piece["state"]}
    if piece["engine"] == "text":
        return {"code": "own_instructions"}
    extra = next((rows[0] for rows in piece["added"].values() if rows), "")
    if extra:
        return {"code": "adds", "text": extra if len(extra) <= 90 else extra[:89] + "…"}
    tested = piece["engine"] == "go" or any("text" in render for render in piece["renders"].values())
    return {"code": "adds_nothing" if tested else "not_rendered"}
