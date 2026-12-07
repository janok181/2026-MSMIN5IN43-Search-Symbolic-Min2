# Données

Aucune donnée n'est commitée dans ce dossier. Deux sources de cartes sont utilisées.

## 1. Cartes procédurales (par défaut)

Générées à la volée par `src/pathfinding/maps.py`, avec une graine fixe, donc
reproductibles à l'identique. Elles ne contiennent aucune donnée externe.

| Famille | Générateur | Ce qu'elle teste |
|---|---|---|
| `open_world` | bruit de valeur multi-octaves : lacs, montagnes, forêts | cas d'usage visé (monde ouvert) |
| `cave` | automate cellulaire 4-5 | couloirs sinueux |
| `random` | obstacles uniformes à 25 % | référence simple |
| `rooms` | pièces de 20×20 avec portes | cas défavorable à HPA* |

Chaque carte est réduite à sa plus grande composante connexe, pour que toute
paire de cellules libres soit reliée.

## 2. Cartes réelles : benchmark MovingAI « Dragon Age: Origins »

- **Source :** Moving AI Lab, N. Sturtevant, *Benchmarks for Grid-Based Pathfinding*,
  IEEE TCIAIG, 2012. <https://movingai.com/benchmarks/dao/>
- **Contenu :** cartes extraites du jeu *Dragon Age: Origins* (BioWare), au format
  texte `.map`.
- **Licence :** cartes mises à disposition pour la recherche. Leur redistribution
  n'étant pas explicitement autorisée, elles **ne sont pas commitées**.
- **Téléchargement :**

  ```bash
  python scripts/download_movingai.py          # extrait 5 cartes dans data/raw/dao/
  ```

  Le dossier `data/raw/` est ignoré par git. La variable optionnelle
  `MOVINGAI_DATA_DIR` (voir `.env.example`) permet de changer le dossier cible.

- **Cartes utilisées dans le notebook :** `brc202d` (481×530, labyrinthe de
  couloirs) et `orz100d` (395×412, grande zone ouverte).
- **Convention :** `.`, `G` et `S` sont franchissables. `@`, `O`, `T` (arbres)
  et `W` (eau) sont bloqués.

Si les cartes sont absentes, le notebook et les tests fonctionnent quand même,
avec les seules cartes procédurales.
