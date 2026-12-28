"""Lokale Sphinx-extensie die de licenties van de bouwsoftware mee publiceert (issue #96).

Het thema en de Sphinx-extensies zetten bij elke build eigen scripts, stijlen
en iconen in de site. Die staan niet in deze repo, maar worden wel vanaf de site
verspreid, en hun licenties (MIT, BSD) vragen dat de copyrightregel en de
licentietekst meegaan. ``requirements.txt`` legt geen versies vast; een lijst in
de repo zou dus ongemerkt verouderen. Daarom leest deze extensie de
licentiebestanden uit de geïnstalleerde pakketten zelf, en schrijft ze samen in
``_static/licenties/bouwsoftware.txt``. De pagina ``licentie_en_bronnen.md``
linkt ernaar.

Bibliotheken die wél in de repo staan (CodeMirror, sql.js, MathJax, ...) hebben
hun licentietekst naast zich in ``book/_static``.
"""

from __future__ import annotations

import re
from importlib import metadata
from pathlib import Path

__version__ = "1.0.0"

#: Waar de verzamelde licenties komen, relatief t.o.v. de output.
OUTPUT = Path("_static") / "licenties" / "bouwsoftware.txt"

#: Pakketten die geen Sphinx-extensie zijn, maar wel iets in de site zetten:
#: Jupyter Book zelf en de kleuren van de codeblokken (pygments.css).
EXTRA_PACKAGES = ("jupyter-book", "Pygments", "accessible-pygments")

_LICENSE_FILE = re.compile(r"licen[cs]e|copying|notice", re.IGNORECASE)
_NOT_A_TEXT = {".py", ".pyc", ".json", ".js", ".css"}

_INTRO = """\
Deze site is gebouwd met de software hieronder. Elk pakket houdt zijn eigen
licentie; die van de cursus geldt er niet voor. Dit bestand wordt bij elke
build gemaakt uit de licentiebestanden van de gebruikte pakketten.
"""


def packages(extensions) -> list[str]:
    """De geïnstalleerde pakketten waar de geladen Sphinx-extensies uit komen."""
    by_module = metadata.packages_distributions()
    found = set(EXTRA_PACKAGES)
    for extension in extensions:
        candidates = set(by_module.get(extension.split(".")[0], ()))
        if len(candidates) > 1:  # gedeelde naam, zoals sphinxcontrib.*
            prefix = "/".join(extension.split(".")[:2])
            candidates = {
                name for name in candidates
                if any(str(file).replace("\\", "/").startswith(prefix) for file in metadata.files(name) or ())
            }
        found |= candidates
    return sorted(found, key=str.lower)


def license_texts(name: str) -> list[str]:
    """De inhoud van elk licentiebestand van een pakket, zonder dubbels."""
    texts = []
    for file in metadata.files(name) or ():
        if not _LICENSE_FILE.search(file.name) or file.suffix in _NOT_A_TEXT:
            continue
        text = Path(file.locate()).read_text(encoding="utf-8", errors="replace").strip()
        if text and text not in texts:
            texts.append(text)
    return texts


def _declared_license(name: str) -> str:
    """Voor een pakket zonder licentiebestand: wat het in zijn metadata opgeeft."""
    info = metadata.metadata(name)
    classifiers = [c.split(" :: ")[-1] for c in info.get_all("Classifier") or () if c.startswith("License ::")]
    declared = info.get("License-Expression") or ", ".join(classifiers) or info.get("License") or "onbekend"
    return f"Licentie volgens het pakket: {declared}. Het pakket bevat geen licentietekst."


def _write_licenses(app, exception) -> None:
    if exception is not None or app.builder.format != "html":
        return
    rule = "=" * 78
    parts = [_INTRO]
    for name in packages(app.extensions):
        texts = license_texts(name) or [_declared_license(name)]
        parts.append(f"{rule}\n{name} {metadata.version(name)}\n{rule}\n\n" + "\n\n".join(texts) + "\n")
    target = Path(app.outdir) / OUTPUT
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(parts), encoding="utf-8", newline="\n")


def setup(app):
    app.connect("build-finished", _write_licenses)
    return {
        "version": __version__,
        "parallel_read_safe": True,
        "parallel_write_safe": True,
    }
