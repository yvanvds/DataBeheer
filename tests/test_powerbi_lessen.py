"""Tests voor het Power BI-hoofdstuk en zijn lessen (issue #99).

Hoofdstuk 2 van het Big Data-deel is een overzichtspagina met de lessen als
secties. Die tests bewaken:

- de opbouw: het overzicht linkt naar elke les en elk bestand, en de inhoud die
  nog geen eigen les heeft (rapport en challenges) blijft in het boek staan;
- de bestanden die leerlingen downloaden: ze zijn wat het script
  scripts/generate_powerbi_assets.py maakt, Power BI herkent de datums, en in
  het slordige bestand zitten precies de fouten die les 2.2 rechtzet, met na
  het opkuisen dezelfde omzet als in het propere bestand;
- de lessen: elke fout wordt eerst getoond en dan rechtgezet, met de
  controlegetallen die uit de data komen, en elke schermafbeelding bestaat;
- de gebouwde site, met een leerling die het hoofdstuk doorloopt in Chromium.

    pytest tests/test_powerbi_lessen.py
"""
from __future__ import annotations

import functools
import http.server
import importlib.util
import json
import re
import threading
from pathlib import Path
from zipfile import ZipFile

import pytest
import yaml
from openpyxl import load_workbook

try:
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import expect, sync_playwright
except ImportError:  # pragma: no cover - zonder playwright wordt de e2e-test overgeslagen
    sync_playwright = None

ROOT = Path(__file__).resolve().parents[1]
BOOK = ROOT / "book"
HTML = BOOK / "_build" / "html"
SCRIPT = ROOT / "scripts" / "generate_powerbi_assets.py"
CHAPTER_DIR = BOOK / "chapters" / "BIG_DATA"
EXCEL_DIR = BOOK / "_static" / "excel"
FIGURES = BOOK / "figures"
PROPER = EXCEL_DIR / "webshop_verkopen.xlsx"
SLORDIG = EXCEL_DIR / "webshop_verkopen_slordig.xlsx"
NO_BUILD = "book/_build/html ontbreekt; bouw eerst met `teachbooks build book`"

OVERVIEW = "02_Power_BI"
IMPORT = "02a_Kennismaken_en_importeren"
CLEAN = "02b_Data_juist_zetten"
REPORT = "02c_Rapport_en_challenges"
TITLES = {
    IMPORT: "2.1 Kennismaken en importeren",
    CLEAN: "2.2 Data juist zetten",
    REPORT: "Je eerste rapport en drie challenges",
}
IMAGE = re.compile(r"^ *:::\{image\} (\S+)\n((?: *:\w+:.*\n)*) *:::$", flags=re.MULTILINE)


