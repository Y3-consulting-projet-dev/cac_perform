"""
Circularisation, sous-lot b : bibliothèque de modèles (champs détectés,
versions), annuaire des coordonnées (versions, état des tiers), valeurs de
fusion. Données FICTIVES, base et GridFS en mémoire.
"""
import io
import zipfile

import pytest
from bson import ObjectId

from src.services import circularisation_service as cir
from src.services import courriers_service as courriers
from tests.test_circularisation_service import BaseFactice

MOTIF = "Solde significatif au regard de la population"


def docx(texte_xml: str, en_tete: str = "") -> bytes:
    flux = io.BytesIO()
    with zipfile.ZipFile(flux, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", f"<w:document><w:body>{texte_xml}</w:body></w:document>")
        if en_tete:
            z.writestr("word/header1.xml", f"<w:hdr>{en_tete}</w:hdr>")
    return flux.getvalue()


# Word découpe souvent un champ en plusieurs morceaux de texte.
MODELE = docx(
    "<w:p><w:r><w:t>Objet : confirmation de solde de </w:t></w:r><w:r><w:t>{{ ti</w:t></w:r>"
    "<w:r><w:t>ers_raison_sociale }}</w:t></w:r></w:p>"
    "<w:p><w:r><w:t>Solde : {{solde}} FCFA, réponse à {{ adresse_retour }} · {{ solde }}</w:t></w:r></w:p>",
    en_tete="<w:p><w:r><w:t>{{ entite }}</w:t></w:r></w:p>",
)


def test_champs_detectes_meme_decoupes_par_word():
    assert courriers.champs_du_modele(MODELE) == ["tiers_raison_sociale", "solde", "adresse_retour", "entite"]


def test_fichier_qui_n_est_pas_un_docx():
    with pytest.raises(ValueError, match="pas un document Word"):
        courriers.champs_du_modele(b"pas un zip")
    flux = io.BytesIO()
    with zipfile.ZipFile(flux, "w") as z:
        z.writestr("autre.xml", "<a/>")
    with pytest.raises(ValueError, match="pas un document Word"):
        courriers.champs_du_modele(flux.getvalue())


def test_etat_des_tiers():
    assert courriers.etat_tiers(None) == "coordonnees_manquantes"
    assert courriers.etat_tiers({"adresse": "BP 1 Abidjan"}) == "courriel_manquant"
    assert courriers.etat_tiers({"courriel": "compta@tiers.ci"}) == "pret"


class GridFSFactice:
    def __init__(self):
        self.fichiers = {}

    def put(self, contenu, **meta):
        i = ObjectId()
        self.fichiers[i] = (contenu, meta)
        return i

    def get(self, i):
        return io.BytesIO(self.fichiers[i][0])


@pytest.fixture
def base(monkeypatch):
    db = BaseFactice()
    mission_id, client_id = ObjectId(), ObjectId()
    db["Client_db"].insert_one({"_id": client_id, "company_name": "CLIENT FICTIF", "address": "Plateau, Abidjan"})
    db["Mission1"].insert_one({"_id": mission_id, "id_client": str(client_id), "annee_auditee": "2025"})
    fichier_id = ObjectId()
    db["Balance"].insert_one({"_id": fichier_id, "mission_id": str(mission_id), "type": "auxiliaire_fournisseur",
                              "nom_fichier": "aux_frs.xlsx", "version": 1, "date_import": "2026-10-15T10:00:00",
                              "balance": [{"numero_compte": "4011A", "libelle_compte": "FOURNISSEUR A",
                                           "solde_final_debit": 0, "solde_final_credit": 600_000},
                                          {"numero_compte": "4011B", "libelle_compte": "FOURNISSEUR B",
                                           "solde_final_debit": 0, "solde_final_credit": 10_000}]})
    stockage = GridFSFactice()
    for module in (cir, courriers):
        monkeypatch.setattr(module, "_db", lambda: db)
    monkeypatch.setattr(courriers, "_gridfs", lambda: stockage)
    monkeypatch.setattr(cir, "_fichier_actif", lambda m, t: {"_id": str(fichier_id), "nom_fichier": "aux_frs.xlsx",
                                                              "version": 1} if t == "auxiliaire_fournisseur" else None)
    monkeypatch.setattr(cir, "_etat_ipe", lambda m: {"statut_affiche": "valide"})
    m = str(mission_id)
    cir.constituer_population(m, "fournisseurs", "Auditeur Test")
    cir.decider_tiers(m, "fournisseurs", "4011A", True, MOTIF, "Auditeur Test")
    return {"db": db, "mission_id": m, "client_id": str(client_id), "stockage": stockage}


def test_tiers_retenus_avec_etat_et_valeurs_de_fusion(base):
    etat = courriers.lire_courriers(base["mission_id"])
    (groupe,) = etat["groupes"]
    assert groupe["code_modele"] == "C2"
    (tiers,) = groupe["tiers"]  # 4011B non retenu : absent
    assert tiers["etat"] == "coordonnees_manquantes"
    assert tiers["valeurs"]["tiers_raison_sociale"] == "FOURNISSEUR A"  # libellé de la balance à défaut d'annuaire
    assert tiers["valeurs"]["solde"] == -600_000
    assert tiers["valeurs"]["entite"] == "CLIENT FICTIF" and tiers["valeurs"]["adresse_entite"] == "Plateau, Abidjan"
    assert etat["generation_disponible"] is False


def test_coordonnees_versionnees_dans_l_annuaire_du_client(base):
    m = base["mission_id"]
    with pytest.raises(ValueError, match="au moins une adresse"):
        courriers.enregistrer_coordonnees(m, "fournisseurs", "4011A", {"contact": "M. X"}, "Auditeur Test")
    with pytest.raises(ValueError, match="courriel invalide"):
        courriers.enregistrer_coordonnees(m, "fournisseurs", "4011A", {"courriel": "pas-un-courriel"}, "Auditeur Test")
    with pytest.raises(ValueError, match="absent de la population"):
        courriers.enregistrer_coordonnees(m, "fournisseurs", "9999", {"adresse": "BP 1"}, "Auditeur Test")
    with pytest.raises(ValueError, match="utilisateur non identifié"):
        courriers.enregistrer_coordonnees(m, "fournisseurs", "4011A", {"adresse": "BP 1"}, None)

    etat = courriers.enregistrer_coordonnees(m, "fournisseurs", "4011A", {"adresse": "BP 1 Abidjan"}, "Auditeur Test")
    assert etat["groupes"][0]["tiers"][0]["etat"] == "courriel_manquant"
    with pytest.raises(ValueError, match="Aucune modification"):
        courriers.enregistrer_coordonnees(m, "fournisseurs", "4011A", {"adresse": "BP 1 Abidjan"}, "Auditeur Test")
    etat = courriers.enregistrer_coordonnees(m, "fournisseurs", "4011A",
                                             {"adresse": "BP 1 Abidjan", "courriel": "compta@a.ci"}, "Auditeur Test")
    tiers = etat["groupes"][0]["tiers"][0]
    assert (tiers["etat"], tiers["coordonnees"]["version"]) == ("pret", 2)
    docs = base["db"]["CirCoordonnees"].docs
    assert [d["actif"] for d in docs] == [False, True]
    assert all(d["id_client"] == base["client_id"] for d in docs)
    assert base["db"]["CirJournal"].docs[-1]["module"] == "Courriers"


def test_import_de_modele_versionne(base):
    m = base["mission_id"]
    with pytest.raises(ValueError, match="Modèle inconnu"):
        courriers.importer_modele(m, "C9", "modele.docx", MODELE, "Auditeur Test")
    with pytest.raises(ValueError, match="Format attendu"):
        courriers.importer_modele(m, "C2", "modele.pdf", MODELE, "Auditeur Test")
    etat = courriers.importer_modele(m, "C2", "c2_v1.docx", MODELE, "Auditeur Test")
    c2 = next(x for x in etat["modeles"] if x["code"] == "C2")["actif"]
    assert (c2["version"], c2["champs_inconnus"]) == (1, ["adresse_retour"])
    etat = courriers.importer_modele(m, "C2", "c2_v2.docx", docx("<w:t>{{ entite }}</w:t>"), "Auditeur Test")
    c2 = next(x for x in etat["modeles"] if x["code"] == "C2")["actif"]
    assert (c2["version"], c2["champs"], c2["champs_inconnus"]) == (2, ["entite"], [])
    assert [d["actif"] for d in base["db"]["CirModele"].docs] == [False, True]
    fichier = courriers.lire_fichier_modele(c2["_id"])
    assert fichier["nom_fichier"] == "c2_v2.docx" and courriers.champs_du_modele(fichier["contenu"]) == ["entite"]
    assert "dont inconnus : adresse_retour" in base["db"]["CirJournal"].docs[-2]["detail"]


def test_paragraphes_pour_l_apercu():
    contenu = docx("<w:p><w:r><w:t>Objet : confirmation</w:t></w:r></w:p><w:p></w:p><w:p></w:p>"
                   "<w:p><w:r><w:t>Solde :</w:t></w:r><w:r><w:tab/><w:t>{{ solde }} &amp; plus</w:t></w:r></w:p><w:p></w:p>")
    assert courriers.paragraphes_du_modele(contenu) == ["Objet : confirmation", "", "Solde : {{ solde }} & plus"]


# --- Modèles du cabinet : chargement en base (lot A, commit b48c555) -----------

def _modele_test(base, code):
    """Version importée avant le chargement : sans variante, comme le fichier de test réel."""
    i = ObjectId()
    base["db"]["CirModele"].insert_one({
        "_id": i, "code": code, "type_tiers": "clients", "version": 1, "actif": True, "nom_fichier": "essai.docx",
        "fichier_id": ObjectId(), "champs": [], "paragraphes": [], "importe_par": "Auditeur Test",
        "importe_le": "2026-10-22T15:49:48+00:00", "mission_id": base["mission_id"], "statut": "valide",
        "validation": {"par": "Auditeur Test", "commentaire": "Validation de test sans valeur"},
    })
    return str(i)


def test_les_8_modeles_du_cabinet_sont_dans_le_depot():
    assert len(courriers.MODELES_CABINET) == 8
    assert {(c, v) for c, v, _ in courriers.MODELES_CABINET} == {
        (c, v) for c in ("C1", "C2", "C3", "C5") for v in ("CAC", "EC")}
    for _, _, nom in courriers.MODELES_CABINET:
        assert (courriers.DOSSIER_MODELES_CABINET / nom).is_file()
    assert courriers.VARIANTE_PAR_DEFAUT == "CAC"


def test_chargement_des_modeles_du_cabinet_provisoires_dans_gridfs(base):
    rapport = courriers.charger_modeles_cabinet()
    assert [l["action"] for l in rapport] == ["charge"] * 8
    docs = base["db"]["CirModele"].docs
    assert len(docs) == 8 and len(base["stockage"].fichiers) == 8
    for d in docs:
        assert d["actif"] is True and d["statut"] == "provisoire" and d["validation"] is None
        assert d["importe_par"] == "Chargement des modèles du cabinet" and d["mission_id"] is None
        assert d["origine"] == {"type": "depot", "chemin": f"api/src/modeles/courriers/{d['nom_fichier']}"}
        assert len(d["empreinte"]) == 64 and d["version"] == 1
        assert base["stockage"].fichiers[d["fichier_id"]][1]["nature"] == "modele_courrier"
    assert {d["variante"] for d in docs} == {"CAC", "EC"}
    assert all(d["champs"] for d in docs)  # champs de fusion du lot A détectés


def test_chargement_idempotent_aucun_doublon(base):
    courriers.charger_modeles_cabinet()
    rapport = courriers.charger_modeles_cabinet()
    assert [l["action"] for l in rapport] == ["deja_charge"] * 8
    assert len(base["db"]["CirModele"].docs) == 8 and len(base["stockage"].fichiers) == 8


def test_seule_la_variante_cac_est_proposee_c4_reste_a_importer(base):
    courriers.charger_modeles_cabinet()
    etat = courriers.lire_courriers(base["mission_id"])
    par_code = {m["code"]: m["actif"] for m in etat["modeles"]}
    assert {c: (a or {}).get("nom_fichier") for c, a in par_code.items()} == {
        "C1": "C1_clients_CAC.docx", "C2": "C2_fournisseurs_CAC.docx", "C3": "C3_avocats_CAC.docx",
        "C4": None, "C5": "C5_banques_CAC.docx"}
    assert par_code["C1"]["variante"] == "CAC" and par_code["C1"]["origine"] == "depot"
    assert etat["variante"] == {"utilisee": "CAC", "provisoire": True}


def test_fichier_de_test_marque_desactive_et_conserve(base):
    test_c1 = _modele_test(base, "C1")
    assert courriers.marquer_test([test_c1])[0]["action"] == "marque_test"
    assert courriers.marquer_test([test_c1])[0]["action"] == "deja_marque_test"
    rapport = courriers.charger_modeles_cabinet()
    c1_cac = next(l for l in rapport if (l["code"], l["variante"]) == ("C1", "CAC"))
    assert c1_cac["version"] == 2 and c1_cac["archives"] == []  # déjà inactif : pas archivé une seconde fois
    ancien = next(d for d in base["db"]["CirModele"].docs if str(d["_id"]) == test_c1)
    assert ancien["actif"] is False and ancien["test"] is True
    assert ancien["validation"]["commentaire"] == "Validation de test sans valeur"  # historique conservé
    actif = next(m for m in courriers.lire_courriers(base["mission_id"])["modeles"] if m["code"] == "C1")["actif"]
    assert actif["nom_fichier"] == "C1_clients_CAC.docx" and actif["statut"] == "provisoire"


def test_marquer_test_identifiant_inconnu_rien_ecrit(base):
    test_c1 = _modele_test(base, "C1")
    with pytest.raises(ValueError, match="Modèle introuvable"):
        courriers.marquer_test([test_c1, str(ObjectId())])
    assert not base["db"]["CirModele"].docs[0].get("test")


def test_version_sans_variante_active_archivee_au_chargement(base):
    ancien_c2 = _modele_test(base, "C2")
    rapport = courriers.charger_modeles_cabinet()
    c2_cac = next(l for l in rapport if (l["code"], l["variante"]) == ("C2", "CAC"))
    assert c2_cac["archives"] == [ancien_c2]
    ancien = next(d for d in base["db"]["CirModele"].docs if str(d["_id"]) == ancien_c2)
    assert ancien["actif"] is False and not ancien.get("test")


def test_import_manuel_apres_chargement_non_ecrase_par_une_relance(base):
    courriers.charger_modeles_cabinet()
    courriers.importer_modele(base["mission_id"], "C2", "c2_maison.docx", MODELE, "Auditeur Test")
    courriers.charger_modeles_cabinet()
    actif = next(m for m in courriers.lire_courriers(base["mission_id"])["modeles"] if m["code"] == "C2")["actif"]
    assert (actif["nom_fichier"], actif["version"], actif["variante"]) == ("c2_maison.docx", 2, "CAC")


# --- Aperçu rendu par docxtpl : identique au Word généré (valeurs FICTIVES) -----

def _modele_cabinet(nom):
    return (courriers.DOSSIER_MODELES_CABINET / nom).read_bytes()


def _texte(paragraphes):
    """Texte de l'aperçu, marques retirées (valeur -> son texte, champ manquant -> « [champ manquant] »)."""
    return ["".join(m.get("texte") or m.get("valeur") or f"[{m['manquant']} manquant]" for m in p) for p in paragraphes]


def test_apercu_identique_au_word_genere_pour_les_8_lettres():
    from src.services import generation_documents_service as gen
    from tests.test_modeles_cabinet import VALEURS
    for _, _, nom in courriers.MODELES_CABINET:
        modele = _modele_cabinet(nom)
        for provisoire in (False, True):
            attendu = gen.remplir(modele, VALEURS)
            attendu = gen.ajouter_filigrane(attendu) if provisoire else attendu
            apercu = gen.rendre_apercu(modele, VALEURS, provisoire)
            paragraphes = [gen.segments(p) for p in courriers.paragraphes_du_modele(apercu)]
            assert _texte(paragraphes) == courriers.paragraphes_du_modele(attendu), nom
            assert not any("manquant" in m for p in paragraphes for m in p), nom


def test_apercu_conditions_comme_le_word_et_champ_manquant_signale():
    from src.services import generation_documents_service as gen
    from tests.test_modeles_cabinet import VALEURS
    modele = _modele_cabinet("C2_fournisseurs_CAC.docx")
    valeurs = {**VALEURS, "tiers_ville": None, "date_cloture": ""}
    texte = _texte([gen.segments(p) for p in courriers.paragraphes_du_modele(gen.rendre_apercu(modele, valeurs, False))])
    assert not any("{%" in p or "%}" in p for p in texte)  # balises de condition interprétées
    assert not any(p.strip() == "[tiers_ville manquant]" for p in texte)  # condition fausse : ligne retirée, comme le Word
    assert any("[date_cloture manquant]" in p for p in texte)  # champ affiché sans valeur : signalé
    genere = courriers.paragraphes_du_modele(gen.remplir(modele, valeurs))
    assert len(genere) == len(texte)  # mêmes paragraphes que le Word rempli avec les mêmes valeurs


def test_segments_valeur_et_manquant():
    from src.services import generation_documents_service as gen
    texte = f"Le {gen.DEBUT_VALEUR}1 mars{gen.FIN_VALEUR}, réf. {gen.DEBUT_MANQUANT}reference_mission{gen.FIN_MANQUANT}."
    assert gen.segments(texte) == [{"texte": "Le "}, {"valeur": "1 mars"}, {"texte": ", réf. "},
                                   {"manquant": "reference_mission"}, {"texte": "."}]


def test_apercu_courrier_d_un_tiers_retenu(base):
    courriers.charger_modeles_cabinet()
    m = base["mission_id"]
    courriers.enregistrer_coordonnees(m, "fournisseurs", "4011A", {"adresse": "BP 1 Abidjan"}, "Auditeur Test")
    apercu = courriers.apercu_courrier(m, "fournisseurs", "4011A")
    assert apercu["modele"]["nom_fichier"] == "C2_fournisseurs_CAC.docx" and apercu["provisoire"] is True
    texte = _texte(apercu["paragraphes"])
    assert texte[0].startswith("MODÈLE PROVISOIRE")  # même mention que le Word généré
    assert "FOURNISSEUR A," in texte and "BP 1 Abidjan" in texte
    assert "date_courrier" in apercu["champs_manquants"] and "tiers_ville" not in apercu["champs_manquants"]
    assert "tiers_ville" in apercu["champs_sans_valeur"]  # la génération le refuserait encore
    with pytest.raises(ValueError, match="non retenu"):
        courriers.apercu_courrier(m, "fournisseurs", "4011B")


def test_apercu_sans_modele_actif(base):
    with pytest.raises(ValueError, match="Modèle C2 à importer"):
        courriers.apercu_courrier(base["mission_id"], "fournisseurs", "4011A")
