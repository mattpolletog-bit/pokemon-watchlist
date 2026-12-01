# Pokémon Watchlist

Catalogue personnel, responsive, sans framework. Deux références de la V2 initiale conservées ; prix et scores non revérifiés.

## Utilisation
Cloner le dépôt puis lancer `python -m http.server 8000` à sa racine. Ouvrir http://localhost:8000. GitHub Pages est une autre possibilité si les droits de publication le permettent (non configuré ici).

## Ajouter une carte
Ajouter une entrée dans `cards.json` avec ID TCGdex exact, langue, variante et nom officiel ; le HTML se régénère à l'affichage. Conserver les notes inconnues à null. Les langues et variantes sont distinctes.

## Scans
Le workflow Actions « Synchroniser les scans » se lance quand cards.json ou le script change, et peut être lancé manuellement. Il récupère les scans TCGdex, contrôle identité et dimensions, enregistre images/{lang}-{id}-{variant}.webp et images/manifest.json. Le contrôle visuel reste manuel. Les alternatives non vérifiées restent des pistes et ne sont pas téléchargées automatiquement. Utiliser verified_fallbacks seulement après confirmation de l'illustration, langue et variante. Un scan manquant est signalé, sans substitution. En local : pip install Pillow, puis python scripts/sync_images.py.

Documentation : https://tcgdex.dev/fr/rest et https://tcgdex.dev/fr/assets.

Le dépôt est public au moment de l'installation ; privilégier un dépôt privé pour une collection personnelle et vérifier les droits de redistribution des scans. Les illustrations appartiennent à leurs ayants droit. Aucun tirage exact ne doit être inventé, aucun score n'est une prévision de hausse.
