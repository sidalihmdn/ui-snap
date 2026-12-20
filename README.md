# UI Snap

Tests de régression d'interface qui comparent les **éléments** d'un écran (texte, couleur, forme, icône, position relative) au lieu de comparer une capture entière. Une même référence sert pour plusieurs largeurs d'écran.

État : prototype. Seul Playwright Python (API synchrone) est pris en charge.

## Essayer

```bash
cd python && uv sync && uv run playwright install chromium && uv run pytest -n 4
```

## Utiliser dans un projet pytest

```python
def test_paiement(page, ui_snapshot):
    page.goto("http://localhost:3000/paiement")
    ui_snapshot.check(page, "paiement", ignore=["[data-testid=date]"])
```

`page` vient de `pytest-playwright` ou de votre propre fixture. Configuration dans `pyproject.toml` :

```toml
[tool.pytest.ini_options]
ui_widths = ["390", "820", "1280"]   # largeurs testées
ui_breakpoints = ["768", "1024"]     # largeurs où votre mise en page change
```

- **Premier lancement** : crée la référence dans `__ui__/`, à relire puis à versionner. Si la variable `CI` est définie, le test échoue à la place.
- **Changement voulu** : `pytest --ui-update`, puis relire le diff Git. Cette option accepte **toutes** les différences des tests lancés.
- **Échec** : un rapport HTML avant/après est écrit dans `ui-report/`.

Une largeur jamais capturée est comparée à la référence la plus proche située entre les mêmes breakpoints. `ui_breakpoints` doit donc correspondre à votre CSS.

Les références contiennent les textes et les images de l'écran : utilisez des données de test fictives.

## Limites connues

- Le rendu dépend de l'OS et du navigateur : créez les références dans le même environnement que la CI.
- À une largeur jamais capturée, les longues pages de texte produisent encore quelques fausses alertes.
- Le contenu des iframes n'est comparé que par l'image. Les animations JavaScript doivent être figées ou ignorées.
- La page entière est décodée en mémoire : environ 600 Mo mesurés sur des pages de 3 500 à 4 000 éléments.

## Organisation

Un seul dépôt pour tous les langages, car ils partagent le format et le collecteur.

| Dossier | Contenu |
|---|---|
| `python/` | paquet PyPI, moteur actuel |
| `python/src/uisnap/collector.js` | script injecté dans la page, réutilisable tel quel par le futur paquet JavaScript |
| `core/`, `js/` | à venir : moteur Rust, paquet npm |
