# Databeheer

Cursus informatica voor 5BW (Bedrijfswetenschappen, derde graad) over relationele
databanken en data-analyse, door yvan vander sanden. De cursus heeft drie delen:

1. **Databases bevragen met SQL**: gegevens opvragen met SQL, rechtstreeks in de
   browser, op een webshopcasus en de AdventureWorks-database.
2. **Big data**: Eurostat-datasets analyseren en visualiseren met Power BI, in
   onderzoeksopdrachten en met kritisch gebruik van AI.
3. **Databases ontwerpen met ERD's**: normalisatie, constraints, foreign keys en
   ERD-schema's; de leerlingen ontwerpen en bouwen zelf een databank.

Het boek staat op **https://yvanvds.github.io/DataBeheer/main/**. De cursus steunt
op het [leerplan Informaticawetenschappen](https://pro.katholiekonderwijs.vlaanderen/iii-inf'-d)
van Katholiek Onderwijs Vlaanderen (D/2024/13.758/202).

## Zelf bouwen en testen

Het boek staat in `book/`: de inhoudstafel in `book/_toc.yml`, de configuratie in
`book/_config.yml`.

```
pip install -r requirements-dev.txt
playwright install chromium    # eenmalig, voor de e2e-tests in de browser
teachbooks build book          # de site komt in book/_build/html
pytest tests
```

De tests lezen de gebouwde site: bouw dus eerst. Zonder build, Node, Playwright
of Chromium slaan tests zichzelf over; in CI (`.github/workflows/tests.yml`)
draait daarom `TESTS_FAIL_ON_SKIP=1 pytest tests`, waarin een overgeslagen test
als fout telt.

De SQL-editor gebruikt een gebundelde CodeMirror in `book/_static/codemirror/`.
Pas je `scripts/codemirror-entry.mjs` of de CodeMirror-pakketten aan, bouw de
bundel dan opnieuw:

```
npm install
npm run build:editor
```

Komt er een pakket bij, zet zijn licentie dan in `book/_static/codemirror/LICENSE.txt`.

Een push die `book/` of `requirements.txt` verandert, publiceert het boek via
`.github/workflows/call-deploy-book.yml`: main op het adres hierboven, elke andere
branch in een eigen map.

## Overhoringen

Naast de cursus publiceert de site losse overhoringpagina's uit
`book/overhoringen/`, die niet in de inhoudstafel staan. Hoe ze werken en hoe je
er een maakt, staat in `book/overhoringen/README.md`. In Claude Code stellen de
skills `/leerdoelen`, `/rubriek` en `/overhoring` (in `.claude/skills/`) de
leerdoelen, een rubriek voor Teams en de overhoring zelf op.

## Licentie en bronvermelding

Deze repo heeft twee licenties:

- **De cursus** valt onder [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)
  (zie `LICENSE`): de lessen, de overhoringen, de eigen figuren en databanken, het
  Excel-bestand, de `SKILL.md`-bestanden en alles wat hieronder niet genoemd wordt.
- **De eigen code** valt onder de MIT-licentie (zie `LICENSE-CODE`): `scripts/`,
  `tests/`, `book/_ext/`, de Python-scripts in `.claude/skills/` en de JS- en
  CSS-bestanden rechtstreeks in `book/_static/`, dus niet die in de submappen.

Je mag de cursus gebruiken, aanpassen en verspreiden als je de bron vermeldt en
gelijk deelt: verspreid je een bewerking, dan doe je dat ook onder CC BY-SA 4.0,
zodat anderen er evenveel mee mogen als jij. De citatiegegevens staan in
`CITATION.cff`.

Tot december 2026 viel de cursus onder CC BY 4.0. Die licentie kan niet worden
ingetrokken: wat toen gepubliceerd is, blijft onder CC BY 4.0 beschikbaar.

**De huisstijl van Plink Labs** valt onder geen van beide licenties: de logo's en
`tokens.css` in `book/_static/plink/`. Alle rechten blijven voorbehouden. Publiceer je
een eigen versie van de cursus, vervang ze dan door een eigen logo en eigen stijl.

**Materiaal van anderen** valt ook onder geen van beide licenties. Dat zijn onder meer
AdventureWorks van Microsoft en de bibliotheken en lettertypes in de submappen van
`book/_static/`. De bronnenlijst staat op de site onder
[Licentie en bronnen](https://yvanvds.github.io/DataBeheer/main/licentie_en_bronnen.html)
(bron: `book/licentie_en_bronnen.md`). Voeg je iets van anderen toe, zet het dan in
die lijst en leg de licentietekst ernaast.

Het boek is gebouwd met [TeachBooks](https://teachbooks.io/) en vertrekt van de
[TeachBooks-template](https://github.com/TeachBooks/template) (CC BY 4.0, zie ook
`WAIVER`).
