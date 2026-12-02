"""
Données du mode test sur le réseau local (base cac_perform_recette, config
« test_reseau ») — lancé par scripts/lancer_mode_test.ps1 avant le serveur.

    Depuis api/ :
    virtualenv\\Scripts\\python.exe donnees_mode_test.py
        [--compte "Prénom;Nom;e-mail[;rôle;grade]"]   compte en plus (base de test seulement)
        [--nouveau-mot-de-passe]                       nouveau mot de passe commun pour tous les comptes
        [--reinitialiser]                              efface la base de test et recrée tout

À chaque lancement :
1. Utilisateurs : les utilisateurs de la base de travail (cac_perform) sont
   recopiés, LECTURE SEULE sur cac_perform, identité seulement (prénom, nom,
   e-mail, rôle, grade, actif, visible) — JAMAIS le mot de passe. Un nouveau
   compte reçoit un mot de passe de test généré au hasard, affiché une seule
   fois ; un compte existant garde le sien ; une personne retirée ou
   désactivée dans cac_perform est désactivée dans la base de test.
2. Données FICTIVES (deux clients inventés, missions 2025, balances N et
   N-1, balances auxiliaires, immobilisations) : créées si absentes.
3. Lettres de circularisation du cabinet : chargées (idempotent).

Garde-fou : refuse d'écrire ailleurs que dans cac_perform_recette.
Aucun envoi de courrier.
"""
import argparse
import secrets
import sys
from datetime import datetime
from typing import Any, Dict, List, Optional

BASE_RECETTE = "cac_perform_recette"
MARQUEUR = {"donnees_fictives": True}
CHAMPS_IDENTITE = ("firstname", "lastname", "email", "role", "grade", "is_active", "directory_visible", "user_id")
SOURCE_COPIE = "cac_perform"
SOURCE_AJOUT = "mode_test"
ALPHABET_MOT_DE_PASSE = "abcdefghjkmnpqrstuvwxyz23456789"  # sans caractères ambigus (l, 1, o, 0, i)


# --- Fonctions pures ----------------------------------------------------------------

def verifier_base(nom: str) -> None:
    if nom != BASE_RECETTE:
        raise SystemExit(f"Refus : la base visée est « {nom} », seule « {BASE_RECETTE} » est autorisée.")


def generer_mot_de_passe() -> str:
    """Mot de passe lisible à voix haute : trois groupes de quatre caractères (ex. « k7mp-2xqa-9tfe »)."""
    return "-".join("".join(secrets.choice(ALPHABET_MOT_DE_PASSE) for _ in range(4)) for _ in range(3))


