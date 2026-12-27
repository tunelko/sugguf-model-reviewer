"""The command line. Without options it opens the window; when nobody is looking (a pipe, a task) it writes text."""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import __version__
from .texts import LANGUAGES, Words

ABOUT = """Reviews the chat templates of local models: whether each one is the maker's own, what text it adds to your
messages, and whether it carries signs of an attack. It never loads, changes or deletes a model. If
it brings no official template for one, it looks for it on Hugging Face."""
ENDING = "It exits with 0 if everything was reviewed and nothing is suspicious, 2 if something is suspicious, and 1 if anything could not be reviewed."


class Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse uses 2, which here means "suspicious".
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: {message}\n")


def arguments() -> argparse.Namespace:
    parser = Parser(description=ABOUT, epilog=ENDING)
    parser.add_argument("paths", nargs="*", metavar="PATH", help="a GGUF or .basalt model, a Modelfile, a loose .jinja template, or a folder of models, Ollama or "
                                                                 "Hugging Face. Without it, the models of this computer")
    parser.add_argument("--text", action="store_true", help="write the result as text instead of opening the window")
    parser.add_argument("--full", action="store_true", help="with --text, every model in full, with its template")
    parser.add_argument("--json", metavar="FILE", help="save the result as JSON to a new file, or write it with -")
    parser.add_argument("--offline", action="store_true", help="do not connect to Hugging Face: only compare with the official ones that it brings")
    parser.add_argument("--no-render", action="store_true", help="only read the templates, without rendering test messages")
    parser.add_argument("--lang", choices=LANGUAGES, default="en", help="language of the result (default: en)")
    parser.add_argument("--no-intro", action="store_true", help="open the window at once (any key also skips the intro)")
    parser.add_argument("--version", action="version", version=__version__)
    return parser.parse_args()


def main() -> int:
    options = arguments()
    computer, mount, words = not options.paths, not options.no_render, Words(options.lang)
    if not (options.text or options.full or options.json) and sys.stdin.isatty() and sys.stdout.isatty():
        from .window import Window
        window = Window(options.paths, computer, mount, options.lang, intro=not options.no_intro, online=not options.offline)
        window.run()
        return window.return_code or (window.review.code() if window.review else 1)
    from rich.console import Console
    from rich.text import Text

    from .review import STYLES, Review, report, safe
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty():
            stream.reconfigure(encoding="utf-8", errors="replace")
    review = Review(options.paths, computer, mount, lambda key, **values: print(safe(words(key, **values)), file=sys.stderr), online=not options.offline)
    try:
        review.run()
        if options.json == "-":
            print(json.dumps(review.as_json(), ensure_ascii=False, indent=1))
        else:
            console = Console(highlight=False, markup=False, emoji=False)
            for line in report(review, words, detail=options.text or options.full, whole=options.full):
                console.print(Text.assemble(*((text, STYLES.get(style, "")) for text, style in line)), soft_wrap=True)
            if options.json:
                with open(options.json, "x", encoding="utf-8", newline="\n") as output:
                    output.write(json.dumps(review.as_json(), ensure_ascii=False, indent=1) + "\n")
    except KeyboardInterrupt:
        review.stop()
        return 1
    except FileExistsError:
        print(words("exists", path=options.json), file=sys.stderr)
        return 1
    except BrokenPipeError:  # The one reading (head, for example) has had enough.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 1
    except (OSError, RuntimeError) as exc:
        print(words("failed", error=safe(exc)), file=sys.stderr)
        return 1
    return review.code()
