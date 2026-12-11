"""
Génère les fichiers d'exemple du format standard des balances auxiliaires
(5 colonnes : N° de compte, Libellé, Mouvement débit, Mouvement crédit,
Solde ; positif = débiteur, négatif = créditeur).

Données FICTIVES, inventées pour l'occasion : aucun fichier client réel.

- balance_auxiliaire_clients_standard.xlsx : 5 clients (4111001 à 4111005),
  solde total 950 000 débiteur ;
- balance_auxiliaire_fournisseurs_standard.xlsx : 5 fournisseurs (4011001 à
  4011005), solde total 1 970 000 créditeur (un fournisseur débiteur) ;
- balance_generale_exemple_auxiliaires.xlsx (facultatif, pour tester le
  rapprochement IPE de bout en bout) : balance générale équilibrée dont les
  collectifs 411000 et 401000 égalent exactement les deux auxiliaires.

Lancement, depuis api/ :  python tests/fixtures/generer_exemples_auxiliaire_standard.py
"""
from pathlib import Path

import openpyxl

DOSSIER = Path(__file__).resolve().parent

ENTETES = ["N° de compte", "Libellé", "Mouvement débit", "Mouvement crédit", "Solde"]

# (compte, libellé, mouvement débit, mouvement crédit) ; solde = débit − crédit.
CLIENTS = [
    ("4111001", "Client fictif A", 1_500_000, 1_200_000),
    ("4111002", "Client fictif B", 800_000, 950_000),
    ("4111003", "Client fictif C", 2_000_000, 1_250_000),
    ("4111004", "Client fictif D", 0, 0),
    ("4111005", "Client fictif E", 450_000, 400_000),
]
FOURNISSEURS = [
    ("4011001", "Fournisseur fictif A", 1_000_000, 1_500_000),
    ("4011002", "Fournisseur fictif B", 2_300_000, 3_500_000),
    ("4011003", "Fournisseur fictif C", 380_000, 300_000),
    ("4011004", "Fournisseur fictif D", 0, 300_000),
    ("4011005", "Fournisseur fictif E", 150_000, 200_000),
]

# Balance générale fictive (8 colonnes) : compte, intitulé, ouverture D/C,
# mouvements D/C, solde final D/C.
ENTETES_BG = ["Compte", "Intitulé", "Débit ouverture", "Crédit ouverture",
              "Débit mouvements", "Crédit mouvements", "Débit fin", "Crédit fin"]
BALANCE_GENERALE = [
    ("101000", "Capital fictif", 0, 5_000_000, 0, 0, 0, 5_000_000),
    ("401000", "Fournisseurs", 0, 0, 3_830_000, 5_800_000, 0, 1_970_000),
    ("411000", "Clients", 0, 0, 4_750_000, 3_800_000, 950_000, 0),
    ("521000", "Banque fictive", 5_000_000, 0, 3_800_000, 3_830_000, 4_970_000, 0),
    ("601000", "Achats", 0, 0, 5_800_000, 0, 5_800_000, 0),
    ("701000", "Ventes", 0, 0, 0, 4_750_000, 0, 4_750_000),
]


def _ecrire(nom, entetes, lignes):
    classeur = openpyxl.Workbook()
    feuille = classeur.active
    feuille.title = "Balance"
    feuille.append(entetes)
    for ligne in lignes:
        feuille.append(list(ligne))
    classeur.save(DOSSIER / nom)


def lignes_auxiliaire(tiers):
    return [(compte, libelle, debit, credit, debit - credit) for compte, libelle, debit, credit in tiers]


def generer():
    _ecrire("balance_auxiliaire_clients_standard.xlsx", ENTETES, lignes_auxiliaire(CLIENTS))
    _ecrire("balance_auxiliaire_fournisseurs_standard.xlsx", ENTETES, lignes_auxiliaire(FOURNISSEURS))
    _ecrire("balance_generale_exemple_auxiliaires.xlsx", ENTETES_BG, BALANCE_GENERALE)


if __name__ == "__main__":
    generer()
