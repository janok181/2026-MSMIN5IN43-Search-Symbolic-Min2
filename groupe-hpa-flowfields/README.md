# Pathfinding hiérarchique pour mondes ouverts : HPA* et champs de flux

## Groupe

| Membre | Contribution principale |
|---|---|
| @janok181 | Projet réalisé seul : cadrage, implémentation, protocole expérimental, analyse, soutenance |

Travail individuel, ce qui donne droit à l'ajustement de +3 points prévu par la grille.

**Usage d'un assistant IA :** ce projet a été réalisé avec l'aide de **Claude Code**
(assistant de programmation d'Anthropic), conformément à la charte `AGENTS.md`.
Chaque commit concerné porte un trailer `Co-Authored-By`.

## Sujet

- **Identifiant du catalogue :** A2, *Pathfinding hiérarchique pour mondes ouverts :
  HPA\* et champs de flux* (difficulté 3/5).
- **Problématique :** sur une carte de jeu vidéo en monde ouvert, lancer un A* global
  pour chaque agent est trop coûteux quand des centaines d'agents se déplacent. Quel
  compromis entre **longueur de chemin** et **temps de calcul** offrent HPA* et les
  champs de flux ? Comment se comportent-ils quand le nombre d'agents augmente et
  quand le monde change ?
- **MVP :**
  - A* (référence optimale) et Weighted A* ;
  - HPA* avec clusters, entrées, graphe abstrait, raffinement par cache, lissage et
    mise à jour incrémentale ;
  - champ de flux avec champ d'intégration, champ de directions, réparation
    incrémentale exacte et simulation de foule ;
  - benchmarks sur 4 familles de cartes procédurales et 2 cartes réelles du jeu
    *Dragon Age: Origins* ;
  - vérificateur de chemins indépendant, 40 tests, notebook d'analyse, GIF de démo.

## Architecture

```text
groupe-hpa-flowfields/
├── src/pathfinding/
│   ├── grid.py        # grille 8-connexe sans coupe de coin, distance octile, vérificateur validate_path
│   ├── maps.py        # cartes procédurales (monde ouvert, grottes, aléatoire, pièces) + chargeur MovingAI
│   ├── astar.py       # A*, Weighted A*, Dijkstra (bornables à un rectangle)
│   ├── hpa.py         # HPA* : clusters, entrées, graphe abstrait, requête, lissage, mise à jour locale
│   ├── flowfield.py   # champ d'intégration + directions, réparation incrémentale, simulation d'agents
│   ├── bench.py       # protocoles : qualité vs coût, foules, monde dynamique
│   └── viz.py         # figures et animations GIF
├── tests/             # pytest (40 tests)
├── notebooks/analyse.ipynb   # toutes les mesures et l'analyse (exécuté, sorties incluses)
├── scripts/
│   ├── demo.py              # figures + GIF de présentation (< 1 min) : aussi le plan B de la démo
│   ├── download_movingai.py # télécharge les cartes Dragon Age (non commitées)
│   ├── build_notebook.py    # source du notebook : le reconstruit et l'exécute
│   ├── build_slides.py      # génère slides/soutenance.pptx depuis results/ et figures/
│   └── export_pdf.ps1       # exporte les slides en PDF (Windows + PowerPoint)
├── figures/   results/   slides/   data/README.md
└── docs/FICHE-ORAL.md       # explications détaillées et questions probables
```

Les algorithmes partagent la même représentation (`Grid`) et le même vérificateur.
`bench.py` compare les méthodes sur des requêtes **identiques**.

```text
Grid ──► astar (référence) ──┐
  │                          ├──► validate_path ──► bench.py ──► results/*.csv ──► notebook / slides
  ├──► HPAStar (prétraitement → graphe abstrait → requête → raffinement → lissage)
  └──► FlowField (Dijkstra depuis la cible → directions → agents)
```

## Installation

Python 3.10 ou plus récent.

```bash
python -m venv .venv
# Windows : .venv\Scripts\activate      Linux/macOS : source .venv/bin/activate
pip install -r requirements.txt
python scripts/download_movingai.py     # optionnel : cartes réelles Dragon Age (~5 Mo)
```

Aucune clé ni service externe n'est nécessaire. `.env.example` ne contient qu'une
variable optionnelle (dossier des cartes).

## Utilisation

```bash
python scripts/demo.py                                   # figures + GIF dans figures/
python scripts/demo.py --map data/raw/dao/orz100d.map    # même démo sur une carte Dragon Age
python scripts/build_notebook.py                         # ré-exécute toutes les mesures (~3-4 min)
jupyter notebook notebooks/analyse.ipynb                 # ou ouvrir le notebook dans VS Code
```

Utilisation en bibliothèque :

```python
import sys; sys.path.insert(0, "src")
from pathfinding import generate, astar, HPAStar, FlowField

grid = generate("open_world", 256, seed=1)
hpa = HPAStar(grid, cluster_size=16, smooth=True)   # prétraitement (~1 s)
res = hpa.find_path((10, 10), (240, 230))           # res.path, res.cost, res.expanded
field = FlowField(grid, goal=(240, 230))            # un champ pour toute une foule
path = field.path_from((10, 10))
field.set_obstacle((120, 118))                      # réparation locale
```

## Tests

```bash
pytest            # depuis groupe-hpa-flowfields/
```

40 tests en environ 5 secondes, qui couvrent :

- la grille : interdiction de la coupe de coin, coûts, distance octile, parseur MovingAI,
  connexité des cartes générées, rejet des chemins invalides par le vérificateur ;
- A* : coût identique à Dijkstra sur les 4 familles de cartes, borne de Weighted A*,
  restriction à un rectangle, cas sans solution ;
- HPA* : chemins valides, jamais plus courts que l'optimal, **connexité préservée**
  (un chemin est trouvé dès qu'il en existe un), lissage jamais plus long, cas S et G
  dans le même cluster séparés par un mur, **mise à jour incrémentale identique à une
  reconstruction complète** ;
- champ de flux : distances identiques à Dijkstra, chemins suivis optimaux,
  **réparation incrémentale identique au recalcul complet** après 25 ajouts ou retraits
  aléatoires, agents qui atteignent tous la cible.

Résultat obtenu : `40 passed`.

## Résultats et évaluation

Toutes les mesures se trouvent dans [`notebooks/analyse.ipynb`](notebooks/analyse.ipynb),
exécuté avec ses sorties. Les données brutes sont dans [`results/`](results/) (CSV).

**Protocole :**
- 6 cartes : 4 procédurales 256×256 et 2 cartes réelles Dragon Age (`brc202d` 481×530,
  `orz100d` 395×412) ;
- 60 requêtes aléatoires par carte (40 sur les cartes Dragon Age), **les mêmes** pour
  toutes les méthodes ;
- le ratio est le coût du chemin divisé par le coût optimal (donné par A*). Chaque chemin
  est certifié par `validate_path`.

**Baselines :** A* (optimal) et Weighted A* (w = 1,5).

### 1. Qualité vs temps par requête (moyenne sur les 6 cartes)

| Méthode | Temps / requête | Accélération vs A* | Nœuds développés | Ratio moyen | Ratio p95 | Ratio max |
|---|---:|---:|---:|---:|---:|---:|
| A* | 55,1 ms | ×1,0 | 9 569 | 1,000 | 1,000 | 1,000 |
| WA* (w=1,5) | 32,5 ms | ×4,1 | 5 682 | 1,048 | 1,104 | 1,134 |
| HPA* k=8 | 3,3 ms | ×14,6 | 1 143 | 1,048 | 1,070 | 1,116 |
| **HPA* k=16** | 3,2 ms | ×15,8 | 780 | 1,048 | 1,087 | 1,117 |
| **HPA* k=16 + lissage** | 7,6 ms | ×6,2 | 780 | 1,011 | 1,030 | 1,052 |
| HPA* k=32 | 7,3 ms | ×7,1 | 1 562 | 1,039 | 1,089 | 1,162 |

Sur les grandes cartes réelles, le gain est plus fort. Sur `orz100d`, A* met 160 ms par
requête contre 4,4 ms pour HPA* k=16 (**×36**), pour des chemins 4,5 % plus longs
(0,8 % avec lissage).

![Compromis qualité / temps](figures/pareto.png)

- **k = 16** est le meilleur compromis. Avec k = 8, le graphe abstrait est 2,5 fois plus
  gros. Avec k = 32, insérer S et G coûte un Dijkstra sur 1 024 cases.
- **Lissage :** le surcoût passe de 4,8 % à 1,1 %, pour un temps de requête environ doublé.
- **Weighted A\*** est presque toujours dominé par HPA*. Exception : la carte aléatoire
  très ouverte, où l'heuristique octile guide presque parfaitement la recherche.
- **Longueur du trajet :** le surcoût brut décroît légèrement (environ 7 % sous 50 cases,
  environ 4,5 % au-delà de 200). Après lissage, il est d'environ 1 % quelle que soit la
  longueur.
- **Prétraitement :** environ 1,2 s pour k = 16 (2 255 nœuds et 9 189 arêtes en moyenne).
  Il est amorti après environ 35 requêtes sur `open_world`.

### 2. Foule : N agents vers une même cible (`open_world`)

| Agents | A* par agent | HPA* k=16 (requêtes) | HPA* k=16 (+ prétraitement) | Champ de flux |
|---:|---:|---:|---:|---:|
| 1 | 0,015 s | 0,003 s | 0,872 s | 0,116 s |
| 10 | 0,309 s | 0,031 s | 0,900 s | 0,122 s |
| 50 | 0,885 s | 0,138 s | 1,006 s | 0,121 s |
| 200 | 2,991 s | 0,551 s | 1,420 s | **0,124 s** |

![Passage à l'échelle](figures/agents_scaling.png)

Le coût du champ de flux est **constant** : un seul Dijkstra, quel que soit le nombre
d'agents. Il est rentable face à A* **dès environ 5 agents**, et **25 fois** plus rapide
pour 200 agents. Ses chemins sont optimaux.

### 3. Monde dynamique : 30 obstacles successifs (`open_world`)

| | Obstacle quelconque | Obstacle sur un chemin emprunté (pire cas) |
|---|---:|---:|
| Champ de flux, réparation locale (médiane) | **0,13 ms** | 53 ms |
| Champ de flux, recalcul complet | 118 ms | 117 ms |
| Cases recalculées (médiane / max) | 8 / 9 537 | 4 954 / 22 656 |
| HPA*, mise à jour locale | 21 ms | 24 ms |
| HPA*, reconstruction complète | 880 ms | 876 ms |

![Monde dynamique](figures/dynamic.png)

- **La réparation du champ est exacte.** Elle est comparée au recalcul complet à chaque
  événement, dans les tests comme dans le notebook.
- **Son coût est proportionnel à la zone dont le plus court chemin passait par
  l'obstacle.** Un obstacle quelconque se répare environ 900 fois plus vite qu'un
  recalcul (médiane). Un obstacle qui coupe une artère empruntée ne gagne qu'un facteur 2
  environ, et le pire cas dépasse même le recalcul complet.
- **HPA\*** ne recalcule jamais plus de 5 clusters, d'où une mise à jour environ 40 fois
  plus rapide qu'une reconstruction, quelle que soit la position de l'obstacle.

### Démo visuelle

| A* vs HPA* | Foule et mur qui apparaît |
|---|---|
| ![](figures/open_world_astar_vs_hpa.gif) | ![](figures/open_world_crowd.gif) |

**Conclusion :** utiliser **HPA\*** pour les requêtes individuelles (PNJ, cibles variées)
et le **champ de flux** pour les déplacements de groupe vers un objectif commun. Dans un
monde dynamique, les deux structures se réparent localement.

## Limites et plan B

- **Python pur :** les temps absolus seraient 10 à 100 fois plus faibles en C# ou C++. Les
  rapports entre méthodes, mesurés dans le même langage sur la même machine, et les
  nombres de nœuds développés restent valables.
- **Pas de collisions entre agents :** les agents peuvent se superposer. La suite
  naturelle serait une couche d'évitement local (*steering*, RVO).
- **HPA\* à un seul niveau d'abstraction :** pour des cartes beaucoup plus grandes, il
  faudrait un niveau supplémentaire (clusters de clusters).
- **Coûts de terrain uniformes :** pas de terrain pondéré (marais, routes).
- **Champ de flux :** il en faut un par cible, donc il ne convient pas à des agents
  ayant tous une cible différente. Un obstacle sur une « artère » principale oblige à
  recalculer une grande partie du champ.
- **Surcoût de HPA\* sur les trajets courts :** voir la section 3 du notebook.

**Plan B pour la démo :** les figures et les GIF de `figures/` sont déjà générés et
commités, et le notebook est enregistré avec ses sorties. Tout peut être montré sans
rien exécuter. Aucune dépendance réseau ni GPU n'intervient à l'exécution : le
téléchargement des cartes Dragon Age est optionnel.

## Répartition du travail

Projet individuel. Le développement s'est fait avec un assistant de programmation
(Claude Code), en petits commits successifs : grille et cartes, A*, HPA*, champ de flux,
benchmarks et visualisations, notebook, documentation, slides.

## Licence et références

- **Code :** licence MIT, comme le dépôt du cours.
- **Cartes Dragon Age :** Moving AI Lab, benchmark de recherche, non redistribuées (voir
  `data/README.md`).
- **Bibliothèques :** numpy, matplotlib, pandas, pillow, pytest, nbformat/nbconvert
  (licences BSD, MIT ou PSF).

**Références :**

- A. Botea, M. Müller, J. Schaeffer, *Near Optimal Hierarchical Path-Finding*,
  Journal of Game Development, 1(1), 2004.
- N. Sturtevant, *Benchmarks for Grid-Based Pathfinding*, IEEE Transactions on
  Computational Intelligence and AI in Games, 4(2), 2012.
- E. Emerson, *Crowd Pathfinding and Steering Using Flow Field Tiles*, in *Game AI Pro*,
  CRC Press, 2013.
- I. Millington, J. Funge, *Artificial Intelligence for Games*, 3e éd., CRC Press.
- P. Hart, N. Nilsson, B. Raphael, *A Formal Basis for the Heuristic Determination of
  Minimum Cost Paths*, IEEE Trans. SSC, 1968.
- Notebooks CoursIA : Search-03-Informed, Search-03d-WeightedAstar, Search-02b-NetworkX.
