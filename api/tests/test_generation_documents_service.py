"""
Moteur de génération des documents (docs/PLAN_generation_documents.md, lot 1) :
remplissage docxtpl, champs vides refusés, filigrane des modèles provisoires,
conversion PDF par LibreOffice, rangement versionné avec empreinte, et
validation d'un modèle. Modèles Word construits dans le test : données FICTIVES.
"""
import io
import zipfile

import pytest
from bson import ObjectId
from docx import Document

from src.services import courriers_service as courriers
from src.services import generation_documents_service as gen
from tests.test_circularisation_service import BaseFactice
from tests.test_courriers_service import GridFSFactice, base  # noqa: F401 (fixture)

COMMENTAIRE = "Modèle relu et approuvé par la direction"


def modele_word(*paragraphes: str, en_tete: str = "") -> bytes:
    document = Document()
    for p in paragraphes:
        document.add_paragraph(p)
    if en_tete:
        document.sections[0].header.paragraphs[0].text = en_tete
    flux = io.BytesIO()
    document.save(flux)
    return flux.getvalue()


def texte_word(docx: bytes) -> str:
    return "\n".join(p.text for p in Document(io.BytesIO(docx)).paragraphs)


MODELE = modele_word("Objet : confirmation du solde de {{ tiers_raison_sociale }}",
                     "Solde : {{ solde }} FCFA", en_tete="{{ entite }}")
VALEURS = {"tiers_raison_sociale": "FOURNISSEUR A & FILS", "solde": "600 000", "entite": "CLIENT FICTIF"}
CHAMPS = ["tiers_raison_sociale", "solde", "entite"]


# --- Fonctions pures ----------------------------------------------------------------

def test_remplissage_docxtpl_corps_et_en_tete():
    rempli = gen.remplir(MODELE, VALEURS)
    assert "confirmation du solde de FOURNISSEUR A & FILS" in texte_word(rempli)
    assert "Solde : 600 000 FCFA" in texte_word(rempli)
    assert Document(io.BytesIO(rempli)).sections[0].header.paragraphs[0].text == "CLIENT FICTIF"


def test_modele_mal_forme_ou_illisible():
    with pytest.raises(ValueError, match="balise mal formée"):
        gen.remplir(modele_word("Solde : {{ solde }"), VALEURS)
    with pytest.raises(ValueError, match="n'a pas pu être rempli"):
        gen.remplir(b"pas un docx", VALEURS)


def test_champs_vides_refuses_avec_la_liste():
    assert gen.champs_vides(CHAMPS, {**VALEURS, "solde": None, "entite": "  "}) == ["solde", "entite"]
    with pytest.raises(ValueError, match="Champs sans valeur : solde"):
        gen.produire(MODELE, {**VALEURS, "solde": ""}, CHAMPS, False, ["docx"], "C2_4011A")


def test_filigrane_et_mention_si_provisoire_seulement():
    (provisoire,) = gen.produire(MODELE, VALEURS, CHAMPS, True, ["docx"], "C2_4011A")
    (valide,) = gen.produire(MODELE, VALEURS, CHAMPS, False, ["docx"], "C2_4011A")
    assert gen.a_un_filigrane(provisoire["contenu"]) and not gen.a_un_filigrane(valide["contenu"])
    assert texte_word(provisoire["contenu"]).startswith(gen.MENTION_PROVISOIRE)
    assert gen.MENTION_PROVISOIRE not in texte_word(valide["contenu"])
    assert (provisoire["nom_fichier"], valide["nom_fichier"]) == ("C2_4011A_PROVISOIRE.docx", "C2_4011A.docx")
    # Le contenu rempli est conservé sous la mention.
    assert "FOURNISSEUR A & FILS" in texte_word(provisoire["contenu"])


def test_filigrane_dans_chaque_section_qui_a_son_en_tete():
    document = Document(io.BytesIO(MODELE))
    document.add_section()
    flux = io.BytesIO()
    document.save(flux)
    avec = gen.ajouter_filigrane(flux.getvalue())
    with zipfile.ZipFile(io.BytesIO(avec)) as archive:
        en_tetes = [n for n in archive.namelist() if n.startswith("word/header")]
        assert sum(gen.FILIGRANE.encode() in archive.read(n) for n in en_tetes) == 1  # section 2 : en-tête hérité


def test_format_inconnu_ou_absent():
    with pytest.raises(ValueError, match="au moins un format"):
        gen.produire(MODELE, VALEURS, CHAMPS, False, ["odt"], "x")


def test_pdf_refuse_si_libreoffice_absent(monkeypatch):
    monkeypatch.setattr(gen, "chemin_soffice", lambda: None)
    assert gen.pdf_disponible()["disponible"] is False
    with pytest.raises(ValueError, match="LibreOffice n'est pas installé"):
        gen.produire(MODELE, VALEURS, CHAMPS, False, ["docx", "pdf"], "x")


