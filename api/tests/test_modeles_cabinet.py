"""
Modèles de lettres du cabinet convertis en docxtpl (docs/PLAN_modeles_cabinet.md,
lot A) : conversion reproductible, une balise par run, aucun repère manuel
restant, texte et mise en page inchangés hors balises, remplissage complet,
lignes facultatives retirées, liens e-mail vers l'adresse affichée.
Valeurs de remplissage FICTIVES.
"""
import io
import re
import zipfile
from pathlib import Path

import pytest
from docx import Document

import convertir_modeles_cabinet as conversion
from src.services import generation_documents_service as gen

COPIES = sorted(conversion.COPIES.glob("*.docx"))
PAR_COPIE = {conversion.nom_copie(code, t, v): (fichier, t, v) for fichier, code, t, v in conversion.MODELES}
BALISE = re.compile(r"\{\{[^}]*\}\}|\{%[^%]*%\}")
VALEURS = {
    "date_courrier": "16 novembre 2026", "date_cloture": "31 décembre 2025", "exercice": "2025",
    "reference_mission": "DEMO-2025-01", "tiers_numero": "4111A", "tiers_raison_sociale": "SOCIÉTÉ FICTIVE & FILS",
    "tiers_adresse": "Rue des Jardins, BP 123", "tiers_ville": "Abidjan", "tiers_adresse_postale": "Rue des Jardins, BP 123, Abidjan",
    "solde": "1 202 665 FCFA, solde débiteur", "chef_mission_email": "chef.mission@ycubeac.com",
    "associe_nom": "Madame Associée Fictive", "associe_email": "associe.fictif@ycubeac.com", "fonction_signataire": "Gérant",
}


def partie(docx: bytes, nom: str) -> str:
    return zipfile.ZipFile(io.BytesIO(docx)).read(nom).decode("utf-8")


def canonique(xml: str) -> bytes:
    """XML analysé puis réécrit (C14N) : ignore la forme de la déclaration et des guillemets."""
    from lxml import etree
    return etree.tostring(etree.fromstring(xml.encode("utf-8")), method="c14n")


def textes_w(docx: bytes):
    return re.findall(r"<w:t(?: [^>]*)?>([^<]*)</w:t>", partie(docx, "word/document.xml"))


def test_huit_copies_une_par_modele_et_variante():
    assert [c.name for c in COPIES] == sorted(PAR_COPIE)
    assert len(COPIES) == 8


@pytest.mark.parametrize("copie", COPIES, ids=lambda c: c.name)
def test_conversion_reproductible(copie, tmp_path):
    fichier, type_tiers, _ = PAR_COPIE[copie.name]
    cible = tmp_path / copie.name
    conversion.convertir(conversion.ORIGINAUX / fichier, type_tiers).save(str(cible))
    for nom in ("word/document.xml", "word/_rels/document.xml.rels", "word/styles.xml"):
        assert canonique(partie(cible.read_bytes(), nom)) == canonique(partie(copie.read_bytes(), nom)), nom


@pytest.mark.parametrize("copie", COPIES, ids=lambda c: c.name)
def test_chaque_balise_tient_dans_un_seul_run_et_aucun_repere_ne_reste(copie):
    textes = textes_w(copie.read_bytes())
    assert not [t for t in textes if t.count("{{") != t.count("}}") or t.count("{%") != t.count("%}")]
    assert not re.findall(r"…{2,}|\[[^\]]*\]|-{5,}", "".join(textes))


