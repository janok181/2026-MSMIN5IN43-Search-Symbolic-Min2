"""Construit notebooks/analyse.ipynb (source unique : ce script), puis l'exécute.

    python scripts/build_notebook.py            # construit + exécute (~3 min)
    python scripts/build_notebook.py --no-exec  # construit seulement
"""

from __future__ import annotations

import argparse
from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

ROOT = Path(__file__).resolve().parents[1]
NB = ROOT / "notebooks" / "analyse.ipynb"

cells = []
md = lambda s: cells.append(new_markdown_cell(s.strip()))  # noqa: E731
code = lambda s: cells.append(new_code_cell(s.strip()))  # noqa: E731

md(r"""
# A2 — Pathfinding hiérarchique pour mondes ouverts : HPA* et champs de flux

**Problématique.** Sur une carte de jeu vidéo en monde ouvert, lancer un A* global
pour chaque agent devient trop coûteux quand des centaines d'agents se déplacent.
On compare trois familles de solutions :

| Méthode | Idée | Optimalité | Coût par requête |
|---|---|---|---|
| **A\*** (référence) | recherche informée sur la grille entière | optimal | élevé, croît avec la carte |
| **HPA\*** | découpage en clusters + graphe abstrait pré-calculé | quasi-optimal | faible après prétraitement |
| **Champ de flux** | un seul Dijkstra depuis la cible, partagé par tous les agents | optimal | ~O(1) par agent et par pas |

**Questions mesurées :**
1. Quel est le compromis **longueur de chemin / temps de calcul** de HPA* selon la taille des clusters ?
2. À partir de combien d'agents le **champ de flux** devient-il rentable ?
3. Que coûte un **obstacle qui apparaît** (mise à jour incrémentale vs recalcul complet) ?

Tous les chemins sont certifiés par un **vérificateur indépendant** (`validate_path`) et
l'optimal de référence est donné par A* (lui-même vérifié contre Dijkstra dans les tests).
""")

code(r"""
import sys, time
from pathlib import Path
ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(ROOT / "src"))

import numpy as np
import pandas as pd
import matplotlib
import matplotlib.pyplot as plt
%matplotlib inline

from pathfinding import FlowField, HPAStar, astar, generate, validate_path
from pathfinding.maps import load_movingai
from pathfinding.bench import sample_queries, benchmark_queries, benchmark_agents, benchmark_dynamic
from pathfinding.viz import show_grid, plot_paths, plot_hpa_structure, plot_flowfield

RESULTS = ROOT / "results"; RESULTS.mkdir(exist_ok=True)
FIG = ROOT / "figures"; FIG.mkdir(exist_ok=True)
pd.set_option("display.precision", 3)
""")

md(r"""
## 1. Les cartes

* 4 cartes **procédurales** 256×256 (graine fixée → reproductibles) : monde ouvert
  (lacs, montagnes, forêts), cavernes, obstacles aléatoires, pièces + portes ;
* 2 cartes **réelles** du benchmark MovingAI, extraites du jeu *Dragon Age: Origins*
  (`brc202d` 481×530, `orz100d` 395×412). Elles sont téléchargées par
  `scripts/download_movingai.py` et non commitées (licence). Si elles sont absentes,
  le notebook continue avec les seules cartes procédurales.
""")

code(r"""
maps = {kind: generate(kind, 256, seed=1) for kind in ["open_world", "cave", "random", "rooms"]}
DAO = ROOT / "data" / "raw" / "dao"
for name in ["brc202d", "orz100d"]:
    f = DAO / f"{name}.map"
    if f.exists():
        maps[f"dao_{name}"] = load_movingai(f)
    else:
        print(f"(carte {name} absente : lancer scripts/download_movingai.py)")

fig, axes = plt.subplots(1, len(maps), figsize=(3.2 * len(maps), 3.4))
for ax, (name, g) in zip(axes, maps.items()):
    show_grid(g, ax, f"{name}\n{g.height}×{g.width}, {g.free_ratio:.0%} libre")
plt.tight_layout(); fig.savefig(FIG / "maps.png", dpi=110); plt.show()
""")