def test_chemin_soffice_variable_d_environnement(monkeypatch, tmp_path):
    faux = tmp_path / "soffice.exe"
    faux.write_bytes(b"")
    monkeypatch.setenv(gen.VARIABLE_SOFFICE, str(faux))
    assert gen.chemin_soffice() == str(faux)
    monkeypatch.setenv(gen.VARIABLE_SOFFICE, str(tmp_path / "absent.exe"))
    assert gen.chemin_soffice() is None


@pytest.mark.skipif(not gen.chemin_soffice(), reason="LibreOffice absent de ce poste : conversion PDF non testée")
def test_conversion_pdf_du_meme_fichier_word():
    docx_, pdf = gen.produire(MODELE, VALEURS, CHAMPS, True, ["docx", "pdf"], "C2_4011A")
    assert pdf["contenu"].startswith(b"%PDF")
    assert pdf["nom_fichier"] == "C2_4011A_PROVISOIRE.pdf"
    assert pdf["source_docx_empreinte"] == gen.empreinte(docx_["contenu"])


# --- Rangement et validation ----------------------------------------------------------

@pytest.fixture
def stockage(monkeypatch):
    db, fichiers = BaseFactice(), GridFSFactice()
    monkeypatch.setattr(gen, "_db", lambda: db)
    monkeypatch.setattr(gen, "_gridfs", lambda: fichiers)
    return db


def test_rangement_versionne_avec_empreinte_et_statut_fige(stockage):
    m = str(ObjectId())
    modele = {"id": "m1", "code": "C2", "version": 1, "statut": "provisoire"}
    fichiers = gen.produire(MODELE, VALEURS, CHAMPS, True, ["docx"], "C2_4011A")
    (v1,) = gen.ranger(m, "courrier", "fournisseurs:4011A", fichiers, modele, VALEURS, "Auditeur Test",
                       type_tiers="fournisseurs", numero="4011A")
    (v2,) = gen.ranger(m, "courrier", "fournisseurs:4011A", fichiers, {**modele, "statut": "valide"}, VALEURS,
                       "Auditeur Test", type_tiers="fournisseurs", numero="4011A")
    assert (v1["version"], v1["provisoire"], v2["version"], v2["provisoire"]) == (1, True, 2, False)
    assert v1["empreinte"] == gen.empreinte(fichiers[0]["contenu"]) and v1["genere_par"] == "Auditeur Test"
    assert stockage["CirDocument"].docs[0]["valeurs"] == VALEURS  # valeurs figées
    lu = gen.lire_fichier_document(m, v1["_id"])
    assert lu["contenu"] == fichiers[0]["contenu"] and lu["nom_fichier"] == "C2_4011A_PROVISOIRE.docx"
    with pytest.raises(ValueError, match="introuvable pour cette mission"):
        gen.lire_fichier_document(str(ObjectId()), v1["_id"])


def test_modele_importe_provisoire_puis_valide_sans_controle_de_role(base):  # noqa: F811
    m = base["mission_id"]
    etat = courriers.importer_modele(m, "C2", "c2.docx", MODELE, "Auditeur Test")
    c2 = next(x for x in etat["modeles"] if x["code"] == "C2")["actif"]
    assert (c2["statut"], c2["validation"]) == ("provisoire", None)
    with pytest.raises(ValueError, match="au moins 15 caractères"):
        courriers.valider_modele(m, c2["_id"], "trop court", "Manager Test")
    with pytest.raises(ValueError, match="utilisateur non identifié"):
        courriers.valider_modele(m, c2["_id"], COMMENTAIRE, None)
    etat = courriers.valider_modele(m, c2["_id"], COMMENTAIRE, "Manager Test")
    c2 = next(x for x in etat["modeles"] if x["code"] == "C2")["actif"]
    assert c2["statut"] == "valide"
    assert (c2["validation"]["par"], c2["validation"]["controle_role"]) == ("Manager Test", False)
    assert "validation sans contrôle de rôle" in base["db"]["CirJournal"].docs[-1]["detail"]
    with pytest.raises(ValueError, match="déjà validé"):
        courriers.valider_modele(m, c2["_id"], COMMENTAIRE, "Manager Test")
    # Nouvelle version : repart provisoire ; l'ancienne ne peut plus être validée.
    etat = courriers.importer_modele(m, "C2", "c2_v2.docx", MODELE, "Auditeur Test")
    assert next(x for x in etat["modeles"] if x["code"] == "C2")["actif"]["statut"] == "provisoire"
    with pytest.raises(ValueError, match="version active"):
        courriers.valider_modele(m, c2["_id"], COMMENTAIRE, "Manager Test")


def test_version_sans_statut_est_provisoire():
    assert courriers.statut_modele({"code": "C1", "version": 1}) == "provisoire"


def test_aucun_service_ne_sait_envoyer():
    """Garde-fou (plan §6) : aucun code d'envoi de courriel dans les services."""
    import pathlib
    services = pathlib.Path(gen.__file__).parent
    for fichier in services.glob("*.py"):
        texte = fichier.read_text(encoding="utf-8")
        assert "smtplib" not in texte and "email.mime" not in texte, fichier.name
