# Fiche d'oral : A2, pathfinding hiérarchique (HPA* et champs de flux)

Cette fiche sert à s'approprier le projet avant la soutenance : ce qu'il faut
savoir expliquer, où le trouver dans le code, et les questions probables.

---

## 1. Le pitch en 30 secondes

> Dans un jeu en monde ouvert, des centaines d'agents doivent trouver leur
> chemin en temps réel. A*, l'algorithme de référence, donne le chemin optimal,
> mais il explore des milliers de cellules par requête. J'ai comparé deux
> solutions des jeux vidéo. **HPA\*** pré-découpe la carte en clusters et
> cherche sur un petit graphe abstrait. Le **champ de flux** calcule une seule
> fois, pour une cible commune, la direction à suivre depuis chaque case. J'ai
> mesuré le compromis entre qualité du chemin et temps de calcul, le passage à
> l'échelle avec le nombre d'agents, et le coût d'un obstacle qui apparaît.

---

## 2. Les notions à maîtriser

### Grille et coûts (`src/pathfinding/grid.py`)
- Grille **8-connexe** : 4 déplacements orthogonaux (coût 1) et 4 diagonaux (coût √2).
- **Pas de coupe de coin** : une diagonale est interdite si une des deux cases
  qu'elle longe est un mur. C'est la convention des benchmarks MovingAI.
- **Distance octile** : `max(dx,dy) + (√2−1)·min(dx,dy)`. C'est la longueur
  exacte d'un chemin sans obstacle, donc une heuristique **admissible** (elle ne
  surestime jamais) et **cohérente**.
- `validate_path` est le **vérificateur indépendant**. Il contrôle les
  extrémités, que les cases sont libres, que chaque pas est valide, et il
  recalcule le coût. Tous les chemins des benchmarks passent par lui.

### A* (`src/pathfinding/astar.py`)
- `f(n) = g(n) + h(n)` : coût depuis le départ plus estimation jusqu'au but.
- Avec une heuristique admissible, A* est **optimal**. C'est notre référence.
- Égalités départagées par le plus petit `h`, ce qui « fonce » vers le but et
  réduit les expansions sur les zones ouvertes.
- **Weighted A\*** (`weight=w`) : `f = g + w·h`. Le chemin vaut au plus `w` fois
  l'optimal, avec moins de nœuds explorés. C'est une baseline « approximative »
  à comparer à HPA*.
- Le paramètre `bounds` limite la recherche à un rectangle. HPA* s'en sert pour
  calculer les chemins **à l'intérieur** d'un cluster.

### HPA* (`src/pathfinding/hpa.py`)
Article : Botea, Müller et Schaeffer, *Near Optimal Hierarchical Path-Finding*, 2004.

1. **Clusters** : la carte est découpée en carrés de `k×k` cases (k = 8, 16, 32).
2. **Entrées** : sur chaque frontière entre deux clusters voisins, on cherche les
   segments de cases libres **des deux côtés**. Une entrée de moins de 6 cases
   donne **une** transition (au milieu). Une entrée plus longue en donne
   **deux** (aux extrémités). Voir `_compute_border`.
3. **Graphe abstrait** : les cases de transition deviennent des nœuds, reliés de
   deux façons.
   - **Arête inter-cluster** : les deux cases d'une transition (coût 1).
   - **Arête intra-cluster** : le plus court chemin entre deux nœuds du même
     cluster **sans en sortir**, calculé par Dijkstra borné (`_compute_intra`).
     Le chemin est **mis en cache**.
4. **Requête** (`find_path`) :
   - on **insère** S et G dans le graphe en les reliant aux nœuds de leur
     cluster (un Dijkstra borné chacun) ;
   - on lance **A\* sur le graphe abstrait** : environ 1 500 nœuds au lieu de
     40 000 cases ;
   - on **raffine** en concaténant les chemins en cache. C'est très rapide, il
     n'y a aucune nouvelle recherche.
5. **Lissage** (`smooth_path`) : on remplace des portions par des segments de
   **Bresenham** quand ils sont libres. Un segment de Bresenham coûte exactement
   la distance octile (le minimum possible), donc le lissage ne rallonge jamais
   le chemin.

**Pourquoi c'est « quasi-optimal » et pas optimal ?**
- Le chemin est obligé de passer par les **points de transition**. Si une
  entrée fait 5 cases, on passe par celle du milieu, pas forcément par la
  meilleure.
- Les arêtes intra sont calculées **sans sortir du cluster**. Le vrai plus court
  chemin entre deux nœuds d'un même cluster pourrait faire un crochet par un
  cluster voisin.

**Pourquoi la connexité est préservée** (on ne rate jamais un chemin qui existe) :
- toute entrée, même d'une seule case, produit au moins une transition ;
- un déplacement diagonal qui traverse une frontière exige que les deux cases
  orthogonales soient libres (pas de coupe de coin), donc il existe aussi une
  paire orthogonale libre qui forme une entrée ;