@pytest.mark.parametrize("copie", COPIES, ids=lambda c: c.name)
def test_texte_hors_balises_et_mise_en_page_inchanges(copie):
    fichier, type_tiers, _ = PAR_COPIE[copie.name]
    original = (conversion.ORIGINAUX / fichier).read_bytes()
    converti = copie.read_bytes()
    # Mise en page : styles, format de page et marges identiques.
    assert canonique(partie(converti, "word/styles.xml")) == canonique(partie(original, "word/styles.xml"))
    section = re.compile(r"<w:sectPr.*?</w:sectPr>", re.S)
    assert section.findall(partie(converti, "word/document.xml")) == section.findall(partie(original, "word/document.xml"))
    # Texte : seuls changent les paragraphes qui reçoivent une balise ; les lignes
    # ajoutées sous le destinataire (Clients, Fournisseurs) sont les seuls ajouts.
    avant = [p.text for p in Document(io.BytesIO(original)).paragraphs]
    apres = [p.text for p in Document(io.BytesIO(converti)).paragraphs]
    lignes_ajoutees = {"{%p if tiers_adresse %}", "{{ tiers_adresse }}", "{%p endif %}",
                       "{%p if tiers_ville %}", "{{ tiers_ville }}"}
    if type_tiers in conversion.DESTINATAIRE:
        restants = [t for t in apres if t not in lignes_ajoutees]
        assert len(apres) - len(restants) == 6
    else:  # Banques : « Adresse » et « Ville » deviennent des balises, rien n'est ajouté
        restants = apres
    assert len(restants) == len(avant)
    for a, b in zip(avant, restants):
        assert a == b or BALISE.search(b), (a, b)


@pytest.mark.parametrize("copie", COPIES, ids=lambda c: c.name)
def test_remplissage_complet_et_liens_vers_l_adresse_affichee(copie):
    _, _, variante = PAR_COPIE[copie.name]
    rempli = gen.remplir(copie.read_bytes(), VALEURS)
    xml = partie(rempli, "word/document.xml")
    assert "{{" not in xml and "{%" not in xml
    texte = "\n".join(p.text for p in Document(io.BytesIO(rempli)).paragraphs)
    assert "Abidjan, le 16 novembre 2026" in texte and "SOCIÉTÉ FICTIVE & FILS" in texte and "Le Gérant" in texte
    liens = re.findall(r'Target="mailto:([^"]*)"', partie(rempli, "word/_rels/document.xml.rels"))
    for adresse in liens:
        assert adresse in texte  # chaque lien pointe vers une adresse affichée
    assert "chef.mission@ycubeac.com" in liens
    assert ("associe.fictif@ycubeac.com" if variante == "EC" else "georges.yaoyao@ycubeac.com") in liens
    assert not [a for a in liens if "ci.gt.com" in a]


def test_lignes_adresse_et_ville_retirees_si_vides():
    clients = conversion.COPIES / "C1_clients_CAC.docx"
    plein = [p.text for p in Document(io.BytesIO(gen.remplir(clients.read_bytes(), VALEURS))).paragraphs]
    vide = [p.text for p in Document(io.BytesIO(gen.remplir(clients.read_bytes(),
                                                            {**VALEURS, "tiers_adresse": "", "tiers_ville": None}))).paragraphs]
    i = plein.index("Monsieur le Directeur général de SOCIÉTÉ FICTIVE & FILS")
    assert plein[i + 1:i + 3] == ["Rue des Jardins, BP 123", "Abidjan"]
    j = vide.index("Monsieur le Directeur général de SOCIÉTÉ FICTIVE & FILS")
    assert len(plein) - len(vide) == 2 and vide[j + 1] == plein[i + 3]


def test_solde_et_exercice():
    clients = gen.remplir((conversion.COPIES / "C1_clients_EC.docx").read_bytes(), VALEURS)
    # « : » précédé d'une espace insécable, comme dans l'original.
    assert "Solde au 31 décembre 2025 : 1 202 665 FCFA, solde débiteur" in [p.text for p in Document(io.BytesIO(clients)).paragraphs]
    fournisseurs = gen.remplir((conversion.COPIES / "C2_fournisseurs_CAC.docx").read_bytes(), VALEURS)
    assert any("clôture de l’exercice 2025" in p.text for p in Document(io.BytesIO(fournisseurs)).paragraphs)


def test_originaux_jamais_modifies_par_la_conversion(tmp_path, monkeypatch):
    empreintes = {f.name: gen.empreinte(f.read_bytes()) for f in conversion.ORIGINAUX.glob("*.docx")}
    monkeypatch.setattr(conversion, "COPIES", tmp_path)
    assert conversion.main() == 0
    assert {f.name: gen.empreinte(f.read_bytes()) for f in conversion.ORIGINAUX.glob("*.docx")} == empreintes
    assert len(list(tmp_path.glob("*.docx"))) == 8
