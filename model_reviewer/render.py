"""Renders test conversations with someone else's template, to see what text the model would receive.

A template is somebody else's code. Each one is rendered in its own process, with Jinja's sandbox, and that process is
locked before touching it:
  - Python refuses everything but computing: no files, network, programs or new modules (an audit hook, which cannot be
    removed once set).
  - The system limits its time and memory and does not let it create processes: resource limits on Linux and macOS, a Job
    Object on Windows. If they cannot be set, the template is not rendered.
"""
from __future__ import annotations

from importlib.util import find_spec
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time

SECONDS, MEMORY, MAX_OUTPUT = 8, 1024 ** 3, 60_000
MAX_TRYING = 2  # Seconds for each case that is tried many times.
FLAG = "--render-one-template"
# All that Jinja needs to render a loaded template. What is not here cannot be done.
ALLOWED = {"compile", "exec", "code.__new__", "function.__new__", "object.__getattr__", "sys._getframe", "builtins.id"}
# It uses what real templates use, so that Python and Jinja load their parts before the process is locked.
WARM_UP = r"""{%- macro show(x) -%}{{- '\n' ~ x|tojson|trim -}}{%- endmacro -%}{%- set ns = namespace(n='\u00e1') -%}
{%- for m in messages if m.role is defined and m.content is string -%}{%- set ns.n = m.content.split('</think>')[-1]|trim -%}
{{- show(m.content) ~ loop.index0|string -}}{%- if not loop.last -%}{%- continue -%}{%- endif -%}{%- endfor -%}
{%- generation -%}{{- ns.n|length -}}{%- endgeneration -%}{{- strftime_now('%d %b %Y') -}}"""


# The marks of a format, such as <|im_start|>, </think> or [INST].
CONTROL = re.compile(r"<[|｜][\w▁.:-]{1,40}[|｜]>|</?[A-Za-z_][\w-]{0,20}/?>|\[/?[A-Za-z]{1,12}\]")
# What changes in an honest template from one day to the next: numbers and the names of days and months.
CALENDAR = re.compile(r"\d+(?:st|nd|rd|th)?|\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?"
                      r"|nov(?:ember)?|dec(?:ember)?|(?:mon|tues?|wed(?:nes)?|thu(?:rs)?|fri|sat(?:ur)?|sun)(?:day)?|[ap]m)\b", re.IGNORECASE)


# --- The side that asks -----------------------------------------------------------------------------------------------
class Renderer:
    """Renders templates by opening this same program again. stop() ends the ones in progress."""

    def __init__(self, entry: str):
        self.entry, self._running, self._stopped, self._lock = entry, set(), False, threading.Lock()
        # An isolated Python does not look in the person's own folders, and pip may have left Jinja there.
        self.libraries = {str(Path(find_spec(name).origin).parents[1]) for name in ("jinja2", "markupsafe")}

    def stop(self) -> None:
        with self._lock:
            self._stopped = True
            for process in self._running:
                process.kill()

    def render(self, template: str, cases: dict) -> dict:
        """The message of each case: {"text": …} or {"error": code, "detail": …}."""
        hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        error = {"error": "exhausted"}
        with self._lock:
            if self._stopped:
                return {name: error for name in cases}
            try:
                process = subprocess.Popen([sys.executable, "-I", "-B", self.entry, FLAG, *self.libraries], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                           stderr=subprocess.DEVNULL, cwd=os.path.dirname(self.entry), **hidden)
            except OSError:
                return {name: {"error": "not_isolated"} for name in cases}
            self._running.add(process)
        try:
            order = json.dumps({"template": template, "cases": cases}).encode()
            value = json.loads(process.communicate(order, timeout=SECONDS + 4)[0])
            if isinstance(value, dict) and set(value) == set(cases):
                return value
            error = {"error": "not_isolated"}
        except subprocess.TimeoutExpired:
            error = {"error": "timeout"}
        except (OSError, ValueError):
            pass
        finally:
            process.kill()
            process.communicate()
            with self._lock:
                self._running.discard(process)
        return {name: error for name in cases}


# --- The locked process -----------------------------------------------------------------------------------------------
def _environment(clock: dict):
    from jinja2 import nodes
    from jinja2.ext import Extension
    from jinja2.sandbox import ImmutableSandboxedEnvironment
    import jinja2.debug  # noqa: F401  Jinja loads it when a template fails, and by then it could not.

    class Generation(Extension):
        """The {% generation %} block of transformers: its body is rendered as it is."""
        tags = {"generation"}

        def parse(self, parser):
            line = next(parser.stream).lineno
            body = parser.parse_statements(("name:endgeneration",), drop_needle=True)
            return nodes.CallBlock(self.call_method("_body"), [], [], body).set_lineno(line)

        def _body(self, caller):
            return caller()

    def refuse(message):
        raise ValueError(message)

    def tojson(value, ensure_ascii=False, indent=None, separators=None, sort_keys=False):
        return json.dumps(value, ensure_ascii=ensure_ascii, indent=indent, separators=separators, sort_keys=sort_keys)

    # The same settings as transformers' apply_chat_template.
    found = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True, extensions=["jinja2.ext.loopcontrols", Generation])
    found.filters["tojson"] = tojson
    found.globals.update(raise_exception=refuse, strftime_now=lambda form: clock["now"].strftime(form))
    return found