- dans un cluster, tous les nœuds d'une même zone connexe sont reliés par une
  arête intra.

Le test `test_hpa_paths_valid_and_near_optimal` vérifie que HPA* trouve toujours
un chemin quand A* en trouve un.

**Mise à jour incrémentale** (`set_obstacle`) : quand une case change, on
recalcule les (au plus) 4 frontières de son cluster, puis les arêtes intra de
ce cluster et de ses voisins, soit **5 clusters au maximum**. Le test
`test_incremental_update_matches_rebuild` vérifie que le graphe obtenu est
**identique** à une reconstruction complète.

### Champ de flux (`src/pathfinding/flowfield.py`)
1. **Champ d'intégration** : `dist[case]` est la distance exacte à la cible,
   calculée par un **Dijkstra lancé depuis la cible** (une seule fois pour tous
   les agents). Le graphe est symétrique, donc la distance cible→case est égale
   à la distance case→cible.
2. **Champ de directions** : pour chaque case, on retient le voisin qui minimise
   `coût du pas + dist[voisin]`. Le calcul est vectorisé avec numpy (8 décalages
   de tableau).
3. **Agents** : chacun lit la direction de sa case à chaque pas. C'est un coût
   **O(1)**, et les chemins suivis sont **optimaux** (ceux de l'arbre des plus
   courts chemins).

**Réparation incrémentale :**
- **Obstacle ajouté** (`_repair_increase`) : les distances ne peuvent
  **qu'augmenter**. Seules les cases dont le chemin passait par l'obstacle sont
  touchées. On les trouve en remontant l'arbre des directions (les
  « descendants » de l'obstacle, plus les cases dont un pas diagonal devient
  interdit). On les remet à l'infini et on relance Dijkstra **seulement sur
  elles**, à partir de leur bordure restée intacte.
- **Obstacle retiré** (`_repair_decrease`) : les distances ne peuvent
  **que diminuer**. On propage les diminutions depuis la case libérée.
- **Preuve d'exactitude** : `test_incremental_repair_matches_full_recompute`
  enchaîne 25 ajouts et retraits aléatoires et compare au recalcul complet après
  chaque modification. Le notebook refait cette vérification à chaque événement.

---

## 3. Les choix à savoir justifier

| Choix | Justification |
|---|---|
| Python pur, sans networkx | Comprendre et contrôler chaque étape. Les comparaisons sont équitables puisque toutes les méthodes sont dans le même langage. |
| Grille 8-connexe sans coupe de coin | Standard MovingAI, ce qui rend les cartes réelles comparables. |
| A* comme référence d'optimalité | Prouvé optimal avec une heuristique admissible, et vérifié contre Dijkstra dans les tests. |
| Weighted A* comme baseline | Une autre façon classique d'échanger de la qualité contre de la vitesse : à comparer à HPA*. |
| Seuil de 6 cases pour les entrées | Valeur de l'article original. |
| k = 8, 16, 32 | Encadre le compromis. k = 10 dans l'article, mais nos cartes sont plus grandes. |
| Cartes procédurales + cartes Dragon Age | Le procédural fait varier la structure (ouvert, grottes, pièces). Les cartes réelles assurent la crédibilité « jeu vidéo ». |
| Obstacles placés **sur** les chemins (benchmark dynamique) | C'est le cas le plus défavorable. Un obstacle au hasard toucherait souvent une zone que personne n'utilise. |

---

## 4. Questions probables et réponses

**« Pourquoi ne pas simplement utiliser A\* ? »**
Il est optimal mais son coût croît avec la taille de la carte. Sur les cartes
Dragon Age, il explore 12 000 à 27 000 cases par requête, contre 800 à 1 300
pour HPA*. Multiplié par des centaines d'agents à 60 images par seconde, ce
n'est plus tenable.

**« HPA\* est-il optimal ? »**
Non, il est quasi-optimal. Voir la section « Pourquoi c'est quasi-optimal »
ci-dessus, et les chiffres de surcoût mesurés plus bas.

**« Comment choisir k ? »**
Petit k : graphe abstrait plus gros, donc une recherche abstraite plus longue,
mais des insertions peu coûteuses. Grand k : graphe plus petit, mais chaque
insertion de S ou G est un Dijkstra sur k² cases, le prétraitement est plus
cher et la qualité baisse. On a mesuré que k = 16 est le meilleur compromis
(section 3 du notebook).

**« Quand utiliser un champ de flux plutôt que HPA\* ? »**
Quand **beaucoup d'agents vont au même endroit** (unités d'un jeu de stratégie,
foule vers une sortie). Avec des cibles toutes différentes, il faudrait un champ
par cible, chacun coûtant un Dijkstra sur toute la carte, ce qui est pire
qu'A*.

