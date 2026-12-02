"""
Mode test sur le réseau local : configuration isolée, client compilé servi
sans masquer l'API, données FICTIVES, recopie des utilisateurs sans leur mot
de passe. Base en mémoire, aucune connexion MongoDB.
"""
import copy

import pytest
from flask import Flask

import donnees_mode_test as donnees
from config import config
from src.utils import mode_test
from tests.test_circularisation_service import BaseFactice, CollectionFactice


# --- Configuration ---------------------------------------------------------------------

def test_configuration_test_reseau_isolee_et_sans_debug():
    c = config["test_reseau"]
    assert c.MONGO_DB_NAME == "cac_perform_recette" and c.MONGO_DB_SOURCE_UTILISATEURS == "cac_perform"
    assert c.DEBUG is False and c.MODE_TEST is True and c.MONGO_HOST == "localhost"


def test_configuration_par_defaut_inchangee():
    assert config["default"] is config["development"]
    assert config["development"].MONGO_DB_NAME == "cac_perform"
    assert not getattr(config["development"], "MODE_TEST", False)


# --- Client compilé servi par le même serveur ----------------------------------------------

@pytest.fixture
def dossier_client(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>application</html>", encoding="utf-8")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path.parent / "secret.txt").write_text("hors du dossier", encoding="utf-8")
    return tmp_path


def test_chemins_de_l_api_jamais_servis_comme_des_pages():
    for chemin in ("api/v1/clients", "api", "cors/client/afficher_clients/", "health", "/api/v1/inconnu"):
        assert mode_test.est_chemin_api(chemin), chemin
    for chemin in ("", "clients", "grouping-analyse/123", "connexion", "apiculture"):
        assert not mode_test.est_chemin_api(chemin), chemin


def test_fichier_a_servir(dossier_client):
    assert mode_test.fichier_a_servir(dossier_client, "assets/app.js") == "assets/app.js"
    assert mode_test.fichier_a_servir(dossier_client, "grouping-analyse/123") == "index.html"  # route Vue
    assert mode_test.fichier_a_servir(dossier_client, "") == "index.html"
    assert mode_test.fichier_a_servir(dossier_client, "../secret.txt") == "index.html"  # jamais hors du dossier
    assert mode_test.fichier_a_servir(dossier_client, "api/v1/inconnu") is None


def _app(mode, dossier=None):
    app = Flask(__name__)
    app.config["MODE_TEST"] = mode
    if dossier:
        app.config["DOSSIER_CLIENT"] = str(dossier)

    @app.route("/api/v1/clients/")
    def clients():
        return {"success": True}

    mode_test.enregistrer(app)
    return app.test_client()


def test_hors_mode_test_aucune_page_servie_et_environnement_normal(dossier_client):
    client = _app(False, dossier_client)
    assert client.get("/api/v1/environnement").get_json()["data"] == {"mode_test": False}
    assert client.get("/").status_code == 404
    assert client.get("/clients").status_code == 404


def test_en_mode_test_client_servi_sans_masquer_l_api(dossier_client):
    client = _app(True, dossier_client)
    assert client.get("/api/v1/environnement").get_json()["data"] == {"mode_test": True}
    accueil = client.get("/")
    assert accueil.status_code == 200 and b"application" in accueil.data
    assert accueil.headers["Cache-Control"] == "no-store"
    assert b"application" in client.get("/grouping-analyse/123?step=courriers").data
    assert client.get("/assets/app.js").data == b"console.log(1)"
    assert client.get("/api/v1/clients/").get_json() == {"success": True}
    assert client.get("/api/v1/inconnu").status_code == 404
    assert client.get("/cors/inconnu").status_code == 404


# --- Données fictives -------------------------------------------------------------------

def test_garde_fou_base():
    donnees.verifier_base("cac_perform_recette")
    for nom in ("cac_perform", "cac_perform_test", ""):
        with pytest.raises(SystemExit):
            donnees.verifier_base(nom)


def test_balances_fictives_equilibrees():
    for annee in (2025, 2024):
        lignes = donnees.balance_generale(annee)
        assert sum(l["debit_fin"] for l in lignes) == sum(l["credit_fin"] for l in lignes) > 0


def _solde_bg(numero):
    return next(l["solde_reel"] for l in donnees.balance_generale(2025) if l["numero_compte"] == numero)


def _total(lignes):
    return sum(l["solde_final_debit"] - l["solde_final_credit"] for l in lignes)


def test_premier_client_sans_ecart_second_avec_ecart_de_250000():
    exemple, distribution = donnees.clients_fictifs()
    assert _total(exemple["fichiers"]["auxiliaire_client"]) == _solde_bg("411100")
    assert _total(exemple["fichiers"]["auxiliaire_fournisseur"]) == _solde_bg("401100")
    brut = sum(b["valeur_brute"] for b in exemple["fichiers"]["immobilisations"])
    assert brut == _solde_bg("241000") + _solde_bg("244100")
    assert _total(distribution["fichiers"]["auxiliaire_fournisseur"]) - _solde_bg("401100") == -250_000
    assert "immobilisations" not in distribution["fichiers"]


def test_noms_inventes_marques_fictifs():
    for jeu in donnees.clients_fictifs():
        assert "FICTI" in jeu["client"]["company_name"] or "EXEMPLE" in jeu["client"]["company_name"]
        assert jeu["client"]["RCCM"].startswith("CI-FICTIF")
        for lignes in jeu["fichiers"].values():
            for l in lignes:
                assert "(fictif)" in (l.get("libelle_compte") or l.get("libelle_bien"))


class CollectionPlus(CollectionFactice):
    def update_many(self, filtre, maj):
        for d in self.docs:
            if self._correspond(d, filtre):
                d.update(copy.deepcopy(maj.get("$set", {})))


class BasePlus(BaseFactice):
    def __missing__(self, nom):
        self[nom] = CollectionPlus()
        return self[nom]


def test_donnees_fictives_creees_une_seule_fois():
    db = BasePlus()
    assert len(donnees.creer_donnees_fictives(db)) == 2
    assert donnees.creer_donnees_fictives(db) == []
    assert len(db["Client_db"].docs) == 2 and len(db["Mission1"].docs) == 2
    assert all(d["donnees_fictives"] for nom in ("Client_db", "Mission1", "Balance") for d in db[nom].docs)
    assert all(m["ipe"] == {"verrou_applicable": False} for m in db["Mission1"].docs)


# --- Utilisateurs : identité recopiée, jamais le mot de passe ------------------------------

def _source():
    source = BasePlus()
    for prenom, email, actif in (("Awa", "awa", True), ("Koffi", "koffi", True), ("Inès", "ines", False)):
        source["Personnel"].insert_one({
            "firstname": prenom, "lastname": "Test", "email": f"{email}@exemple.ci", "role": "Auditeur",
            "grade": "Assistant 1", "is_active": actif, "directory_visible": True,
            "mot_de_passe": "HASH-REEL", "last_login": "2026-11-01", "login_attempts": 2})
    return source


def hacher(mdp):
    return f"hash({mdp})"


def test_identite_sans_mot_de_passe():
    doc = _source()["Personnel"].docs[0]
    assert set(donnees.identite(doc)) <= set(donnees.CHAMPS_IDENTITE)
    assert not {"mot_de_passe", "last_login", "login_attempts"} & set(donnees.identite(doc))


def test_mot_de_passe_lisible():
    mdp = donnees.generer_mot_de_passe()
    assert len(mdp) == 14 and mdp.count("-") == 2
    assert not set(mdp.replace("-", "")) - set(donnees.ALPHABET_MOT_DE_PASSE)


def test_synchronisation_des_utilisateurs():
    db, source = BasePlus(), _source()
    ajout = donnees.compte_supplementaire("Moi;Même;moi@exemple.ci")
    rapport = donnees.synchroniser_utilisateurs(db, source, [ajout], False, hacher)
    assert len(rapport["crees"]) == 4 and rapport["mot_de_passe"]
    comptes = {d["email"]: d for d in db["Personnel"].docs}
    assert all(d["mot_de_passe"] == hacher(rapport["mot_de_passe"]) for d in comptes.values())  # jamais HASH-REEL
    assert comptes["ines@exemple.ci"]["is_active"] is False  # inactif à la source, inactif en test
    assert "last_login" not in comptes["awa@exemple.ci"]
    assert comptes["moi@exemple.ci"]["source_mode_test"] == "mode_test"

    # Relance : rien de créé, mots de passe conservés, pas de nouveau mot de passe affiché.
    db["Personnel"].update_one({"email": "awa@exemple.ci"}, {"$set": {"mot_de_passe": "hash(perso)"}})
    rapport = donnees.synchroniser_utilisateurs(db, source, [ajout], False, hacher)
    assert rapport["crees"] == [] and rapport["mot_de_passe"] is None
    assert next(d for d in db["Personnel"].docs if d["email"] == "awa@exemple.ci")["mot_de_passe"] == "hash(perso)"

    # Personne retirée de la base de travail : désactivée en test ; le compte ajouté ne l'est pas.
    source["Personnel"].docs = [d for d in source["Personnel"].docs if d["email"] != "koffi@exemple.ci"]
    rapport = donnees.synchroniser_utilisateurs(db, source, [ajout], False, hacher)
    assert rapport["desactives"] == ["koffi@exemple.ci"]
    assert next(d for d in db["Personnel"].docs if d["email"] == "moi@exemple.ci")["is_active"] is True

    # Nouveau mot de passe commun : tous les comptes.
    rapport = donnees.synchroniser_utilisateurs(db, source, [ajout], True, hacher)
    assert {d["mot_de_passe"] for d in db["Personnel"].docs} == {hacher(rapport["mot_de_passe"])}


def test_compte_supplementaire_format():
    assert donnees.compte_supplementaire("A;B;A.B@Exemple.ci;Manager;Manager 1") == {
        "firstname": "A", "lastname": "B", "email": "a.b@exemple.ci", "role": "Manager", "grade": "Manager 1",
        "is_active": True, "directory_visible": True}
    with pytest.raises(SystemExit):
        donnees.compte_supplementaire("A;B")