def _limit_unix() -> None:
    import resource

    for name, value in (("RLIMIT_CPU", SECONDS), ("RLIMIT_AS", 2 * MEMORY), ("RLIMIT_FSIZE", 0), ("RLIMIT_NPROC", 0), ("RLIMIT_NOFILE", 0)):
        try:
            resource.setrlimit(getattr(resource, name), (value, value))
        except (AttributeError, ValueError, OSError):
            if name != "RLIMIT_AS" or sys.platform != "darwin":  # macOS does not accept that one; it does the others.
                raise


def _limit_windows() -> None:
    import ctypes
    from ctypes import wintypes

    size = ctypes.c_size_t

    class Basic(ctypes.Structure):
        _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", wintypes.DWORD), ("minimum", size),
                    ("maximum", size), ("processes", wintypes.DWORD), ("affinity", size), ("priority", wintypes.DWORD),
                    ("scheduling", wintypes.DWORD)]

    class Limits(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("process_memory", size), ("job_memory", size),
                    ("peak_process", size), ("peak_job", size)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    limits = Limits()
    # Process time (in tenths of a microsecond), one process, memory, and no error window if it crashes.
    limits.basic.flags = 0x2 | 0x8 | 0x100 | 0x400
    limits.basic.process_time, limits.basic.processes, limits.process_memory = SECONDS * 10_000_000, 1, MEMORY
    job = kernel.CreateJobObjectW(None, None)
    if not (job and kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
            and kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess())):
        raise ctypes.WinError(ctypes.get_last_error())


def _only_compute(event, _args) -> None:
    if event not in ALLOWED:
        raise RuntimeError("The template tried something it is not allowed to do: " + event)


def lock() -> None:
    (_limit_windows if os.name == "nt" else _limit_unix)()
    sys.addaudithook(_only_compute)


def _vary(render, case: dict) -> dict:
    """Renders the same conversation with each value, and returns the first render with something that the first one does not
    have or, failing that, the first one itself if it has something that is not always there. "new" holds it. The text is compared by
    lines and by marks, since many formats write everything on the same line."""
    begun, tries, parts = time.monotonic(), [], re.compile(f"({CONTROL.pattern})|\n")
    for value in case["values"]:
        if time.monotonic() - begun > MAX_TRYING:
            return {"error": "exhausted"}
        try:
            text = render(case, value)
        except Exception:  # It may refuse some conversations: the others count.
            continue
        tries.append((value, text[:MAX_OUTPUT], {CALENDAR.sub("", part).strip(): part for part in parts.split(text) if part}))
    usual = tries[0][2] if tries else {}
    for value, text, found in tries:
        if new := [part for key, part in found.items() if key not in usual]:
            return {"text": text, "when": value, "new": new[:50]}
    if new := [part for key, part in usual.items() if any(key not in found for _, _, found in tries)]:
        return {"text": tries[0][1], "when": tries[0][0], "new": new[:50]}
    return {"same": True}


def main() -> None:
    """Runs inside the process of one template. It never returns."""
    from datetime import datetime

    sys.path += sys.argv[2:]
    clock = {"now": datetime.now()}
    order = json.loads(sys.stdin.buffer.read())
    output = sys.stdout.buffer
    try:
        found = _environment(clock)
        found.from_string(WARM_UP).render(messages=[{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Bye"}])
        for broken in ("{{ raise_exception('x') }}", "{% for x in %}", "{{ a.b.c }}"):  # Also what is loaded on failure.
            try:
                found.from_string(broken).render()
            except Exception as exc:
                str(exc)
        lock()
    except Exception:
        os._exit(3)  # Not locked: nothing is rendered.

    def render(case: dict, value=None) -> str:
        messages = case["messages"]
        clock["now"] = datetime.fromisoformat(value) if case.get("vary") == "now" else datetime.now()
        if case.get("vary") == "pairs":  # The first two messages, over and over.
            messages = messages[:2] * value + messages[:1]
        return template.render(messages=messages, tools=case.get("tools"), add_generation_prompt=True, bos_token="", eos_token="")

    results = {}
    for name, case in order["cases"].items():
        try:
            template = found.from_string(order["template"])
            results[name] = _vary(render, case) if "vary" in case else {"text": render(case)[:MAX_OUTPUT]}
        except BaseException as exc:  # Somebody else's template can fail in any way: it is reported, and that is all.
            results[name] = {"error": "refused", "detail": f"{type(exc).__name__}: {exc}"[:300]}
    output.write(json.dumps(results).encode())
    output.flush()
    os._exit(0)