def identite(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Champs recopiés d'un utilisateur : jamais mot_de_passe, last_login ni login_attempts."""
    return {k: doc[k] for k in CHAMPS_IDENTITE if k in doc}


def compte_supplementaire(texte: str) -> Dict[str, Any]:
    """« Prénom;Nom;e-mail[;rôle;grade] » -> identité d'un compte propre à la base de test."""
    morceaux = [m.strip() for m in texte.split(";")]
    if len(morceaux) < 3 or "@" not in morceaux[2]:
        raise SystemExit("--compte attendu : « Prénom;Nom;e-mail[;rôle;grade] ».")
    return {"firstname": morceaux[0], "lastname": morceaux[1], "email": morceaux[2].lower(),
            "role": morceaux[3] if len(morceaux) > 3 and morceaux[3] else "Auditeur",
            "grade": morceaux[4] if len(morceaux) > 4 else "",
            "is_active": True, "directory_visible": True}


def _ligne_bg(numero: str, libelle: str, montant: float) -> Dict[str, Any]:
    """Ligne de balance générale au format V1 (même forme que parcours_donnees_test) ; montant > 0 débiteur."""
    debit, credit = (montant, 0.0) if montant >= 0 else (0.0, -montant)
    return {"numero_compte": numero, "libelle": libelle, "debit_initial": debit, "credit_initial": credit,
            "debit_mvt": 0.0, "credit_mvt": 0.0, "debit_fin": debit, "credit_fin": credit,
            "solde_reel": montant, "solde": abs(montant), "sign_solde": "D" if montant >= 0 else "C"}


# Balance générale FICTIVE de l'exercice 2025 (montants en FCFA, > 0 débiteur, < 0 créditeur), équilibrée.
BALANCE_2025 = (
    ("101000", "Capital social", -10_000_000), ("106000", "Réserves", -2_000_000),
    ("162000", "Emprunts bancaires", -5_000_000),
    ("241000", "Matériel et outillage", 8_000_000), ("244100", "Mobilier de bureau", 2_000_000),
    ("284100", "Amortissements du matériel", -3_000_000), ("284410", "Amortissements du mobilier", -800_000),
    ("401100", "Fournisseurs", -3_000_000), ("409100", "Fournisseurs, avances versées", 200_000),
    ("411100", "Clients", 6_000_000), ("521100", "Banque", 10_500_000),
    ("601100", "Achats de marchandises", 20_000_000), ("621100", "Services extérieurs", 6_600_000),
    ("661100", "Rémunérations du personnel", 6_000_000), ("671100", "Intérêts des emprunts", 500_000),
    ("701100", "Ventes de marchandises", -36_000_000),
)


def balance_generale(annee: int) -> List[Dict[str, Any]]:
    """Balance N (2025) ou N-1 (2024 : 90 % des montants, toujours équilibrée)."""
    coef = 1.0 if annee == 2025 else 0.9
    return [_ligne_bg(n, l, round(m * coef)) for n, l, m in BALANCE_2025]


def _tiers(numero: str, libelle: str, solde: float) -> Dict[str, Any]:
    debit, credit = (solde, 0.0) if solde >= 0 else (0.0, -solde)
    return {"numero_compte": numero, "libelle_compte": libelle, "solde_ouverture_debit": 0, "solde_ouverture_credit": 0,
            "mouvement_debit": debit, "mouvement_credit": credit, "solde_final_debit": debit, "solde_final_credit": credit}


def clients_fictifs() -> List[Dict[str, Any]]:
    """
    Deux clients INVENTÉS. Le premier a des fichiers cohérents avec la
    balance (IPE sans écart) ; le second a un écart de 250 000 FCFA sur les
    fournisseurs (au-delà de la tolérance, Grille de vérification CAC-044)
    et pas de fichier des immobilisations (module non évaluable).
    """
    clients_aux = [_tiers("4111001", "CLIENT ALPHA (fictif)", 2_500_000), _tiers("4111002", "CLIENT BETA (fictif)", 2_000_000),
                   _tiers("4111003", "CLIENT GAMMA (fictif)", 1_500_000)]
    biens = [
        {"code_bien": "B001", "libelle_bien": "Chariot élévateur (fictif)", "numero_compte": "241000",
         "valeur_brute": 5_000_000, "amortissements_cumules": 2_000_000, "valeur_nette": 3_000_000},
        {"code_bien": "B002", "libelle_bien": "Compresseur (fictif)", "numero_compte": "241000",
         "valeur_brute": 3_000_000, "amortissements_cumules": 1_000_000, "valeur_nette": 2_000_000},
        {"code_bien": "B003", "libelle_bien": "Bureaux et armoires (fictif)", "numero_compte": "244100",
         "valeur_brute": 2_000_000, "amortissements_cumules": 800_000, "valeur_nette": 1_200_000},
    ]
    return [
        {"client": {"company_name": "SOCIÉTÉ EXEMPLE SARL", "legal_form": "SARL", "sector": "Commerce (fictif)",
                    "responsable_name": "M. Exemple", "responsable_function": "Gérant", "RCCM": "CI-FICTIF-0001"},
         "fichiers": {
             "auxiliaire_client": clients_aux,
             "auxiliaire_fournisseur": [_tiers("4011001", "FOURNISSEUR UN (fictif)", -1_800_000),
                                        _tiers("4011002", "FOURNISSEUR DEUX (fictif)", -1_200_000)],
             "immobilisations": biens,
         }},
        {"client": {"company_name": "DISTRIBUTION FICTIVE SA", "legal_form": "SA", "sector": "Distribution (fictif)",
                    "responsable_name": "Mme Démo", "responsable_function": "Directeur général", "RCCM": "CI-FICTIF-0002"},
         "fichiers": {
             "auxiliaire_client": clients_aux,
             "auxiliaire_fournisseur": [_tiers("4011001", "FOURNISSEUR UN (fictif)", -1_800_000),
                                        _tiers("4011002", "FOURNISSEUR DEUX (fictif)", -1_450_000)],
         }},
    ]


# --- Écritures (base de test seulement) ------------------------------------------------

def synchroniser_utilisateurs(db, db_source, supplementaires: List[Dict[str, Any]], nouveau_mot_de_passe: bool,
                              hacher) -> Dict[str, Any]:
    """Recopie l'identité des utilisateurs de db_source (lecture seule) ; mot de passe de test pour les nouveaux."""
    mot_de_passe = generer_mot_de_passe()
    rapport: Dict[str, Any] = {"crees": [], "mis_a_jour": 0, "desactives": [], "mot_de_passe": None}
    maintenant = datetime.now()

    voulus = [(identite(u), SOURCE_COPIE) for u in db_source["Personnel"].find({}) if u.get("email")]
    voulus += [(c, SOURCE_AJOUT) for c in supplementaires]
    emails = set()
    for ident, source in voulus:
        emails.add(ident["email"])
        existant = db["Personnel"].find_one({"email": ident["email"]})
        if existant:
            db["Personnel"].update_one({"_id": existant["_id"]}, {"$set": {**ident, "source_mode_test": source}})
            rapport["mis_a_jour"] += 1
        else:
            db["Personnel"].insert_one({**ident, "source_mode_test": source, "mot_de_passe": hacher(mot_de_passe),
                                        "login_attempts": 0, "created_at": maintenant})
            rapport["crees"].append(f"{ident.get('firstname', '')} {ident.get('lastname', '')} <{ident['email']}>".strip())

    for doc in db["Personnel"].find({"source_mode_test": SOURCE_COPIE, "is_active": True}):
        if doc["email"] not in emails:
            db["Personnel"].update_one({"_id": doc["_id"]}, {"$set": {"is_active": False}})
            rapport["desactives"].append(doc["email"])

    if nouveau_mot_de_passe:
        hache = hacher(mot_de_passe)
        db["Personnel"].update_many({}, {"$set": {"mot_de_passe": hache, "login_attempts": 0}})
    if rapport["crees"] or nouveau_mot_de_passe:
        rapport["mot_de_passe"] = mot_de_passe
    return rapport


def creer_donnees_fictives(db) -> List[str]:
    """Clients, missions 2025 et fichiers FICTIFS, s'ils n'existent pas déjà (marqueur donnees_fictives)."""
    if db["Client_db"].find_one(MARQUEUR):
        return []
    crees = []
    maintenant = datetime.now().isoformat()
    for jeu in clients_fictifs():
        client = {**MARQUEUR, **jeu["client"], "civility": "M", "address": "Plateau, Abidjan (fictif)",
                  "country": "Côte d'Ivoire", "referentiel": "SYSCOHADA", "creation_date": "2015-01-01"}
        client_id = str(db["Client_db"].insert_one(client).inserted_id)
        balances = [str(db["Balance"].insert_one({**MARQUEUR, "id_client": client_id, "annee_balance": a,
                                                  "balance": balance_generale(a)}).inserted_id) for a in (2025, 2024)]
        mission_id = str(db["Mission1"].insert_one({
            **MARQUEUR, "id_client": client_id, "annee_auditee": "2025",
            "date_debut": "2025-01-01", "date_fin": "2025-12-31",
            "date_debut_mandat": "2025-01-01", "date_fin_mandat": "2027-12-31",
            "balances": balances, "balance_variation": [], "grouping": [], "efi": {}, "materiality": [],
            "ipe": {"verrou_applicable": False},
        }).inserted_id)
        for type_fichier, lignes in jeu["fichiers"].items():
            db["Balance"].insert_one({**MARQUEUR, "id_client": client_id, "mission_id": mission_id, "annee_balance": "2025",
                                      "type": type_fichier, "actif": True, "version": 1, "date_import": maintenant,
                                      "nom_fichier": f"{type_fichier}_fictif.xlsx", "balance": lignes})
        crees.append(f"{jeu['client']['company_name']} : mission 2025, {len(jeu['fichiers'])} fichier(s) complémentaire(s)")
    return crees


def main() -> int:
    for flux in (sys.stdout, sys.stderr):
        flux.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Prépare la base du mode test (données fictives).")
    parser.add_argument("--compte", action="append", default=[], help="« Prénom;Nom;e-mail[;rôle;grade] » (répétable)")
    parser.add_argument("--nouveau-mot-de-passe", action="store_true")
    parser.add_argument("--reinitialiser", action="store_true")
    args = parser.parse_args()
    supplementaires = [compte_supplementaire(c) for c in args.compte]

    from app import create_app
    app, nom_config = create_app("test_reseau")
    with app.app_context():
        client_mongo = app.db_manager.client
        db = app.db_manager.get_db()
        verifier_base(db.name)
        source = app.config["MONGO_DB_SOURCE_UTILISATEURS"]
        if source == db.name:
            raise SystemExit("Refus : la base source des utilisateurs doit être différente de la base de test.")

        if args.reinitialiser:
            verifier_base(db.name)
            client_mongo.drop_database(db.name)
            db = client_mongo[BASE_RECETTE]
            app.db_manager.db = db
            print(f"Base {BASE_RECETTE} effacée.")

        from src.services.user_services import UserService
        from src.services import courriers_service

        rapport = synchroniser_utilisateurs(db, client_mongo[source], supplementaires,
                                            args.nouveau_mot_de_passe or args.reinitialiser, UserService.hash_password)
        actifs = db["Personnel"].count_documents({"is_active": True})
        print(f"Utilisateurs : {actifs} compte(s) actif(s) ; {len(rapport['crees'])} créé(s), "
              f"{len(rapport['desactives'])} désactivé(s).")
        for c in rapport["crees"]:
            print(f"  + {c}")
        for e in rapport["desactives"]:
            print(f"  - {e} (désactivé : absent ou inactif dans {source})")

        for ligne in creer_donnees_fictives(db):
            print(f"Données fictives créées : {ligne}")

        modeles = courriers_service.charger_modeles_cabinet()
        print(f"Lettres du cabinet : {sum(1 for m in modeles if m['action'] == 'charge')} chargée(s), "
              f"{sum(1 for m in modeles if m['action'] == 'deja_charge')} déjà présente(s).")

        if rapport["mot_de_passe"]:
            concernes = "TOUS les comptes" if (args.nouveau_mot_de_passe or args.reinitialiser) else "les comptes créés ci-dessus"
            print("=" * 70)
            print(f"MOT DE PASSE DE TEST pour {concernes} : {rapport['mot_de_passe']}")
            print("Affiché une seule fois : notez-le et donnez-le de vive voix. Il n'est enregistré nulle part en clair.")
            print("=" * 70)
    return 0


if __name__ == "__main__":
    sys.exit(main())
