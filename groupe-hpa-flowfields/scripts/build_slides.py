"""Génère slides/soutenance.pptx à partir des figures et de results/*.csv.

    python scripts/build_slides.py

Le .pptx est modifiable dans PowerPoint. Pour le PDF : Fichier > Exporter > PDF
(ou ``scripts/export_pdf.ps1`` sous Windows avec PowerPoint installé).
Prérequis : ``pip install python-pptx`` et avoir exécuté le notebook (results/).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "figures"
RES = ROOT / "results"
OUT = ROOT / "slides" / "soutenance.pptx"

DARK = RGBColor(0x1F, 0x2A, 0x44)
ACCENT = RGBColor(0xD6, 0x27, 0x28)
GREY = RGBColor(0x55, 0x55, 0x55)

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
W, H = prs.slide_width, prs.slide_height


def _text(slide, x, y, w, h, lines, size=20, bold_first=False, color=DARK):
    box = slide.shapes.add_textbox(x, y, w, h)
    tf = box.text_frame
    tf.word_wrap = True
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        bullet = line.startswith("- ")
        run = p.add_run()
        run.text = ("• " + line[2:]) if bullet else line
        run.font.size = Pt(size)
        run.font.color.rgb = color
        run.font.bold = bold_first and i == 0
        p.space_after = Pt(8)
    return box


def slide(title, subtitle=None):
    s = prs.slides.add_slide(BLANK)
    bar = s.shapes.add_shape(1, 0, 0, W, Inches(0.12))
    bar.fill.solid(); bar.fill.fore_color.rgb = ACCENT; bar.line.fill.background()
    _text(s, Inches(0.5), Inches(0.3), W - Inches(1), Inches(0.9), [title], size=32, bold_first=True)
    if subtitle:
        _text(s, Inches(0.5), Inches(1.05), W - Inches(1), Inches(0.5), [subtitle], size=16, color=GREY)
    return s


def image(s, path, x, y, w=None, h=None):
    if Path(path).exists():
        s.shapes.add_picture(str(path), x, y, width=w, height=h)
    else:
        _text(s, x, y, Inches(4), Inches(1), [f"[figure manquante : {Path(path).name}]"], size=14, color=GREY)


def _fmt(col, v):
    if isinstance(v, str):
        return v
    c = col.lower()
    if "ratio" in c:
        return f"{v:.3f}"
    if "nœuds" in c or "noeuds" in c:
        return f"{v:,.0f}".replace(",", " ")
    return f"{v:,.1f}".replace(",", " ")


def table(s, df, x, y, w, row_h=Inches(0.4), size=13):
    rows, cols = df.shape[0] + 1, df.shape[1]
    t = s.shapes.add_table(rows, cols, x, y, w, Emu(row_h * rows)).table
    for j, col in enumerate(df.columns):
        t.cell(0, j).text = str(col)
    for i, (_, r) in enumerate(df.iterrows(), start=1):
        for j, v in enumerate(r):
            t.cell(i, j).text = _fmt(str(df.columns[j]), v)
    for i in range(rows):
        for j in range(cols):
            for p in t.cell(i, j).text_frame.paragraphs:
                for run in p.runs:
                    run.font.size = Pt(size)
    return t


# ------------------------------------------------------------------ données
glob = pd.read_csv(RES / "queries_global.csv", index_col=0)
summ = pd.read_csv(RES / "queries_summary.csv")
agents = pd.read_csv(RES / "agents.csv")
dyn = pd.read_csv(RES / "dynamic_summary.csv", index_col=0)
prep = pd.read_csv(RES / "preprocessing.csv")

dao = summ[summ["map"].str.startswith("dao")]
dao_k16 = dao[dao.method == "HPA* k=16 + lissage"]
speedup_dao = dao_k16["accélération"].mean() if len(dao_k16) else float("nan")
ratio_dao = dao_k16["ratio_moyen"].mean() if len(dao_k16) else float("nan")
k16 = glob.loc["HPA* k=16 + lissage"]
piv = agents.pivot(index="agents", columns="method", values="total_s")
nmax = piv.index.max()
ff_gain = piv.loc[nmax, "A* par agent"] / piv.loc[nmax, "Champ de flux"]

# ------------------------------------------------------------------ slides
s = prs.slides.add_slide(BLANK)
bg = s.shapes.add_shape(1, 0, 0, W, H); bg.fill.solid(); bg.fill.fore_color.rgb = DARK; bg.line.fill.background()
_text(s, Inches(0.8), Inches(1.6), Inches(11.8), Inches(1.5),
      ["Pathfinding hiérarchique pour mondes ouverts"], size=40, bold_first=True, color=RGBColor(255, 255, 255))
_text(s, Inches(0.8), Inches(3.6), Inches(11.5), Inches(1),
      ["HPA* et champs de flux — compromis qualité / coût"], size=26, color=RGBColor(0xEE, 0xC0, 0xC0))
_text(s, Inches(0.8), Inches(5.3), Inches(11.5), Inches(1.2),
      ["Sujet A2 — MSMIN5IN43 IA exploratoire et symbolique — EPF Min2 — décembre 2026", "@janok181"],
      size=16, color=RGBColor(0xCC, 0xCC, 0xCC))

s = slide("Le problème", "Des centaines d'agents, une grande carte, 16 ms par image")
_text(s, Inches(0.5), Inches(1.8), Inches(6.3), Inches(5), [
    "- Jeu en monde ouvert : cartes de 10⁵ cases et plus, des centaines d'agents",
    "- A* est optimal, mais explore des milliers de cases par requête",
    f"- Sur les cartes Dragon Age : ~{int(summ[(summ.method == 'A*') & summ['map'].str.startswith('dao')].noeuds.mean()):,} cases explorées par requête".replace(",", " "),
    "- Question : combien de qualité de chemin faut-il sacrifier pour aller beaucoup plus vite ?",
    "- Et que faire quand 200 agents vont au même endroit, ou qu'un obstacle apparaît ?",
], size=20)
image(s, FIG / "maps.png", Inches(6.9), Inches(2.3), w=Inches(6.1))

s = slide("Trois approches comparées")
cmp = pd.DataFrame({
    "Méthode": ["A* (référence)", "HPA*", "Champ de flux"],
    "Idée": ["recherche informée sur toute la grille", "clusters + graphe abstrait pré-calculé",
             "un Dijkstra depuis la cible, partagé"],
    "Chemin": ["optimal", "quasi-optimal", "optimal"],
    "Coût par requête": ["élevé", "faible (après prétraitement)", "≈ O(1) par agent et par pas"],
})
table(s, cmp, Inches(0.5), Inches(1.8), W - Inches(1), row_h=Inches(0.6), size=16)
_text(s, Inches(0.5), Inches(4.6), W - Inches(1), Inches(2), [
    "- Baseline supplémentaire : Weighted A* (w = 1,5), autre façon d'échanger qualité contre vitesse",
    "- Tout est implémenté à la main en Python (pas de bibliothèque de pathfinding)",
], size=18)

s = slide("HPA* : construire le graphe abstrait", "Botea, Müller & Schaeffer, 2004")
_text(s, Inches(0.5), Inches(1.7), Inches(5.6), Inches(5.5), [
    "1. Découper la carte en clusters k×k",
    "2. Sur chaque frontière : segments libres des deux côtés = entrées",
    "   < 6 cases → 1 transition, sinon 2",
    "3. Nœuds abstraits = cases de transition",
    "4. Arêtes inter (coût 1) + arêtes intra : plus court chemin dans le cluster (Dijkstra borné, mis en cache)",
    f"→ k=16 : ~{int(prep[prep.k == 16].nodes.mean()):,} nœuds au lieu de ~{int(prep[prep.k == 16].grid_cells.mean()):,} cases".replace(",", " "),
], size=18)
image(s, FIG / "open_world_hpa_structure.png", Inches(6.4), Inches(1.5), h=Inches(5.8))

s = slide("HPA* : répondre à une requête")
_text(s, Inches(0.5), Inches(1.6), Inches(5.6), Inches(5.5), [
    "1. Insérer S et G : relier aux nœuds de leur cluster",
    "2. A* sur le graphe abstrait (petit)",
    "3. Raffiner : concaténer les chemins en cache (aucune nouvelle recherche)",
    "4. Lisser : segments de Bresenham quand ils sont libres (coût = distance octile, jamais plus long)",
    "",
    "Quasi-optimal car : passage obligé aux transitions + chemins intra sans sortir du cluster",
], size=18)
image(s, FIG / "open_world_paths.png", Inches(6.6), Inches(1.4), h=Inches(5.9))

s = slide("Champ de flux : un calcul pour toute la foule")
_text(s, Inches(0.5), Inches(1.6), Inches(5.6), Inches(5.5), [
    "1. Champ d'intégration : distance exacte de chaque case à la cible (Dijkstra inversé)",
    "2. Champ de directions : vers le voisin qui minimise pas + distance",
    "3. Chaque agent lit la direction de sa case : O(1)",
    "",
    "Obstacle ajouté → seules les cases dont le chemin passait par lui sont recalculées (descendants dans l'arbre des directions)",
    "Résultat identique au recalcul complet (vérifié)",
], size=18)
image(s, FIG / "open_world_flowfield.png", Inches(6.6), Inches(1.4), h=Inches(5.9))

s = slide("Protocole expérimental")
_text(s, Inches(0.5), Inches(1.7), W - Inches(1), Inches(5.5), [
    "- 6 cartes : 4 procédurales 256×256 (monde ouvert, grottes, aléatoire, pièces) + 2 cartes réelles Dragon Age (MovingAI)",
    "- 60 requêtes aléatoires par carte (40 sur les cartes Dragon Age), mêmes requêtes pour toutes les méthodes",
    "- Ratio = coût du chemin / coût optimal (A*) ; temps de requête ; nœuds développés",
    "- Chaque chemin certifié par un vérificateur indépendant (cases libres, pas valides, pas de coupe de coin)",
    "- 40 tests automatisés : A* = Dijkstra, connexité de HPA*, exactitude du champ, mise à jour incrémentale = recalcul complet",
    "- Python pur, même machine : ce sont les rapports entre méthodes qui comptent",
], size=19)

s = slide("Résultat 1 : qualité vs temps", "Moyenne sur les 6 cartes")
g2 = glob.reset_index()[["method", "temps_ms", "accélération", "noeuds", "ratio_moyen", "ratio_p95", "ratio_max"]]
g2.columns = ["Méthode", "Temps (ms)", "Accélération ×", "Nœuds", "Ratio moyen", "Ratio p95", "Ratio max"]
table(s, g2, Inches(0.6), Inches(1.6), Inches(12.1), row_h=Inches(0.48), size=15)
_text(s, Inches(0.6), Inches(6.3), Inches(12.5), Inches(1), [
    f"HPA* k=16 + lissage : ×{k16['accélération']:.1f} plus rapide en moyenne, chemins +{(k16['ratio_moyen'] - 1) * 100:.1f} % — "
    f"sur les cartes Dragon Age : ×{speedup_dao:.0f}, +{(ratio_dao - 1) * 100:.1f} %"], size=17, color=ACCENT)

s = slide("Résultat 1 (suite) : le compromis carte par carte", "En bas à gauche = meilleur ; ronds = HPA*, triangles = HPA* lissé, losange = WA*, carré = A*")
image(s, FIG / "pareto.png", Inches(1.4), Inches(1.6), h=Inches(5.8))

s = slide("Résultat 2 : où HPA* perd-il de la qualité ?")
image(s, FIG / "ratio_vs_length.png", Inches(0.4), Inches(1.6), w=Inches(7.6))
_text(s, Inches(8.3), Inches(1.8), Inches(4.6), Inches(5), [
    "- Sans lissage : ≈ +7 % sous 50 cases, ≈ +4,5 % au-delà de 200 (effet modeste)",
    "- Pires cas (jusqu'à +18 %) sur des trajets courts ou moyens",
    "- Avec lissage : ≈ +1 % quelle que soit la longueur",
    "- Coût du lissage : temps de requête environ doublé",
], size=18)

s = slide("Résultat 3 : foules vers une même cible")
image(s, FIG / "agents_scaling.png", Inches(0.5), Inches(1.5), h=Inches(5.3))
_text(s, Inches(8.4), Inches(1.8), Inches(4.5), Inches(5), [
    f"- {nmax} agents : champ de flux ×{ff_gain:.0f} plus rapide qu'A* par agent",
    "- Son coût ne dépend presque plus du nombre d'agents",
    "- Rentable dès ~5 agents ; HPA* amortit son prétraitement (~1 s) après ~35 requêtes",
    "- Mais : un champ par cible → inadapté si chaque agent a sa propre cible",
], size=18)

s = slide("Résultat 4 : un obstacle apparaît")
image(s, FIG / "dynamic.png", Inches(0.4), Inches(1.5), w=Inches(8.4))
_text(s, Inches(9.0), Inches(1.7), Inches(4.0), Inches(5.5), [
    f"- Champ, obstacle quelconque : {dyn.loc['random', 'ff_local_median_ms']:.2f} ms vs {dyn.loc['random', 'ff_full_ms']:.0f} ms (×{dyn.loc['random', 'gain_ff_median']:.0f}, médiane)",
    f"- Champ, obstacle sur une artère : {dyn.loc['on_path', 'ff_local_median_ms']:.0f} ms vs {dyn.loc['on_path', 'ff_full_ms']:.0f} ms (×{dyn.loc['on_path', 'gain_ff_median']:.1f})",
    f"- HPA* : {dyn['hpa_local_ms'].mean():.0f} ms vs {dyn['hpa_full_ms'].mean():.0f} ms (×{dyn['gain_hpa'].mean():.0f})",
    "- Réparation exacte : identique au recalcul (vérifié)",
    "- Démo : figures/open_world_crowd.gif",
], size=17)

s = slide("Conclusions")
_text(s, Inches(0.5), Inches(1.7), W - Inches(1), Inches(5.5), [
    f"- HPA* k=16 : ×{glob.loc['HPA* k=16', 'accélération']:.0f} plus rapide qu'A* en moyenne (×37 sur orz100d), chemins +{(glob.loc['HPA* k=16', 'ratio_moyen'] - 1) * 100:.1f} % (+{(k16['ratio_moyen'] - 1) * 100:.1f} % avec lissage)",
    "- k = 16 : meilleur compromis prétraitement / requête / qualité sur nos cartes",
    "- Champ de flux : imbattable quand beaucoup d'agents partagent une cible, et chemins optimaux",
    "- Les deux structures se réparent localement quand le monde change",
    "",
    "Recommandation moteur de jeu : HPA* pour les requêtes individuelles, champ de flux pour les groupes",
], size=21)

s = slide("Limites et suites")
_text(s, Inches(0.5), Inches(1.7), W - Inches(1), Inches(5.5), [
    "- Python pur : temps absolus 10 à 100× plus élevés qu'en C#/C++ (les rapports restent valables)",
    "- Pas de collisions entre agents → ajouter une couche d'évitement local (steering, RVO)",
    "- HPA* à un seul niveau d'abstraction → multi-niveaux pour des cartes encore plus grandes",
    "- Coûts de terrain uniformes → terrains pondérés (marais, routes)",
    "- Champ de flux : un par cible → mise en cache des champs pour les cibles fréquentes",
], size=20)

s = slide("Démo et questions")
_text(s, Inches(0.5), Inches(1.7), W - Inches(1), Inches(5.5), [
    "pip install -r requirements.txt",
    "pytest                        # 40 tests",
    "python scripts/demo.py        # figures + GIF (< 1 min)",
    "notebooks/analyse.ipynb       # toutes les mesures",
    "",
    "Code écrit avec l'aide d'un assistant IA (Claude Code), usage déclaré dans le README et les commits.",
    "Merci — questions ?",
], size=20)

OUT.parent.mkdir(parents=True, exist_ok=True)
prs.save(OUT)
print("Slides écrites :", OUT)