md(r"""
## 2. La structure de HPA*

La grille est découpée en clusters de `k×k` cellules (lignes bleues). Sur chaque frontière,
les segments libres des deux côtés forment des **entrées** ; une entrée courte (< 6 cellules)
donne une transition au milieu, une longue en donne deux aux extrémités. Les extrémités
(points rouges) sont les **nœuds abstraits**, reliés par des arêtes **intra-cluster**
(plus court chemin sans sortir du cluster, pré-calculé et mis en cache).
Une requête est résolue par A* sur ce petit graphe, puis le chemin abstrait (orange) est
**raffiné** en concaténant les chemins en cache.
""")

code(r"""
g = maps["open_world"]
s, t = (250, 5), (40, 240)
s = tuple(map(int, g.free_cells()[np.argmin(np.abs(g.free_cells() - s).sum(1))]))
t = tuple(map(int, g.free_cells()[np.argmin(np.abs(g.free_cells() - t).sum(1))]))
hpa16 = HPAStar(g, 16)
res = hpa16.find_path(s, t)
fig, axes = plt.subplots(1, 2, figsize=(13, 6.5))
plot_hpa_structure(hpa16, axes[0], f"Graphe abstrait k=16 : {hpa16.n_nodes} nœuds, {hpa16.n_edges} arêtes "
                   f"(vs {int(g.passable.sum())} cellules)", abstract_path=res.extra["abstract_path"])
ra = astar(g, s, t)
rs = HPAStar(g, 16, smooth=True).find_path(s, t)
plot_paths(g, {"A*": ra.path, "HPA*": res.path, "HPA* lissé": rs.path}, axes[1],
           f"A* {ra.cost:.1f} ({ra.expanded} nœuds) | HPA* {res.cost:.1f} ({res.expanded}) | lissé {rs.cost:.1f}",
           start=s, goal=t)
plt.tight_layout(); plt.show()
""")

md(r"""
## 3. Compromis qualité / coût par requête

Pour chaque carte : 60 requêtes aléatoires (40 sur les grandes cartes Dragon Age),
départ et but à au moins 10 cellules. Méthodes : A* (optimal), Weighted A* (w=1,5, borne
théorique 1,5×optimal) et HPA* pour k ∈ {8, 16, 32}, avec et sans lissage.

* **ratio** = coût du chemin / coût optimal (1,00 = optimal) ;
* **temps** = temps de la requête seule (le prétraitement de HPA* est traité en §4).
""")

code(r"""
all_rows, all_prep = [], []
for name, g in maps.items():
    n = 40 if name.startswith("dao") else 60
    q = sample_queries(g, n, seed=42)
    t0 = time.perf_counter()
    rows, prep = benchmark_queries(g, q, cluster_sizes=(8, 16, 32), map_name=name)
    all_rows += rows; all_prep += prep
    print(f"{name:12s} {len(q)} requêtes, {time.perf_counter() - t0:.1f} s")
df = pd.DataFrame(all_rows); prep = pd.DataFrame(all_prep)
df.to_csv(RESULTS / "queries.csv", index=False); prep.to_csv(RESULTS / "preprocessing.csv", index=False)
""")

code(r"""
astar_time = df[df.method == "A*"].groupby("map").time_ms.mean()
summary = (df.groupby(["map", "method"])
             .agg(temps_ms=("time_ms", "mean"), noeuds=("expanded", "mean"),
                  ratio_moyen=("ratio", "mean"), ratio_p95=("ratio", lambda x: np.percentile(x, 95)),
                  ratio_max=("ratio", "max"))
             .reset_index())
summary["accélération"] = summary.apply(lambda r: astar_time[r["map"]] / r.temps_ms, axis=1)
order = ["A*", "WA* (w=1.5)"] + [f"HPA* k={k}{s}" for k in (8, 16, 32) for s in ("", " + lissage")]
summary["method"] = pd.Categorical(summary["method"], order, ordered=True)
summary = summary.sort_values(["map", "method"])
summary.to_csv(RESULTS / "queries_summary.csv", index=False)
summary
""")

md("### Vue globale (moyenne sur toutes les cartes)")

code(r"""
glob = (summary.groupby("method", observed=True)
               [["temps_ms", "accélération", "noeuds", "ratio_moyen", "ratio_p95", "ratio_max"]].mean())
glob.to_csv(RESULTS / "queries_global.csv")
glob
""")

