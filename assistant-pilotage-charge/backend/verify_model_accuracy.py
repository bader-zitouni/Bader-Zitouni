"""Verifie les metriques annoncees en soutenance en les relisant directement
depuis le modele entraine (backend/app/workload_model.pkl).

Usage : python verify_model_accuracy.py
"""
from __future__ import annotations

import joblib

MODEL_PATH = "app/workload_model.pkl"


def main() -> None:
    bundle = joblib.load(MODEL_PATH)

    print(f"Fichier          : {MODEL_PATH}")
    print(f"Algorithme       : {bundle['model_name']}")
    print(f"Nb de features   : {len(bundle['features'])}")
    print(f"Features         : {', '.join(bundle['features'])}")
    print()
    print(f"Accuracy (test)  : {bundle['accuracy']:.4f}  ({bundle['accuracy'] * 100:.1f}%)")
    print(f"F1-score (test)  : {bundle['f1_score']:.4f}  ({bundle['f1_score'] * 100:.1f}%)")
    print()
    print("Ces valeurs sont celles calculees par scikit-learn sur le jeu de test")
    print("(20% des donnees, non vu a l'entrainement) lors du dernier entrainement,")
    print("cf. datasets/workload_model_training.ipynb (etapes 8-9-12).")
    print()
    print("Rappel methodologique : les labels d'entrainement sont generes par une")
    print("regle a seuils (taux_activite, meeting_minutes, jira_high_priority...),")
    print("pas par une evaluation manager reelle. Ce score mesure la capacite du")
    print("modele a reapprendre cette regle, pas encore sa fiabilite en production.")


if __name__ == "__main__":
    main()
