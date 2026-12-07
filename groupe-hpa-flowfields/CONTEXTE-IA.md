# Contexte pour les assistants IA (Claude Code, Cursor, Copilot…)

Ce fichier sert à reprendre le travail d'une session ou d'un PC à l'autre. Il ne s'appelle pas
`CLAUDE.md` parce que le `.gitignore` du dépôt exclut ce nom : demandez à l'assistant de le lire. La charte
`../AGENTS.md`, à la racine du dépôt, fait autorité en cas de conflit.

## La situation

- **Cours :** EPF, MSMIN5IN43 « IA exploratoire et symbolique », groupe **Min2**, 2026-2027.
- **Sujet :** **A2**, *Pathfinding hiérarchique pour mondes ouverts : HPA\* et champs de flux*
  (fiche dans `../docs/CATALOGUE.md`).
- **Projet individuel** (@janok181), ce qui donne +3 points dans la grille (`../docs/EVALUATION.md`).
- **Dépôt amont :** `jsboigeEPF/2026-MSMIN5IN43-Search-Symbolic-Min2`. **Fork :**
  `janok181/2026-MSMIN5IN43-Search-Symbolic-Min2`.
- **Branche de travail :** `feature/a2-hpa-flowfields`. Le travail n'est **pas** sur `main`.
- **Échéances** (README du dépôt) : PR finale le lundi 7 décembre 2026, soutenance le
  **mardi 8 décembre 2026 après-midi**.

## État au 7 décembre 2026, 02:30

- Le projet est **complet et poussé** : code, 40 tests verts, notebook exécuté, résultats
  CSV, figures, GIF, slides (pptx et pdf), README, fiche d'oral.
- Le code a été écrit par Claude Code. L'usage est déclaré (trailers `Co-Authored-By`,
  mention dans le README), comme l'exige la charte.
- **La PR vers le dépôt amont n'est PAS encore ouverte.** L'étudiant veut d'abord relire et
  comprendre le travail. Ne jamais ouvrir, fusionner ni force-pusher sans son accord explicite.
- Prochaine étape : l'étudiant relit le code et prépare la soutenance (il sera interrogé sur
  le code). Il faut l'aider à **comprendre**, pas seulement produire.

## Où trouver quoi

| Besoin | Fichier |
|---|---|
| Vue d'ensemble, installation, résultats chiffrés, limites | `README.md` |
| Explications des algorithmes, chiffres clés, questions de soutenance, plan de passage | `docs/FICHE-ORAL.md` |
| Grille, A*, HPA*, champ de flux | `src/pathfinding/{grid,astar,hpa,flowfield}.py` |
| Protocoles de mesure et figures | `src/pathfinding/bench.py`, `src/pathfinding/viz.py` |
| Analyse complète | `notebooks/analyse.ipynb` (généré par `scripts/build_notebook.py`) |
| Slides | `slides/soutenance.pdf` (généré par `scripts/build_slides.py`, PDF via `scripts/export_pdf.ps1`) |

## Commandes

```bash
pip install -r requirements.txt
pytest                                 # 40 tests (~5 s)
python scripts/demo.py                 # figures + GIF dans figures/
python scripts/download_movingai.py    # cartes Dragon Age dans data/raw/ (non commitées)
python scripts/build_notebook.py       # ré-exécute les mesures (~3 min) et réécrit results/
python scripts/build_slides.py         # régénère les slides depuis results/ et figures/
```

## Règles à respecter

- Ne modifier que ce dossier (`groupe-hpa-flowfields/`), jamais le reste du dépôt.
- Petits commits avec le trailer `Co-Authored-By` (l'historique fait partie de la note).
- Toute modification de `results/` (nouvelle exécution du notebook) doit être reportée dans
  les chiffres du README, de la fiche d'oral et des slides, pour qu'ils restent cohérents.
- Les cartes MovingAI ne doivent pas être commitées (licence) : seul le script l'est.
- Ce fichier peut être supprimé avant la remise si l'étudiant le souhaite.