code(r"""
fig, axes = plt.subplots(2, (len(maps) + 1) // 2, figsize=(5 * ((len(maps) + 1) // 2), 8.5))
markers = {"A*": "s", "WA* (w=1.5)": "D"}
for ax, (name, sub) in zip(axes.flat, summary.groupby("map")):
    for _, r in sub.iterrows():
        m = str(r.method)
        color = "C0" if m == "A*" else "C1" if m.startswith("WA") else (
            {"8": "C3", "16": "C2", "32": "C4"}[m.split("k=")[1].split(" ")[0]])
        ax.scatter(r.temps_ms, r.ratio_moyen, s=70, color=color,
                   marker=markers.get(m, "^" if "lissage" in m else "o"), edgecolor="k", zorder=3)
        ax.annotate(m.replace(" + lissage", "+L"), (r.temps_ms, r.ratio_moyen), fontsize=7,
                    xytext=(4, 3), textcoords="offset points")
    ax.set_xscale("log"); ax.set_title(name); ax.grid(alpha=0.3)
    ax.set_xlabel("temps moyen par requête (ms, log)"); ax.set_ylabel("ratio moyen vs optimal")
for ax in list(axes.flat)[len(maps):]:
    ax.axis("off")
plt.suptitle("Compromis qualité / temps : en bas à gauche = meilleur", y=1.0)
plt.tight_layout(); fig.savefig(FIG / "pareto.png", dpi=110, bbox_inches="tight"); plt.show()
""")

md(r"""
### Où HPA* perd-il de la qualité ?

Hypothèse de départ : le détour imposé par le passage aux points de transition devrait
peser plus lourd sur un trajet court que sur un long trajet, où il est dilué.
""")

code(r"""
sub = df[df.method.isin(["HPA* k=16", "HPA* k=16 + lissage"])].copy()
sub["bucket"] = pd.cut(sub.optimal, [0, 50, 100, 200, 400, 2000],
                       labels=["<50", "50-100", "100-200", "200-400", ">400"])
by_len = sub.groupby(["bucket", "method"], observed=True).ratio.agg(["mean", "max", "count"]).unstack()
fig, ax = plt.subplots(figsize=(7, 4))
for m, c in [("HPA* k=16", "C3"), ("HPA* k=16 + lissage", "C2")]:
    d = sub[sub.method == m]
    ax.scatter(d.optimal, d.ratio, s=10, alpha=0.5, color=c, label=m)
ax.axhline(1, color="k", lw=0.8); ax.set_xscale("log")
ax.set_xlabel("longueur optimale du chemin (log)"); ax.set_ylabel("ratio vs optimal"); ax.legend()
ax.set_title("Surcoût de HPA* selon la longueur du trajet (toutes cartes)")
plt.tight_layout(); fig.savefig(FIG / "ratio_vs_length.png", dpi=110); plt.show()
by_len
""")

md(r"""
**Lecture.** L'effet existe mais il est modeste : le surcoût brut moyen passe d'environ 7 %
pour les trajets de moins de 50 cases à environ 4,5 % au-delà de 200 cases, et les pires cas
(jusqu'à +18 %) se trouvent sur des trajets courts ou moyens. Après lissage, le surcoût moyen
est d'environ 1 % quelle que soit la longueur : le lissage supprime l'essentiel des détours
dus aux points de transition.
""")

md(r"""
## 4. Prétraitement et rentabilité de HPA*

HPA* paie un coût **une fois** (construction du graphe abstrait). Il devient rentable dès que
le nombre de requêtes dépasse `prétraitement / (temps A* − temps HPA*)`.
""")

code(r"""
t_hpa = summary[summary.method.astype(str).str.fullmatch(r"HPA\* k=\d+")].copy()
t_hpa["k"] = t_hpa.method.astype(str).str.extract(r"k=(\d+)").astype(int)
prep2 = prep.merge(t_hpa[["map", "k", "temps_ms"]], on=["map", "k"])
prep2["astar_ms"] = prep2["map"].map(astar_time)
prep2["seuil_rentabilité (requêtes)"] = np.ceil(prep2.build_s * 1e3 / (prep2.astar_ms - prep2.temps_ms))
prep2["compression"] = prep2.grid_cells / prep2.nodes
prep2[["map", "k", "build_s", "nodes", "edges", "compression", "cached_cells", "temps_ms", "astar_ms",
       "seuil_rentabilité (requêtes)"]]
""")

