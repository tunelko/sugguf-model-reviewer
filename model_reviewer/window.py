"""The window: the models on the left, the chosen one on the right, and the activity below."""
from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import pkgutil
import random

from rich.cells import cell_len, set_cell_size
from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.message import Message
from textual.screen import ModalScreen
from textual.theme import Theme
from textual.widgets import Button, DirectoryTree, Input, OptionList, RichLog, Select, Static, Tab, Tabs
from textual.widgets.option_list import Option

from . import NAME, __version__, settings
from .banner import SCENES, Banner, Scene, Status, span
from .frame import Frame, FramedBox, FramedList, FramedLog
from .intro import Intro
from .inventory import Stopped, can_be_chosen, searched
from .review import GUTTER, STYLES, VIEWS, Review, export, safe
from .texts import LANGUAGES, Words

THEME = Theme("reviewer", primary="#a8d6ff", secondary="#526480", accent="#a8d6ff", foreground="#d8dee9", background="#11151d",
              surface="#161c27", panel="#1f2838", success="#92d6a4", warning="#efbb85", error="#ff9b8f", dark=True)


class Row:
    """A model or a folder in its list. A name that does not fit is replaced by `short` and then loses its middle: its end
    tells one version from another."""

    def __init__(self, name: str, state: str, style: str, short: str = ""):
        self.name, self.state, self.style, self.short = name, state, style, short or name

    def __rich_console__(self, console, options):
        name, room = self.name, options.max_width - 4 - cell_len(self.state)
        if cell_len(name) > room:
            name = self.short
        if cell_len(name) > room > 8:
            end = name[-(room // 2):]
            name = set_cell_size(name, room - 1 - cell_len(end)) + "…" + end
        yield Text.assemble(("● ", self.style), set_cell_size(name, room), "  ", (self.state, self.style), no_wrap=True)


def folded(console, text: str, style: str, width: int, column: int = 0) -> str:
    """A long line folded under its own indentation, so that the numbers of a comparison stay in their column. With `column`,
    the one where it starts: that of the values of a card."""
    hang = GUTTER if style in ("add", "del", "same") else len(text) - len(text.lstrip(" "))
    if cell_len(text) <= width or width < hang + 20:
        return text
    return text[:hang] + ("\n" + " " * (column + hang)).join(line.plain for line in Text(text[hang:]).wrap(console, width - hang))


class Progress(Static):
    """What the review is doing and how much of it is done, in one line. It is only there while it works."""
    doing, percent = None, 0

    def show(self, words: Words, doing: tuple[str, dict] | None, percent: int = 0) -> None:
        self.words, self.percent = words, percent
        self.doing = doing
        self.set_class(not doing, "empty")
        self.refresh()

    def render(self) -> Text:
        if not self.doing:
            return Text("")
        key, values = self.doing
        said = set_cell_size(safe(self.words(key, **values)), min(44, max(20, self.size.width // 2)))
        room = max(4, self.size.width - cell_len(said) - 7)
        full = room * self.percent // 100
        return Text.assemble((said + "  ", STYLES["title"]), ("━" * full, "#a8d6ff"), ("━" * (room - full), "#2a3850"), f" {self.percent:>3}%", no_wrap=True)


class ModelTree(DirectoryTree):
    """The folders and, among the files, only those that can be reviewed."""
    ICON_NODE, ICON_NODE_EXPANDED, ICON_FILE = "▸ ", "▾ ", "  "

    def filter_paths(self, paths):
        return [path for path in paths if can_be_chosen(path) or os.path.isdir(path)]


class PathScreen(ModalScreen):
    """Asks for a path: the one to add, with a tree to look for it, or the one to save to."""
    BINDINGS = [Binding("escape", "cancel", show=False)]

    def __init__(self, words: Words, kind: str, accept: str, value: str = "", browse: bool = False):
        super().__init__()
        self.words, self.kind, self.accept, self.value, self.browse = words, kind, accept, value, browse

    def compose(self) -> ComposeResult:
        with FramedBox(id="dialog", classes="browsing" if self.browse else "") as dialog:
            dialog.border_title = self.words(self.kind + "_title")
            yield Static(self.words(self.kind + "_hint"), markup=False)
            if self.browse:
                yield ModelTree(Path.home())
            yield Input(self.value, id="path")
            with Horizontal(id="dialog-buttons"):
                yield Button(self.words(self.accept), id="accept", variant="primary")
                yield Button(self.words("cancel") + " (Esc)", id="cancel")

    def on_mount(self) -> None:
        self.query_one("#path").focus()

    @on(DirectoryTree.FileSelected)
    @on(DirectoryTree.DirectorySelected)
    def chosen(self, event) -> None:
        self.query_one("#path", Input).value = str(event.path)

    @on(Input.Submitted)
    @on(Button.Pressed, "#accept")
    def accepted(self) -> None:
        if value := self.query_one("#path", Input).value.strip().strip("\"'"):
            self.dismiss(value)

    @on(Button.Pressed, "#cancel")
    def action_cancel(self) -> None:
        self.dismiss(None)


class FoldersScreen(ModalScreen):
    """Where it looks for models, and how many there are in each place. It returns what to add or to remove."""
    BINDINGS = [Binding("escape", "close", show=False), Binding("a", "add", show=False), Binding("delete", "remove", show=False)]

    def __init__(self, words: Words, places: list[tuple[str, Path, bool]], models: list[dict]):
        super().__init__()
        self.words, self.own, self.groups, self.absent = words, settings.folders(), {}, []
        for place, folder, asked in places:
            count, there = sum(model["root"] == str(folder) for model in models), folder.exists()
            if not asked and not there:
                self.absent.append(place)
                continue
            group = "usual" if not asked else "yours" if str(folder) in self.own else "now"
            state = words("gone") if not there else words("count_none" if not count else "count_one" if count == 1 else "count", count=count)
            row = Row(safe(": ".join(filter(None, (place, str(folder))))), state, STYLES["official" if count else "dim" if there else "bad"])
            self.groups.setdefault(group, {})[str(folder)] = row
        self.absent = [place for place in dict.fromkeys(self.absent) if not any(place == other and folder.exists() for other, folder, _ in places)]

    def compose(self) -> ComposeResult:
        with FramedBox(id="dialog") as dialog:
            dialog.border_title = self.words("folders_title")
            yield Static(self.words("folders_hint"), markup=False)
            yield OptionList(*(option for group in ("yours", "now", "usual") if group in self.groups for option in (
                Option(self.words("folders_" + group), disabled=True), *(Option(row, id=str(number) + group) for number, row in enumerate(self.groups[group].values())))),
                id="places", markup=False)
            if self.absent:
                yield Static(self.words("folders_absent", names=", ".join(self.absent)), id="absent", markup=False)
            with Horizontal(id="dialog-buttons"):
                yield Button(self.words("add") + "… (A)", id="add", variant="primary")
                yield Button(self.words("remove"), id="remove", disabled=True)
                yield Button(self.words("close") + " (Esc)", id="close")

    def on_mount(self) -> None:
        self.query_one("#places").focus()

    def chosen(self) -> str | None:
        """What is highlighted, if it can be removed."""
        option = self.query_one("#places", OptionList).highlighted_option
        return list(self.groups["yours"])[int(option.id[:-5])] if option and option.id and option.id.endswith("yours") else None

    @on(OptionList.OptionHighlighted)
    def moved(self) -> None:
        self.query_one("#remove", Button).disabled = not self.chosen()

    @on(Button.Pressed, "#add")
    def action_add(self) -> None:
        self.app.push_screen(PathScreen(self.words, "adding", "add", browse=True), lambda path: self.dismiss(("add", path)) if path else None)

    @on(Button.Pressed, "#remove")
    def action_remove(self) -> None:
        if path := self.chosen():
            self.dismiss(("remove", path))

    @on(Button.Pressed, "#close")
    def action_close(self) -> None:
        self.dismiss(None)


class Window(App):
    CSS = pkgutil.get_data("model_reviewer", "window.tcss").decode()  # It works from inside the .pyz in every version of Python.
    WIDE = 116  # From here on the four tabs fit beside the list.
    HORIZONTAL_BREAKPOINTS = [(0, "-narrow"), (WIDE, "-wide")]
    VERTICAL_BREAKPOINTS = [(0, "-short"), (36, "-tall")]
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [Binding("r", "scan", show=False), Binding("f", "folders", show=False), Binding("e", "export", show=False),
                Binding("q", "leave", show=False), Binding("ctrl+q", "leave", show=False, priority=True)]
    NAV = {"scan": "R", "folders": "F", "export": "E", "leave": "Q"}

    class Said(Message):
        """Something that has happened, as a key of texts.py with its values."""
        def __init__(self, key: str, values: dict):
            super().__init__()
            self.key, self.values = key, values

    class Doing(Message):
        """How far the review is."""

        def __init__(self, key: str, percent: int, values: dict):
            super().__init__()
            self.key, self.percent, self.values = key, percent, values

    class Reviewed(Message):
        """The end of a review. Without a review, it failed: the reason has already been said."""
        def __init__(self, review: Review | None):
            super().__init__()
            self.review = review

    def __init__(self, paths: list[str], computer: bool, mount: bool, language: str, scene: Scene | None = None, intro: bool = False, online: bool = True):
        super().__init__()
        self.paths, self.computer, self.tested, self.words = paths, computer, mount, Words(language)
        self.review, self.current, self.opened, self.events = None, None, None, []
        self.online = online
        self.scene, self.intro, self.lit = scene or random.choice(SCENES), intro, None
        self.register_theme(THEME)
        self.theme = THEME.name

    # --- Layout -------------------------------------------------------------------------------------------------------
    def compose(self) -> ComposeResult:
        with Horizontal(id="top"):
            yield Banner(self.scene, id="banner")
            yield Static(id="title", markup=False)
            yield Select([(name, code) for code, name in LANGUAGES.items()], value=self.words.language, allow_blank=False,
                         compact=True, id="language")
        with Horizontal(id="panes"):
            yield FramedList(id="models", markup=False)
            with FramedBox(id="details"):
                yield Static(id="name", markup=False)
                yield Tabs(*(Tab("", id=name) for name in VIEWS), id="views")
                yield Static(id="hint", markup=False)
                with VerticalScroll(id="content"):
                    yield Static(id="text", markup=False)
        yield FramedLog(id="activity", max_lines=200, min_width=20, wrap=True)
        yield Progress(id="progress", classes="empty")
        with Horizontal(id="nav"):
            for action in self.NAV:
                yield Button(id=action)

    def on_mount(self) -> None:
        self.label()
        self.query_one("#models").focus()
        self.action_scan()
        if self.intro and self.animation_level != "none" and self.size.width >= 80 and self.size.height >= 20:
            lines = [f"{NAME} {__version__}", *self.words("boot").split("\n")]
            self.push_screen(Intro(self.scene, lines, self.words("scene_" + self.scene.key), self.banner_place), self.seen)

    def seen(self, _answer) -> None:
        """After the intro. The worm came out and the first sparkle was given below it, so they do it again."""
        self.query_one(Banner).hatch()
        self.query_one("#models").focus()
        self.lit = None
        self.call_after_refresh(lambda: self.light(self.focused))

    def light(self, widget) -> None:
        """The frame that has got the focus sparkles, but not when it moves inside the same one."""
        frame = next((row for row in widget.ancestors_with_self if isinstance(row, Frame)), None) if widget else None
        if frame is not self.lit:
            self.lit = frame
            if frame:
                frame.sparkle()

    def on_descendant_focus(self, event) -> None:
        self.light(event.widget)

    def banner_place(self, wide: int, high: int) -> tuple[int, int] | None:
        """The columns of the banner, which are those of the list below it, and its row. None if there is no room for it."""
        room = min(64, wide - 4 - 70, (wide - 4) * 2 // 5)  # As window.tcss shares them out.
        return None if wide < self.WIDE or room < 2 * span()[0] or high < 30 else (room, int(high >= self.VERTICAL_BREAKPOINTS[1][0]))

    def label(self) -> None:
        """Every fixed text, in the current language. The only place that sets them."""
        words = self.words
        self.title = f"{NAME}: {words('about')}"
        self.query_one("#title", Static).update(self.title)
        self.query_one(Banner).line = words("scene_" + self.scene.key)
        self.query_one(Banner).refresh()
        for action, key in self.NAV.items():
            button = self.query_one("#" + action, Button)
            button.label = f"{words('exit' if action == 'leave' else action)} ({key})"
            button.refresh(layout=True)
        for name in VIEWS:
            self.query_one("#" + name, Tab).label = words("tab_" + name)
        self.query_one("#details").border_title = words("details")
        self.query_one("#activity").border_title = words("activity")
        progress = self.query_one(Progress)
        progress.show(words, progress.doing, progress.percent)
        log = self.query_one("#activity", RichLog)
        log.clear()
        for event in self.events:
            log.write(self.told(*event))
        self.list_models()

    def told(self, moment: str, key: str, values: dict) -> Text:
        text = values["review"].summary(self.words) if key == "summary" else self.words(key, **values)
        return Text.assemble((moment + "  ", STYLES["dim"]), safe(text))

    # --- Models -------------------------------------------------------------------------------------------------------
    def chosen(self) -> dict | None:
        index = self.query_one("#models", OptionList).highlighted
        return self.review.models[index] if self.review and index is not None and index < len(self.review.models) else None

    def list_models(self, index: int | None = None) -> None:
        """Draws the list again, on the given model or on the one it was on."""
        models, rows = self.query_one("#models", OptionList), self.review.models if self.review else []
        index = models.highlighted if index is None else index
        models.border_title = self.words("models") + (f" ({len(rows)})" if self.review else "")
        with self.prevent(OptionList.OptionHighlighted):
            models.set_options([Row(name, self.words(row["state"]), STYLES[row["state"]], name.rsplit("/", 1)[-1].replace("-GGUF:", ":"))
                                for row in rows for name in [safe(row["name"])]])  # The full name is in the details.
            models.highlighted = min(index or 0, len(rows) - 1) if rows else None
        self.show_model()

    def show_model(self) -> None:
        model, words = self.chosen(), self.words
        view = self.query_one("#views", Tabs).active or next(iter(VIEWS))
        if model:
            name = Text.assemble(safe(model["name"]) + "  ", (words(model["state"]), STYLES[model["state"]]))
            rows = VIEWS[view](self.review, model, words)
        else:
            name = Text("" if self.current else words("nothing" if self.review else "choose"))
            rows = []
        self.query_one("#name", Static).update(name)
        self.query_one("#views").set_class(not model, "empty")
        self.query_one("#hint", Static).update("" if view == "card" else words("hint_" + view))
        self.query_one("#hint").set_class(not model or view == "card" or model["state"] == "internal", "empty")
        width = self.query_one("#content").scrollable_content_region.width
        self.query_one("#text", Static).update(Text("\n").join(
            Text.assemble((line.label, STYLES["title"]), (folded(self.console, line.text, line.style, width - len(line.label), len(line.label)), STYLES.get(line.style, "")))
            for line in rows))
        self.query_one("#content").scroll_home(animate=False)

    def get_loading_widget(self) -> Status:
        return Status([saying for key in ("busy", "busy_" + self.scene.key) for saying in self.words(key).split("\n")], self.scene)

    def on_resize(self, event) -> None:
        place = self.banner_place(*event.size)
        self.screen_stack[0].set_class(place is not None, "with-banner")
        if place:
            self.screen_stack[0].query_one(Banner).fit(place[0])
        self.call_after_refresh(self.show_model)  # The text is folded to the width it has.

    @on(OptionList.OptionHighlighted, "#models")
    @on(Tabs.TabActivated, "#views")
    def changed(self) -> None:
        self.show_model()

    @on(OptionList.OptionSelected, "#models")
    def entered(self) -> None:
        self.query_one("#content").focus()  # Enter on a model: the arrows now move its text.

    @on(Select.Changed, "#language")
    def translated(self, event: Select.Changed) -> None:
        if event.value != self.words.language:
            self.words = Words(event.value)
            self.label()

    # --- Reviews ------------------------------------------------------------------------------------------------------
    def say(self, key: str, **values) -> None:
        self.post_message(self.Said(key, values))  # Also from the thread of the review.

    @on(Said)
    def said(self, event: Said) -> None:
        self.events = [*self.events[-199:], (f"{datetime.now():%H:%M:%S}", event.key, event.values)]
        self.query_one("#activity", RichLog).write(self.told(*self.events[-1]))

    @on(Doing)
    def doing(self, event: Doing) -> None:
        if self.current:
            self.query_one(Progress).show(self.words, (event.key, event.values), event.percent)

    def busy(self, busy: bool) -> None:
        if not busy:
            self.query_one(Progress).show(self.words, None)
        self.query_one("#models").loading = busy
        self.query_one(Banner).work(busy)
        for action in ("scan", "folders", "export"):
            self.query_one("#" + action, Button).disabled = busy or (action == "export" and not (self.review and self.review.models))

    def action_scan(self) -> None:
        if not self.current:
            self.current = Review(self.paths, self.computer, self.tested, self.say, self.online,
                                  lambda key, percent, **values: self.post_message(self.Doing(key, percent, values)))
            self.busy(True)
            self.work_on(self.current)

    @work(thread=True)
    def work_on(self, review: Review) -> None:
        try:
            review.run()
        except Stopped:
            return
        except Exception as exc:  # Somebody else's files can fail in any way: it is said, and the last result stays.
            self.say("failed", error=str(exc) or type(exc).__name__)
            review = None
        self.post_message(self.Reviewed(review))

    @on(Reviewed)
    def reviewed(self, event: Reviewed) -> None:
        before, self.current = self.chosen(), None
        if event.review:
            self.review = event.review
            if self.review.models:
                self.say("summary", review=self.review)

            def same(model: dict) -> bool:
                if self.opened:
                    return model["root"] == self.opened
                return bool(before) and (model["name"], model["place"], model["path"]) == (before["name"], before["place"], before["path"])

            self.list_models(next((index for index, model in enumerate(self.review.models) if same(model)), 0))
        self.opened = None
        self.busy(False)
        if self.screen is self.screen_stack[0]:
            self.query_one("#models").focus()

    # --- Folders, export and leave ------------------------------------------------------------------------------------
    def action_folders(self) -> None:
        def chosen(answer: tuple[str, str] | None) -> None:
            if not answer:
                return
            order, path = answer[0], str(Path(answer[1]).expanduser().absolute())
            own = [row for row in settings.folders() if row != path]
            if order == "add" and not os.path.exists(path):
                return self.say("missing", path=path)
            try:
                settings.save([*own, path] if order == "add" else own)
            except OSError as exc:
                return self.say("cannot_write", error=exc.strerror or type(exc).__name__)
            self.paths = [row for row in self.paths if row != path]
            if order == "add":
                self.opened = path
                if not self.computer:  # It was opened to review only some paths, and this is now one of them.
                    self.paths.append(path)
            self.say("added" if order == "add" else "removed", path=path)
            self.action_scan()

        if not self.current:
            self.push_screen(FoldersScreen(self.words, searched(self.paths, self.computer), self.review.models if self.review else []), chosen)

    def action_export(self) -> None:
        def chosen(path: str | None) -> None:
            if path:
                try:
                    self.say("exported", path=str(export(self.review, self.words, path)))
                except FileExistsError:
                    self.say("exists", path=path)
                except OSError as exc:
                    self.say("cannot_write", error=exc.strerror or type(exc).__name__)

        if not self.current and self.review and self.review.models:
            self.push_screen(PathScreen(self.words, "export", "save", str(Path.cwd() / f"{NAME.lower()}-{datetime.now():%Y%m%d-%H%M%S}.json")), chosen)

    def action_leave(self) -> None:
        if self.current:
            self.current.stop()
        self.exit()

    @on(Button.Pressed, "#nav Button")
    async def pressed(self, event: Button.Pressed) -> None:
        await self.run_action(event.button.id)