def load_generator():
    spec = importlib.util.spec_from_file_location("generate_powerbi_assets", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GENERATOR = load_generator()
EXPECTED = GENERATOR.EXPECTED
SLORDIG_EXPECTED = GENERATOR.EXPECTED_SLORDIG


def source(name: str) -> str:
    cells = json.loads((CHAPTER_DIR / f"{name}.ipynb").read_text(encoding="utf-8"))["cells"]
    return "\n\n".join("".join(cell["source"]) for cell in cells)


def section(name: str, heading: str) -> str:
    """De tekst onder één ##-kop, tot aan de volgende."""
    m = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", source(name), flags=re.MULTILINE | re.DOTALL)
    assert m, f"{name}: geen kop '## {heading}'"
    return m.group(1)


@functools.cache
def rows(path: Path, sheet: str) -> list[tuple]:
    return list(load_workbook(path, read_only=True)[sheet].iter_rows(values_only=True))


# --- opbouw -----------------------------------------------------------------


def test_toc_nests_the_lessons_under_the_overview() -> None:
    toc = yaml.safe_load((BOOK / "_toc.yml").read_text(encoding="utf-8"))
    chapters = [chapter for part in toc["parts"] for chapter in part["chapters"]]
    overview = next(c for c in chapters if c["file"] == f"chapters/BIG_DATA/{OVERVIEW}")
    assert [s["file"] for s in overview["sections"]] == [f"chapters/BIG_DATA/{name}" for name in TITLES]
    for name, title in TITLES.items():
        assert source(name).startswith(f"# {title}\n"), f"{name}: titel is niet '{title}'"


def test_overview_is_short_and_links_to_every_lesson_and_file() -> None:
    text = source(OVERVIEW)
    assert len(text.split()) < 600, "het overzicht hoort kort te zijn; uitleg staat in de lessen"
    for name, title in TITLES.items():
        assert f"[{title}]({name}.ipynb)" in text, f"geen link naar {name}"
    for path in (PROPER, SLORDIG):
        assert f"(/_static/excel/{path.name})" in text, f"geen link naar {path.name}"


def test_material_without_its_own_lesson_stays_available() -> None:
    """De lessen 2.3 tot 2.6 (issues #100 tot #102) bestaan nog niet: tot dan
    staat hun stof op één pagina, met haar controlegetallen."""
    text = source(REPORT)
    for phrase in ("De omzet doorheen de tijd", "De populairste producten", "de topklanten", "Titels en opmaak",
                   "### Challenge 1", "### Challenge 2", "### Challenge 3", "Top N", "Voorraadwaarde = ", "slicer",
                   "81.562,05", "26.017,42", "10.629", "612.739,43", "186.320,50", "75.497,00", "393.843,54", "98.334,52"):
        assert phrase in text, f"'{phrase}' verdween uit {REPORT}"
    for number in (1, 2, 3):
        assert f"(../../figures/powerbi_challenge{number}.svg)" in text
    assert PROPER.name in text, "wie zijn rapport kwijt is, moet het bestand terugvinden"


@pytest.mark.parametrize("name", list(TITLES))
def test_menu_names_are_those_of_power_bi(name: str) -> None:
    """Namen die Power BI Desktop (Nederlands) niet gebruikt."""
    wrong = re.findall(r"(?i)gegevensweergave|\*Modellering|Modellering →|Bijschriftwaarden", source(name))
    assert not wrong, f"{name}: {wrong}"


# --- de Excel-bestanden -----------------------------------------------------


def test_files_and_figures_match_the_script(tmp_path, monkeypatch) -> None:
    """Wie het script aanpast en vergeet opnieuw te draaien, ziet het hier. De
    Excel-bestanden vergelijken we op inhoud: de compressie hangt af van de
    zlib-versie."""
    monkeypatch.setattr(GENERATOR, "XLSX_PATH", tmp_path / PROPER.name)
    monkeypatch.setattr(GENERATOR, "SLORDIG_PATH", tmp_path / SLORDIG.name)
    monkeypatch.setattr(GENERATOR, "FIG_DIR", tmp_path)
    GENERATOR.main()  # draait ook de asserts op de controlegetallen
    for path, sheets in ((PROPER, ["Verkopen", "Voorraad"]), (SLORDIG, ["Export"])):
        assert load_workbook(path, read_only=True).sheetnames == sheets
        for sheet in sheets:
            assert rows(tmp_path / path.name, sheet) == rows(path, sheet), f"{path.name}, werkblad {sheet}"
    for number in (1, 2, 3):
        figure = f"powerbi_challenge{number}.svg"
        assert (tmp_path / figure).read_bytes() == (FIGURES / figure).read_bytes(), figure


@pytest.mark.parametrize("path", [PROPER, SLORDIG], ids=lambda p: p.name)
def test_cells_have_no_numeric_type_attribute(path: Path) -> None:
    """Met t="n" op een cel leest Power BI een datum als 44927 (gezien in Power
    BI Desktop 2.161). Excel schrijft dat attribuut zelf ook niet."""
    with ZipFile(path) as archive:
        for name in archive.namelist():
            if name.startswith("xl/worksheets/"):
                assert b' t="n"' not in archive.read(name), f"{path.name}: {name}"


def test_clean_file_has_real_dates_and_numbers() -> None:
    header, *data = rows(PROPER, "Verkopen")
    assert len(header) == 11 and len(data) == SLORDIG_EXPECTED["orderregels"]
    assert {type(r[1]).__name__ for r in data} == {"datetime"}
    assert all(isinstance(r[i], (int, float)) for r in data for i in (0, 2, 3, 8, 9, 10))
    assert round(sum(r[10] for r in data), 2) == EXPECTED["omzet_totaal"]
    # Oefening 1 en 6 van les 2.1: drie regels van bestelling 1001, en 129 in K2.
    assert [r[0] for r in data[:4]] == [1001, 1001, 1001, 1002] and data[0][10] == 129


def test_messy_file_contains_exactly_the_errors_of_the_lesson() -> None:
    title, made_on, empty, header, *data = rows(SLORDIG, "Export")
    assert title[0].startswith("Export webshop") and made_on[0].startswith("Gemaakt op") and not any(empty)
    assert list(header) == GENERATOR.SLORDIGE_KOLOMMEN
    lines = [r for r in data if any(v is not None for v in r)]
    assert len(data) - len(lines) == SLORDIG_EXPECTED["lege_rijen"] == 25
    assert all(re.fullmatch(r"\d\d/\d\d/\d{4}", r[1]) for r in lines), "datums horen tekst te zijn"
    assert all(re.fullmatch(r"\d+\.\d\d", r[i]) for r in lines for i in (9, 10)), "bedragen horen tekst met een punt te zijn"
    assert {r[8] for r in lines if not r[8].isdigit()} == {":"}
    clean_cities = {r[5] for r in rows(PROPER, "Verkopen")[1:]}
    assert {r[5] for r in lines} - clean_cities == {"gent", "Antwerpn"}
    assert lines[20][8] == ":", "rij 21 in Power Query toont de eerste Error (les 2.2, §8)"


def test_cleaning_the_messy_file_gives_the_clean_file_back() -> None:
    lines = [r for r in rows(SLORDIG, "Export")[4:] if any(v is not None for v in r)]
    cities = {"gent": "Gent", "Antwerpn": "Antwerpen"}
    for messy, clean in zip(lines, rows(PROPER, "Verkopen")[1:], strict=True):
        assert messy[0] == clean[0] and messy[1] == f"{clean[1]:%d/%m/%Y}" and messy[2:5] == clean[2:5]
        assert cities.get(messy[5], messy[5]) == clean[5] and messy[6:8] == clean[6:8]
        assert messy[8] in (":", str(clean[8]))
        assert (float(messy[9]), float(messy[10])) == (clean[9], clean[10])


# --- de lessen --------------------------------------------------------------


def test_import_lesson_covers_the_tour_and_the_choice_to_load() -> None:
    text = source(IMPORT)
    assert "Microsoft Store" in text and "niet aan te melden" in text
    for view in ("Tabelweergave", "Modelweergave", "Rapportweergave"):
        m = re.search(rf"^### {view}.*?(?=^##)", text, flags=re.MULTILINE | re.DOTALL)
        assert m and f"powerbi_{view.lower()}.jpg" in m.group(0), f"{view}: geen eigen stuk met schermafbeelding"
    for name in ("Lint", "Filters", "Visualisaties", "Gegevens"):
        assert re.search(rf"^\| \d \| \*\*{name}\*\* \|", text, flags=re.MULTILINE), f"{name} ontbreekt in de legende"
    assert "### Laden of Gegevens transformeren?" in text
    for phrase in ("**6.355**", "**11**", "één orderregel", "1,13M", "1.128.345,39", "10.629", "webshop_rapport.pbix",
                   "**Vernieuwen**", "Bron wijzigen", "2,13M"):
        assert phrase in text, f"'{phrase}' ontbreekt in {IMPORT}"
    stock = rows(PROPER, "Voorraad")
    assert f"{len(stock) - 1} rijen en {len(stock[0])} kolommen" in text


ERRORS = {
    "3. Fout 1: een titel boven de tabel": ["Bovenste rijen verwijderen", "De eerste rij als veldnamen gebruiken"],
    "4. Fout 2: onduidelijke kolomnamen": ["Dubbelklik", "Regelbedrag"],
    "5. Fout 3: een punt in plaats van een komma": ["113M", "Toegepaste stappen", "Waarden vervangen", "Decimaal getal"],
    "6. Fout 4: een datum die tekst is": ["Lijndiagram", "**Datum**"],
    "7. Fout 5: lege rijen": ["(Leeg)", "6.380", "Lege rijen verwijderen", "6.355"],
    "8. Fout 6: een dubbelpunt waar een getal hoort": ["Error", "`null`", "Geheel getal"],
    "9. Fout 7: één stad, twee namen": ["`gent`", "Antwerpn", "220.184,51", "122.088,29"],
}


@pytest.mark.parametrize("heading", list(ERRORS))
def test_every_error_is_seen_then_fixed_then_checked(heading: str) -> None:
    text = section(CLEAN, heading)
    positions = [text.find(marker) for marker in ("**Zien.**", "**Rechtzetten", "> **Controle:**")]
    assert -1 not in positions, f"{heading}: zien, rechtzetten of controle ontbreekt"
    assert positions[0] < positions[1] < text.rfind("**Controle:**"), heading
    for phrase in ERRORS[heading]:
        assert phrase in text, f"{heading}: '{phrase}' ontbreekt"


def test_renaming_gives_the_column_names_of_the_clean_file() -> None:
    table = section(CLEAN, "4. Fout 2: onduidelijke kolomnamen")
    pairs = dict(re.findall(r"\| (\w+) \| (\w+) (?=\|)", table))
    assert [pairs.get(name) for name in GENERATOR.SLORDIGE_KOLOMMEN] == list(rows(PROPER, "Verkopen")[0])


def test_cleaning_lesson_ends_with_checklist_and_control_numbers() -> None:
    text = source(CLEAN)
    assert "**Transform**-stap van ETL" in text
    end = section(CLEAN, "10. Klopt alles nu?")
    assert end.count("- [ ] ") >= 7
    nl = GENERATOR.nl_int
    assert f"| {nl(SLORDIG_EXPECTED['orderregels'])} | **{nl(SLORDIG_EXPECTED['orderregels'])}** |" in end
    omzet = GENERATOR.nl_eur(SLORDIG_EXPECTED["omzet"])
    assert f"| {omzet} | **{omzet}** |" in end
    assert f"| {nl(EXPECTED['stuks_totaal'])} | **{nl(SLORDIG_EXPECTED['stuks_zonder_ontbrekende'])}** |" in end
    missing = EXPECTED["stuks_totaal"] - SLORDIG_EXPECTED["stuks_zonder_ontbrekende"]
    assert f"ontbreken er {missing}" in end and f"de {SLORDIG_EXPECTED['aantal_ontbreekt']} rijen" in end
    for key in ("omzet_antwerpen", "omzet_gent"):
        assert GENERATOR.nl_eur(SLORDIG_EXPECTED[key]).removeprefix("€ ") in text, key


@pytest.mark.parametrize("name", [IMPORT, CLEAN])
def test_screenshots_exist_are_small_and_keep_their_colors_in_dark_mode(name: str) -> None:
    text = source(name)
    images = IMAGE.findall(text)
    assert len(images) == text.count("{image}") and len(images) >= 9
    for target, options in images:
        path = (CHAPTER_DIR / target).resolve()
        assert path.is_file(), target
        assert path.stat().st_size < 200_000, f"{path.name} is te zwaar voor trage laptops"
        assert re.search(r":alt: \S.{20,}", options), f"{target}: geen beschrijving"
        # Zonder deze klasse keert Sphinx-Image-Inverter de kleuren om.
        assert ":class: dark-light" in options, target


def test_every_screenshot_is_used() -> None:
    used = {Path(target).name for name in (IMPORT, CLEAN) for target, _ in IMAGE.findall(source(name))}
    assert {p.name for p in FIGURES.glob("powerbi_*.jpg")} == used


# --- gebouwde site ----------------------------------------------------------


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass


@pytest.fixture(scope="module")
def site_url():
    if not HTML.is_dir():
        pytest.skip(NO_BUILD)
    handler = functools.partial(_QuietHandler, directory=str(HTML))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/"
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture(scope="module")
def page():
    if sync_playwright is None:
        pytest.skip("playwright ontbreekt: pip install -r requirements-dev.txt && playwright install chromium")
    with sync_playwright() as pw:
        try:
            chromium = pw.chromium.launch()
        except PlaywrightError as exc:
            pytest.skip(f"Chromium niet beschikbaar (draai `playwright install chromium`): {exc}")
        yield chromium.new_page(viewport={"width": 1366, "height": 768})
        chromium.close()


def test_e2e_pupil_walks_through_the_chapter(page, site_url) -> None:
    """Van het overzicht met de knop Volgende door alle lessen naar hoofdstuk 3,
    met de lessen genest in de zijbalk en alle afbeeldingen zichtbaar."""
    page.goto(f"{site_url}chapters/BIG_DATA/{OVERVIEW}.html")
    nested = page.locator(".bd-sidebar-primary li.current ul a.reference.internal")
    expect(nested).to_have_text(list(TITLES.values()))
    for title in TITLES.values():
        page.locator("a.right-next").click()
        expect(page.locator("article h1")).to_contain_text(title)
        for image in page.locator("article img").all():
            image.scroll_into_view_if_needed()
            page.wait_for_function("img => img.complete && img.naturalWidth > 0", arg=image.element_handle())
        overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert overflow <= 0, f"{title}: de pagina schuift horizontaal"
    page.locator("a.right-next").click()
    expect(page.locator("article h1")).to_contain_text("Onderzoeksopdracht")


@pytest.mark.parametrize("name, path", [(IMPORT, PROPER), (CLEAN, SLORDIG)])
def test_e2e_pupil_downloads_the_file_of_the_lesson(page, site_url, name: str, path: Path) -> None:
    page.goto(f"{site_url}chapters/BIG_DATA/{name}.html")
    with page.expect_download() as download:
        page.locator("article").get_by_role("link", name=path.name).first.click()
    assert download.value.suggested_filename == path.name
    assert Path(download.value.path()).read_bytes() == path.read_bytes()


def test_e2e_solutions_stay_closed_until_clicked(page, site_url) -> None:
    page.goto(f"{site_url}chapters/BIG_DATA/{IMPORT}.html")
    solution = page.locator("div.admonition.dropdown", has_text="Oplossing oefening 1")
    answer = solution.get_by_text("drie verschillende producten")
    expect(answer).to_be_hidden()
    solution.locator("button").click()
    expect(answer).to_be_visible()