md(r"""
**Lecture.** Des petits clusters donnent un graphe abstrait plus gros (requête abstraite plus
longue) mais des insertions de S et G peu coûteuses ; des grands clusters réduisent le graphe
mais rendent chaque insertion (Dijkstra sur k² cellules) et chaque prétraitement plus cher, et
dégradent la qualité (moins de points de passage). **k = 16** est le meilleur compromis
mesuré sur nos cartes 256×256 à 500×500.
""")

md(r"""
## 5. Foules : N agents vers une même cible

C'est le scénario des jeux de stratégie (RTS) : une unité de 200 soldats reçoit l'ordre d'aller
au même point. A* et HPA* font une requête par agent ; le champ de flux fait un seul Dijkstra
depuis la cible, puis chaque agent lit sa direction.
""")

code(r"""
agents = pd.DataFrame(benchmark_agents(maps["open_world"], n_agents_list=(1, 5, 10, 25, 50, 100, 200), seed=3))
agents.to_csv(RESULTS / "agents.csv", index=False)
fig, ax = plt.subplots(figsize=(7, 4.5))
for m, d in agents.groupby("method"):
    ax.plot(d.agents, d.total_s, "-o", label=m)
ax.set_xscale("log"); ax.set_yscale("log"); ax.grid(alpha=0.3, which="both")
ax.set_xlabel("nombre d'agents (log)"); ax.set_ylabel("temps total (s, log)")
ax.set_title("open_world 256×256 : coût total pour N agents vers une même cible"); ax.legend(fontsize=8)
plt.tight_layout(); fig.savefig(FIG / "agents_scaling.png", dpi=110); plt.show()
agents.pivot(index="agents", columns="method", values="total_s")
""")

md(r"""
## 6. Monde dynamique : un obstacle apparaît

Deux scénarios de 30 obstacles successifs sur `open_world` :

* **`random`** : l'obstacle tombe sur une case libre quelconque (cas courant) ;
* **`on_path`** : l'obstacle est placé **sur le chemin courant** d'un agent (pire cas :
  tout ce qui passait par là doit être recalculé).

Pour chaque événement, on compare :

* champ de flux : **réparation locale** (seules les cellules dont le plus court chemin
  passait par l'obstacle sont recalculées) vs recalcul complet ;
* HPA* : **mise à jour locale** (frontières du cluster touché + arêtes intra d'au plus
  5 clusters) vs reconstruction complète.

À chaque événement, on vérifie que le champ réparé est **identique** au champ recalculé.
""")

code(r"""
dyn = pd.concat([pd.DataFrame(benchmark_dynamic(maps["open_world"], n_events=30, seed=5, placement=p))
                 for p in ("random", "on_path")], ignore_index=True)
dyn.to_csv(RESULTS / "dynamic.csv", index=False)
n_free = int(maps["open_world"].passable.sum())
dsum = dyn.groupby("placement").agg(
    ff_local_median_ms=("ff_local_ms", "median"), ff_local_mean_ms=("ff_local_ms", "mean"),
    ff_full_ms=("ff_full_ms", "mean"), cells_median=("ff_cells_updated", "median"),
    cells_max=("ff_cells_updated", "max"), hpa_local_ms=("hpa_local_ms", "mean"),
    hpa_full_ms=("hpa_full_ms", "mean"))
dsum["gain_ff_median"] = dsum.ff_full_ms / dsum.ff_local_median_ms
dsum["gain_hpa"] = dsum.hpa_full_ms / dsum.hpa_local_ms
dsum["part_carte_median"] = dsum.cells_median / n_free
dsum.to_csv(RESULTS / "dynamic_summary.csv")
dsum.T
""")