**« Que se passe-t-il si un obstacle apparaît ? »**
Les deux se réparent localement. HPA* recalcule au plus 5 clusters. Le champ de
flux ne recalcule que les cases dont le plus court chemin passait par
l'obstacle. Limite honnête : si l'obstacle coupe une « artère » principale,
presque toute la carte en dépend, et la réparation coûte presque autant qu'un
recalcul complet. On le voit dans le GIF de foule et dans la figure
`dynamic.png`.

**« Comment savez-vous que vos chemins sont corrects ? »**
Par un vérificateur indépendant (`validate_path`), appelé sur **chaque** chemin
des benchmarks, et par 40 tests automatisés (`pytest`) : optimalité d'A*
contre Dijkstra, connexité de HPA*, exactitude du champ de flux, équivalence
entre mise à jour incrémentale et recalcul complet.

**« Les temps en Python sont-ils significatifs ? »**
Les valeurs absolues seraient 10 à 100 fois plus faibles en C++ ou C#. Mais
toutes les méthodes sont dans le même langage, sur la même machine : ce sont
les **rapports** qui comptent. Le nombre de nœuds développés, lui, ne dépend
pas du langage.

**« Et les collisions entre agents ? »**
Hors périmètre : les agents se superposent. La suite naturelle serait d'ajouter
une couche d'évitement local (*steering*, RVO) au-dessus du champ de flux.

**« Qu'avez-vous fait avec l'IA ? »**
Le code a été écrit avec l'aide d'un assistant (Claude Code), comme le déclarent
le README et les commits (`Co-Authored-By`). La charte du cours l'autorise
quand l'usage est déclaré. Mon travail a consisté à cadrer le sujet, à
relire le code, à valider les résultats et à préparer l'analyse.
*(À adapter honnêtement à ce que tu as réellement fait.)*

---

## 5. Les chiffres clés (à connaître par cœur)

| Fait | Chiffre |
|---|---|
| HPA* k=16 vs A*, moyenne sur les 6 cartes | **×16** plus rapide, chemins **+4,8 %** |
| Le même avec lissage | ×6 plus rapide, chemins **+1,1 %** |
| Grande carte Dragon Age `orz100d` | A* 160 ms, HPA* 4,4 ms (**×36**) |
| Nœuds développés en moyenne | A* 9 569, HPA* k=16 780 |
| Pire chemin HPA* (sans lissage) | +11,7 % (k=16) |
| Weighted A* (w=1,5) | seulement ×4 plus rapide, pour le même +4,8 % |
| Prétraitement HPA* k=16 | environ 1,2 s, amorti après environ 35 requêtes |
| Taille du graphe abstrait (k=16) | environ 2 300 nœuds, contre 40 000 à 100 000 cases |
| Foule de 200 agents | champ de flux 0,12 s, A* 3,0 s (**×24**). Rentable dès environ 5 agents |
| Obstacle quelconque | réparation du champ 0,13 ms vs 116 ms (**×900**, médiane) |
| Obstacle sur une artère (pire cas) | 54 ms vs 118 ms (×2 seulement) |
| Mise à jour locale HPA* | environ 22 ms vs environ 900 ms (**×40**) |
| Tests | 40, tous verts |

### Ce qui a été corrigé en cours de route (à raconter, c'est valorisé)
1. **Carte « monde ouvert » trop facile :** la première version était libre à 91 % et
   A* y allait presque en ligne droite. Les seuils sont maintenant pris sur les quantiles
   du bruit (60 % de cases libres), ce qui donne une carte représentative.
2. **Réparation du champ plus lente que le recalcul :** l'algorithme était juste, mais
   les accès case par case à un tableau numpy sont lents en Python. Passer à des listes
   Python a doublé la vitesse. La leçon : mesurer avant de conclure qu'un algorithme
   « incrémental » est forcément plus rapide.
3. **Le pire cas est aussi montré :** un premier benchmark ne plaçait les obstacles que
   sur des chemins empruntés. Un scénario « obstacle quelconque » a été ajouté, et les
   deux sont présentés.
4. **Une hypothèse revue :** on pensait que le surcoût de HPA* se concentrait sur les
   trajets courts. Les données montrent un effet modeste (7 % contre 4,5 %), et le texte
   a été corrigé en conséquence.

### Plan de soutenance suggéré (environ 10 à 12 minutes)
1. Le problème (1 min, slide 2)
2. Les trois approches (1 min, slide 3)
3. HPA* : construction et requête (2 min, slides 4 et 5), en montrant le graphe abstrait
4. Le champ de flux (1 min, slide 6)
5. Le protocole et la fiabilité : vérificateur et tests (1 min, slide 7)
6. Les résultats (3 min, slides 8 à 11), avec les GIF
7. Conclusions et limites (1 à 2 min, slides 12 et 13)
8. La démo : `python scripts/demo.py` ou les GIF déjà générés (1 min)
