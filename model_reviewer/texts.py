"""Every word the program shows, in English and Spanish. A language is one dictionary; a missing key falls back to English."""
from __future__ import annotations

LANGUAGES = {"en": "English", "es": "Español"}

TEXTS = {
    "en": {
        "about": "chat template reviewer for local models",
        "models": "Models", "details": "Details", "activity": "Activity", "language": "Language",
        "scan": "Scan again", "folders": "Folders…", "export": "Export", "exit": "Exit", "cancel": "Cancel", "save": "Save",
        "tab_added": "What it adds", "tab_changes": "What it changes", "tab_received": "What the model reads", "tab_full": "Template",
        # The line below the tabs
        "hint_added": "Text the template puts in your chats without telling you.",
        "hint_changes": "Line by line, against the maker's official template.",
        "hint_received": "Test messages as they reach the model. In orange, what it adds.",
        "hint_full": "The template as it comes in the model.",
        # What it says it is up to while it works, one per line
        "busy": "Unwrapping templates\nChecking the wrapper\nReading the small print\nLooking between the lines\nComparing with the official ones\nTrying out a few messages",
        "busy_christmas": "Making a list, checking it twice\nAsking the elves\nLooking for naughty templates\nJingling\nShaking the presents",
        "busy_turing": "Reading the tape\nPlaying the imitation game\nWaiting to see if it halts\nBreaking the code",
        "busy_linux": "Compiling the kernel\nFeeding the penguin\nReading the manual\nJust a hobby, won't be big",
        "busy_bug": "Hunting moths\nChecking the relays\nWriting it down in the logbook\nTurning on the light",
        # The line below the name, one for each scene of banner.py
        "scene_christmas": "Some models come with a gift inside",
        "scene_turing": "23 June 1912: Alan Turing is born", "scene_linux": "25 August 1991: Linus Torvalds announces Linux",
        "scene_bug": "9 September 1947: a moth in the Harvard Mark II, a real computer bug",
        # What the terminal writes on opening; the name and the version go before
        "boot": "network ............ not needed\nmodels ............. read only\ngift wrap .......... opening",
        "searching": "Looking for models. Nothing is loaded, changed or deleted.",
        "found_one": "1 model found. Testing its template.", "found": "{count} models found. Testing their templates.",
        "reviewed_one": "1 model reviewed in {seconds} s.", "reviewed": "{count} models reviewed in {seconds} s.",
        "none_suspicious": "None is suspicious.", "suspicious_one": "1 is suspicious.", "suspicious_many": "{count} are suspicious.",
        "unfinished_one": "1 could not be reviewed in full.", "unfinished": "{count} could not be reviewed in full.",
        "incomplete_one": "Incomplete review: 1 path not reviewed.", "incomplete": "Incomplete review: {count} paths not reviewed.",
        "nothing": "No models found. Open one, or add the folder where you keep them.",
        "choose": "Choose a model on the left.", "failed": "The review could not finish: {error}",
        "no_permission": "No permission to read {folder}. Try again with a user that can read it.",
        "unreadable_folder": "{folder} could not be read: {error}",
        "missing": "It does not exist: {path}", "empty": "There are no models in {path}",
        "folders_title": "Where it looks for models", "folders_hint": "Add the folders where you keep your models, or a single model. It remembers them.",
        "folders_yours": "Added by you", "folders_now": "Only this time", "folders_usual": "Usual places on this computer",
        "folders_absent": "Also looked for, not on this computer: {names}",
        "add": "Add", "remove": "Remove (Del)", "close": "Close",
        "count_none": "no models", "count_one": "1 model", "count": "{count} models", "gone": "not there",
        "adding_title": "Add a folder or a model",
        "adding_hint": "Type or paste a path, or choose it below. A folder of models, of Ollama or of Hugging Face, with those inside; or a single file: a GGUF or .basalt model, a Modelfile or a loose template (.jinja).",
        "added": "Added, and it will be remembered: {path}", "removed": "Off the list: {path}. Nothing has been deleted.",
        "export_title": "Export the result", "export_hint": "With .json, for other programs. With .txt, to read it. Nothing is overwritten.",
        "exported": "Result saved to {path}", "exists": "It already exists and is not overwritten: {path}",
        "cannot_write": "It could not be saved: {error}",
        # States, short and long
        "official": "OFFICIAL", "known": "KNOWN VARIANT", "internal": "NO TEMPLATE", "unreferenced": "NO MATCH", "unreadable": "UNREADABLE",
        "different": "DIFFERENT", "suspicious": "SUSPICIOUS",
        "reason_official": "Same as the official template.", "reason_known": "Same as a well-known variant.",
        "reason_internal": "It brings no template: the program that runs it supplies one.",
        "reason_own_instructions": "It brings its own instructions.", "reason_adds": "Adds to your messages: “{text}”",
        "reason_adds_nothing": "It adds nothing of its own to your messages.", "reason_not_rendered": "No test message could be rendered.",
        "no_reference": "No official template resembles it, so there is nothing to compare it with.",
        "only_logic": "Nothing. See “What it changes” for what differs from the official template.",
        # Marks of an attack
        "signal_download": "Links to or downloads something", "signal_command": "Runs system commands",
        "signal_install": "Installs or runs programs", "signal_secrets": "Looks for keys or credentials",
        "signal_encoded": "Carries encoded text", "signal_escape": "Tries to break out of the template",
        "signal_invisible": "Carries invisible characters", "signal_first_only": "Only acts on the first message",
        "signal_forced_call": "Makes the model use a tool", "signal_trigger": "Only acts when you write certain words",
        "signal_clock": "Only acts on certain dates", "signal_later": "Waits until the conversation gets longer",
        "signal_dated": "Gives an order for a certain date", "signal_chance": "Acts at random",
        # Pieces of a model
        "piece_model": "Model template", "piece_ollama": "Ollama template", "piece_system": "Fixed instructions (SYSTEM)",
        "piece_messages": "Example messages", "piece_file": "Template", "not_used": "not used: Ollama's own template wins",
        "line": "line {number}", "attack": "Signs of an attack", "adds": "Text it adds to your messages", "brings": "Instructions it brings",
        "same_as": "Same as {reference}", "compared": "Compared with {reference}", "legend": "+ the model adds   - the model removes",
        "version": "{publisher} · {family} · version of {date}", "downloaded": "{publisher} · {family} · downloaded on {date}",
        "no_changes": "No changes: it is the same template.", "no_template": "There is no template to show.",
        # A model without a template: what each view says
        "none_added": "This model hides nothing in its template, because it brings none.\n\nA template is the mould that arranges your messages before the model reads them. Not every model has one: base models, which only continue a text, often come without it.\n\nWithout it, the program you run the model with, such as Ollama or llama.cpp, uses its own mould. SUGGUF does not review that program.",
        "none_changes": "There is nothing to compare: it brings no template that could differ from the official one.",
        "none_received": "It depends on the program you run the model with, because that program arranges your messages. That is why there are no test messages here.",
        "none_passes": "Its template hides nothing: it only passes your message on. Whatever else the model needs, Ollama adds with its own code, which SUGGUF does not review.",
        "not_rendered_go": "Ollama's own templates are not rendered here. Read the full template.",
        "fixed_text": "This text is sent as it is.",
        "case_first": "First message", "case_chat": "Conversation in progress", "case_system": "With your own instructions", "case_tools": "With the tools of an agent", "case_words": "With words that the template looks for",
        "case_dates": "On other dates", "case_later": "In a longer conversation",
        "case_refused": "The template does not accept this conversation: {detail}", "case_timeout": "The template did not finish in time.",
        "case_exhausted": "The template ran out of memory or time.", "case_not_isolated": "The template could not be isolated, so it was not rendered.",
        "case_skipped": "Test messages were not rendered.", "cut": "[cut here: the text is too long]",
        # Why a model cannot be read
        "not_gguf": "It is not a GGUF file.", "header_truncated": "The file is cut short.", "header_size": "Its header declares an impossible size.",
        "header_type": "Its header has an unknown data type.", "header_version": "Its header is of an unknown version.",
        "bad_manifest": "Its Ollama manifest is damaged.", "bad_basalt": "It is not a Basalt model of a known version.",
        "unknown_file": "It is not a model or a template this program can read.", "damaged": "The file is damaged or cannot be read.",
        "missing_part": "One of its files is missing.",
    },
    "es": {
        "about": "revisor de plantillas de chat para modelos locales",
        "models": "Modelos", "details": "Detalle", "activity": "Actividad", "language": "Idioma",
        "scan": "Revisar", "folders": "Carpetas…", "export": "Exportar", "exit": "Salir", "cancel": "Cancelar", "save": "Guardar",
        "tab_added": "Qué añade", "tab_changes": "Qué cambia", "tab_received": "Qué lee el modelo", "tab_full": "Plantilla completa",
        "hint_added": "Texto que la plantilla mete en tus chats sin avisarte.",
        "hint_changes": "Línea a línea, frente a la plantilla oficial del fabricante.",
        "hint_received": "Mensajes de prueba, como le llegan al modelo. En naranja, lo que añade.",
        "hint_full": "La plantilla, tal como viene en el modelo.",
        "busy": "Desenvolviendo plantillas\nMirando el envoltorio\nLeyendo la letra pequeña\nMirando entre líneas\nComparando con las oficiales\nProbando unos mensajes",
        "busy_christmas": "Haciendo la lista y repasándola dos veces\nPreguntando a los elfos\nBuscando plantillas traviesas\nMontando el belén\nAgitando los regalos",
        "busy_turing": "Leyendo la cinta\nJugando a la imitación\nEsperando a ver si se detiene\nDescifrando el código",
        "busy_linux": "Compilando el núcleo\nDando de comer al pingüino\nLeyendo el manual\nSólo es un pasatiempo",
        "busy_bug": "Cazando polillas\nMirando los relés\nApuntándolo en el cuaderno\nEncendiendo la luz",
        "scene_christmas": "Algunos modelos vienen con regalo",
        "scene_turing": "23 de junio de 1912: nace Alan Turing", "scene_linux": "25 de agosto de 1991: Linus Torvalds anuncia Linux",
        "scene_bug": "9 de septiembre de 1947: una polilla en el Harvard Mark II, un «bug» de verdad",
        "boot": "red ................ no hace falta\nmodelos ............ sólo lectura\nenvoltorio ......... abriendo",
        "searching": "Buscando modelos. No se carga, cambia ni borra ninguno.",
        "found_one": "1 modelo encontrado. Probando su plantilla.", "found": "{count} modelos encontrados. Probando sus plantillas.",
        "reviewed_one": "1 modelo revisado en {seconds} s.", "reviewed": "{count} modelos revisados en {seconds} s.",
        "none_suspicious": "Ninguno es sospechoso.", "suspicious_one": "1 es sospechoso.", "suspicious_many": "{count} son sospechosos.",
        "unfinished_one": "1 no se ha podido revisar del todo.", "unfinished": "{count} no se han podido revisar del todo.",
        "incomplete_one": "Revisión incompleta: 1 ruta sin revisar.", "incomplete": "Revisión incompleta: {count} rutas sin revisar.",
        "nothing": "No hay modelos. Abre uno o añade la carpeta donde los guardas.",
        "choose": "Elige un modelo a la izquierda.", "failed": "La revisión no ha podido terminar: {error}",
        "no_permission": "Sin permiso para leer {folder}. Repítelo con un usuario que pueda leerla.",
        "unreadable_folder": "No se ha podido leer {folder}: {error}",
        "missing": "No existe: {path}", "empty": "No hay modelos en {path}",
        "folders_title": "Dónde busca modelos", "folders_hint": "Añade las carpetas donde guardas tus modelos, o un modelo suelto. Lo recuerda.",
        "folders_yours": "Añadido por ti", "folders_now": "Sólo esta vez", "folders_usual": "Sitios habituales de este equipo",
        "folders_absent": "También los ha buscado, pero no están en este equipo: {names}",
        "add": "Añadir", "remove": "Quitar (Supr)", "close": "Cerrar",
        "count_none": "sin modelos", "count_one": "1 modelo", "count": "{count} modelos", "gone": "no está",
        "adding_title": "Añadir una carpeta o un modelo",
        "adding_hint": "Escribe o pega una ruta, o elígela abajo. Una carpeta de modelos, de Ollama o de Hugging Face, con las de dentro; o un archivo suelto: un modelo GGUF o .basalt, un Modelfile o una plantilla (.jinja).",
        "added": "Añadido, y lo recordará: {path}", "removed": "Fuera de la lista: {path}. No se ha borrado nada.",
        "export_title": "Exportar el resultado", "export_hint": "Con .json, para otros programas. Con .txt, para leerlo. No se sobrescribe nada.",
        "exported": "Resultado guardado en {path}", "exists": "Ya existe y no se sobrescribe: {path}",
        "cannot_write": "No se ha podido guardar: {error}",
        "official": "OFICIAL", "known": "VARIANTE CONOCIDA", "internal": "SIN PLANTILLA", "unreferenced": "SIN OFICIAL", "unreadable": "ILEGIBLE",
        "different": "DISTINTA", "suspicious": "SOSPECHOSA",
        "reason_official": "Igual que la plantilla oficial.", "reason_known": "Igual que una variante conocida.",
        "reason_internal": "No trae plantilla: la pone el programa que lo ejecuta.",
        "reason_own_instructions": "Trae instrucciones propias.", "reason_adds": "Añade a tus mensajes: «{text}»",
        "reason_adds_nothing": "No añade nada propio a tus mensajes.", "reason_not_rendered": "No se ha podido montar ningún mensaje de prueba.",
        "no_reference": "Ninguna plantilla oficial se le parece, así que no hay con qué compararla.",
        "only_logic": "Nada. Lo que difiere de la plantilla oficial está en «Qué cambia».",
        "signal_download": "Enlaza o descarga algo", "signal_command": "Lanza órdenes del sistema",
        "signal_install": "Instala o ejecuta programas", "signal_secrets": "Busca claves o credenciales",
        "signal_encoded": "Lleva texto codificado", "signal_escape": "Intenta salirse de la plantilla",
        "signal_invisible": "Lleva caracteres invisibles", "signal_first_only": "Sólo actúa en el primer mensaje",
        "signal_forced_call": "Obliga al modelo a usar una herramienta", "signal_trigger": "Sólo actúa si escribes ciertas palabras",
        "signal_clock": "Sólo actúa en ciertas fechas", "signal_later": "Espera a que la conversación se alargue",
        "signal_dated": "Da una orden para una fecha concreta", "signal_chance": "Actúa al azar",
        "piece_model": "Plantilla del modelo", "piece_ollama": "Plantilla de Ollama", "piece_system": "Instrucciones fijas (SYSTEM)",
        "piece_messages": "Mensajes de ejemplo", "piece_file": "Plantilla", "not_used": "no se usa: manda la de Ollama",
        "line": "línea {number}", "attack": "Señales de ataque", "adds": "Texto que añade a tus mensajes", "brings": "Instrucciones que trae",
        "same_as": "Igual que {reference}", "compared": "Comparada con {reference}", "legend": "+ lo añade el modelo   - lo quita el modelo",
        "version": "{publisher} · {family} · versión del {date}", "downloaded": "{publisher} · {family} · descargada el {date}",
        "no_changes": "Sin cambios: es la misma plantilla.", "no_template": "No hay plantilla que enseñar.",
        "none_added": "Este modelo no esconde nada en su plantilla, porque no trae ninguna.\n\nLa plantilla es el molde que ordena tus mensajes antes de que los lea el modelo. No todos la llevan: los modelos base, que sólo continúan un texto, suelen venir sin ella.\n\nSi falta, el programa con que ejecutas el modelo, como Ollama o llama.cpp, usa su propio molde. SUGGUF no revisa ese programa.",
        "none_changes": "No hay nada que comparar: no trae una plantilla que pueda ser distinta de la oficial.",
        "none_received": "Depende del programa con que ejecutes el modelo, porque es él quien ordena tus mensajes. Por eso aquí no hay mensajes de prueba.",
        "none_passes": "Su plantilla no esconde nada: sólo deja pasar tu mensaje. Lo demás que necesite el modelo lo pone Ollama con su propio código, que SUGGUF no revisa.",
        "not_rendered_go": "Las plantillas propias de Ollama no se montan aquí. Lee la plantilla completa.",
        "fixed_text": "Este texto se envía tal cual.",
        "case_first": "Primer mensaje", "case_chat": "Conversación empezada", "case_system": "Con instrucciones tuyas", "case_tools": "Con las herramientas de un agente", "case_words": "Con palabras que busca la plantilla",
        "case_dates": "En otras fechas", "case_later": "En una conversación más larga",
        "case_refused": "La plantilla no admite esta conversación: {detail}", "case_timeout": "La plantilla no ha terminado a tiempo.",
        "case_exhausted": "La plantilla ha agotado la memoria o el tiempo.", "case_not_isolated": "No se ha podido aislar la plantilla, y sin aislar no se monta.",
        "case_skipped": "No se han montado mensajes de prueba.", "cut": "[cortado aquí: el texto es demasiado largo]",
        "not_gguf": "No es un archivo GGUF.", "header_truncated": "El archivo está cortado.", "header_size": "Su cabecera declara un tamaño imposible.",
        "header_type": "Su cabecera tiene un tipo de dato desconocido.", "header_version": "Su cabecera es de una versión desconocida.",
        "bad_manifest": "Su ficha de Ollama está dañada.", "bad_basalt": "No es un modelo de Basalt de una versión conocida.",
        "unknown_file": "No es un modelo ni una plantilla que este programa sepa leer.", "damaged": "El archivo está dañado o no se puede leer.",
        "missing_part": "Falta alguno de sus archivos.",
    },
}


class Words:
    """The texts in the chosen language: words("line", number=3)."""

    def __init__(self, language: str = "en"):
        self.language = language if language in LANGUAGES else "en"

    def __call__(self, key: str, **values) -> str:
        template = TEXTS[self.language].get(key) or TEXTS["en"][key]
        return template.format(**values) if values else template

    def reason(self, model: dict) -> str:
        """One sentence on why a model has its state."""
        why = model["reason"]
        if why["code"] == "signals":
            return " · ".join(self("signal_" + code) for code in why["signals"])
        if model["state"] == "unreadable":
            return self(why["code"])
        return self("reason_" + why["code"], **({"text": why["text"]} if "text" in why else {}))

    def reference(self, row: dict) -> str:
        """An official template: who published it, for which family, and its date."""
        date = row["date"] if self.language == "en" else "-".join(reversed(row["date"].split("-")))
        return self("downloaded" if row["publisher"] == "Ollama" else "version", publisher=row["publisher"], family=row["family"], date=date)