code(r"""
fig, axes = plt.subplots(1, 2, figsize=(12, 4))
for p, c in [("random", "C0"), ("on_path", "C3")]:
    d = dyn[dyn.placement == p]
    axes[0].scatter(d.ff_cells_updated, d.ff_local_ms, s=20, color=c, label=f"réparation locale ({p})")
axes[0].axhline(dyn.ff_full_ms.mean(), color="k", ls="--", label="recalcul complet (moyenne)")
axes[0].set_xscale("log"); axes[0].set_yscale("log")
axes[0].set_xlabel("cellules recalculées (log)"); axes[0].set_ylabel("ms (log)")
axes[0].set_title("Champ de flux : coût de la réparation selon la zone touchée"); axes[0].legend(fontsize=8)
axes[1].bar(["HPA* local", "HPA* complet"], [dyn.hpa_local_ms.mean(), dyn.hpa_full_ms.mean()], color=["C2", "C3"])
axes[1].set_ylabel("ms"); axes[1].set_title("HPA* : mise à jour locale vs reconstruction")
plt.tight_layout(); fig.savefig(FIG / "dynamic.png", dpi=110); plt.show()
""")

md(r"""
**Lecture.** Le coût de la réparation du champ est proportionnel à la **zone dont le plus
court chemin passait par l'obstacle**. Un obstacle quelconque ne touche le plus souvent que
quelques dizaines ou centaines de cellules : la réparation est alors un à deux ordres de
grandeur plus rapide que le recalcul. Un obstacle sur une « artère » empruntée peut faire
dépendre jusqu'à la moitié de la carte : la réparation se rapproche alors du recalcul complet,
voire le dépasse (elle fait plus de travail par cellule). En pratique, un moteur choisirait
entre les deux selon la taille de la zone affectée. Pour HPA*, le coût local est borné par
la taille de 5 clusters, indépendamment de la taille de la carte.
""")

md(r"""
## 7. Conclusions

1. **HPA\*** (k=16) est en moyenne **16× plus rapide** qu'A* par requête (jusqu'à **37×** sur la
   grande carte Dragon Age `orz100d`), pour des chemins **4,8 % plus longs** en moyenne. Le
   **lissage** ramène ce surcoût à **~1 %** pour un temps de requête environ doublé.
   Le surcoût brut décroît légèrement avec la longueur du trajet (≈ 7 % sous 50 cases,
   ≈ 4,5 % au-delà de 200) ; après lissage il est d'environ 1 % quelle que soit la longueur.
   Weighted A* (w=1,5) fait nettement moins bien (4× plus rapide pour le même surcoût),
   sauf sur la carte aléatoire très ouverte où l'heuristique guide presque parfaitement.
2. **k = 16** est le meilleur compromis mesuré entre prétraitement, temps de requête et qualité.
3. Le **champ de flux** est rentable dès **~5 agents** partageant une cible, et **24×** plus
   rapide qu'A* pour 200 agents : son coût ne dépend presque plus du nombre d'agents, et ses
   chemins sont **optimaux**. Il est en revanche inadapté à des cibles toutes différentes.
   HPA* amortit son prétraitement (~1 s) après ~35 requêtes.
4. Dans un **monde dynamique**, les deux structures se réparent localement : HPA* ~40× plus
   vite qu'une reconstruction ; le champ de flux ~900× plus vite (médiane) pour un obstacle
   quelconque, mais seulement ~2× si l'obstacle coupe une artère empruntée. La réparation du
   champ est exacte (vérifiée contre un recalcul complet à chaque événement).

**Recommandation pour un moteur de jeu :** HPA* pour les requêtes individuelles (PNJ,
cibles variées), champ de flux pour les déplacements de groupe vers un objectif commun.

**Limites.** Python pur (les temps absolus seraient 10 à 100× plus faibles en C#/C++, les
rapports entre méthodes restent valables) ; pas de gestion des collisions entre agents ;
HPA* à un seul niveau d'abstraction ; coûts de terrain uniformes (pas de terrain pondéré).
""")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-exec", action="store_true")
    args = parser.parse_args()
    nb = new_notebook(cells=cells, metadata={
        "kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
        "language_info": {"name": "python"},
    })
    NB.parent.mkdir(parents=True, exist_ok=True)
    if not args.no_exec:
        from nbconvert.preprocessors import ExecutePreprocessor
        ExecutePreprocessor(timeout=1800, kernel_name="python3").preprocess(
            nb, {"metadata": {"path": str(NB.parent)}})
    nbformat.write(nb, NB)
    print("Notebook écrit :", NB)


if __name__ == "__main__":
    main()
