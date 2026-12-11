"""
Format standard des balances auxiliaires (clients et fournisseurs), défini
le 11/12/2026 : 5 colonnes, dans cet ordre — N° de compte, Libellé,
Mouvement débit, Mouvement crédit, Solde (positif = débiteur, négatif =
créditeur). Pas de colonnes d'ouverture. Le rapprochement IPE n'utilise que
la colonne Solde.

Données FICTIVES : fichiers construits en mémoire, ou exemples de
tests/fixtures/ (generer_exemples_auxiliaire_standard.py).
"""
import io
from pathlib import Path

import openpyxl
import pytest
from werkzeug.datastructures import FileStorage

from src.services import balance_auxiliaire_service as aux_service
from src.services import circularisation_service
from src.services import controle_preliminaire_service as cp_service
from src.services import fichiers_complementaires_service as fc_service
from src.services import mapping_apercu_service as apercu_service
from src.services import rapprochement_ipe_service as ipe
from src.services import verification_fichier_service as verif
from src.services import verrou_ipe_service
from tests.conftest import ENTETES_Y3

FIXTURES = Path(__file__).resolve().parent / "fixtures"
ENTETES_STANDARD = ["N° de compte", "Libellé", "Mouvement débit", "Mouvement crédit", "Solde"]


def _classeur(entetes, lignes, nom="aux.xlsx", titres=()):
    wb = openpyxl.Workbook()
    ws = wb.active
    for titre in titres:
        ws.append([titre])
    ws.append(entetes)
    for ligne in lignes:
        ws.append(list(ligne))
    tampon = io.BytesIO()
    wb.save(tampon)
    tampon.seek(0)
    return FileStorage(stream=tampon, filename=nom)


def _exemple(nom):
    return FileStorage(stream=io.BytesIO((FIXTURES / nom).read_bytes()), filename=nom)


LIGNES = [
    ("4111001", "Client fictif A", 1000, 400, 600),
    ("4111002", "Client fictif B", 0, 250, -250),
]


# --- Reconnaissance par les intitulés ------------------------------------------

@pytest.mark.parametrize("champ, intitules", list(apercu_service.ENTETES_AUXILIAIRE_STANDARD.items()))
def test_chaque_intitule_accepte_est_reconnu(champ, intitules):
    index = apercu_service.CHAMPS_AUXILIAIRE_STANDARD.index(champ)
    for intitule in intitules:
        entetes = list(ENTETES_STANDARD)
        entetes[index] = intitule
        analyse = apercu_service.analyser_format_auxiliaire(_classeur(entetes, LIGNES))
        assert analyse["format"] == "auxiliaire_standard", intitule
        assert analyse["lecture"] == "entetes", intitule
        assert analyse["positions"][champ] == index
        assert analyse["alertes"] == []


def test_intitules_sans_majuscules_accents_ni_espaces():
    entetes = ["  n° DE compte ", "LIBELLE", "mouvement debit", "MVT  CRÉDIT", "solde_final"]
    analyse = apercu_service.analyser_format_auxiliaire(_classeur(entetes, LIGNES))
    assert analyse["format"] == "auxiliaire_standard"
    assert analyse["lecture"] == "entetes"
    assert "Format standard à 5 colonnes reconnu." in analyse["informations"]


def test_colonnes_dans_le_desordre_lues_par_leur_nom():
    entetes = ["Solde", "Crédit", "Compte", "Débit", "Intitulé"]
    lignes = [(600, 400, "4111001", 1000, "Client fictif A")]
    fichier = _classeur(entetes, lignes)
    analyse = apercu_service.analyser_format_auxiliaire(fichier)
    assert analyse["lecture"] == "entetes"
    fichier.stream.seek(0)
    ligne = apercu_service.lire_lignes_selon_mapping(fichier, analyse["mapping"], analyse["positions"])[0]
    assert ligne["numero_compte"] == "4111001"
    assert ligne["libelle_compte"] == "Client fictif A"
    assert (ligne["mouvement_debit"], ligne["mouvement_credit"], ligne["solde"]) == (1000.0, 400.0, 600.0)


def test_lignes_de_titre_avant_l_entete():
    fichier = _classeur(ENTETES_STANDARD, LIGNES, titres=["BALANCE AUXILIAIRE CLIENTS"])
    analyse = apercu_service.analyser_format_auxiliaire(fichier)
    assert analyse["format"] == "auxiliaire_standard"
    assert analyse["ligne_entete"] == 2


def test_colonne_supplementaire_ignoree_et_signalee():
    entetes = ENTETES_STANDARD + ["Commentaire"]
    lignes = [l + ("à voir",) for l in LIGNES]
    analyse = apercu_service.analyser_format_auxiliaire(_classeur(entetes, lignes))
    assert analyse["format"] == "auxiliaire_standard"
    assert analyse["colonnes_ignorees"] == ["Commentaire"]
    assert "Colonnes ignorées : Commentaire." in analyse["informations"]


# --- Lecture par position -------------------------------------------------------

def test_cinq_colonnes_non_reconnues_lues_par_position_avec_alerte():
    entetes = ["Code", "Nom", "Total D", "Total C", "Net"]
    fichier = _classeur(entetes, LIGNES)
    analyse = apercu_service.analyser_format_auxiliaire(fichier)
    assert analyse["format"] == "auxiliaire_standard"
    assert analyse["lecture"] == "position"
    assert analyse["positions"] == {
        "numero_compte": 0, "libelle_compte": 1, "mouvement_debit": 2, "mouvement_credit": 3, "solde": 4,
    }
    assert [a["code"] for a in analyse["alertes"]] == ["lecture_par_position"]
    assert "lues par position" in analyse["alertes"][0]["message"]
    fichier.stream.seek(0)
    lignes = apercu_service.lire_lignes_selon_mapping(fichier, analyse["mapping"], analyse["positions"])
    assert [l["solde"] for l in lignes] == [600.0, -250.0]


def test_intitule_en_double_lu_par_position():
    # Deux colonnes « Débit » : ambigu par les noms -> lecture par position.
    entetes = ["Compte", "Libellé", "Débit", "Débit", "Solde"]
    analyse = apercu_service.analyser_format_auxiliaire(_classeur(entetes, LIGNES))
    assert analyse["lecture"] == "position"


# --- Refus -----------------------------------------------------------------------

def test_quatre_colonnes_refusees_avec_le_rappel_des_cinq_colonnes():
    fichier = _classeur(["Compte", "Libellé", "Débit", "Crédit"], [("4111001", "Client fictif A", 1000, 400)])
    analyse = apercu_service.analyser_format_auxiliaire(fichier)
    assert analyse["format"] is None
    message = apercu_service.message_refus_format_auxiliaire(analyse["colonnes_detectees"])
    assert message.startswith("Format de balance auxiliaire non reconnu.")
    assert "N° de compte, Libellé, Mouvement débit, Mouvement crédit, Solde" in message
    assert "positif = débiteur, négatif = créditeur" in message
    assert message.endswith("Colonnes lues : Compte, Libellé, Débit, Crédit.")


def test_ancien_format_a_montant_unique_refuse_a_l_import():
    # 3 colonnes compte/libellé/montant : accepté avant le 11/12/2026, refusé désormais.
    fichier = _classeur(["Compte", "Libellé", "Montant"], [("4111001", "Client fictif A", 600)])
    with pytest.raises(ValueError, match="Format de balance auxiliaire non reconnu"):
        aux_service._resoudre_mapping(fichier, "c1", None, None)


def test_verification_avant_import_refuse_le_meme_fichier():
    fichier = _classeur(["Compte", "Libellé", "Débit", "Crédit"], [("4111001", "Client fictif A", 1000, 400)])
    with pytest.raises(ValueError, match="Le fichier doit comporter 5 colonnes"):
        verif.verifier_fichier(fichier, "auxiliaire_client", "2025")


# --- Ancien format Y3 et autres fichiers inchangés --------------------------------

def test_ancien_format_y3_reste_lisible(classeur_balance_auxiliaire_fictif):
    analyse = apercu_service.analyser_format_auxiliaire(classeur_balance_auxiliaire_fictif)
    assert analyse["format"] == "balance_auxiliaire_detaillee"
    assert analyse["positions"] is None
    assert analyse["mapping"]["solde_final_debit"] == "SOLDE_FINAL_DEBIT"
    assert analyse["informations"] == ["Ancien format (balance auxiliaire Y3) reconnu."]


def test_detection_generale_inchangee_pour_un_fichier_standard():
    # Balance générale et immobilisations n'utilisent pas la détection
    # standard : l'aperçu générique ne propose jamais « auxiliaire_standard ».
    apercu = apercu_service.generer_apercu_mapping(_classeur(ENTETES_STANDARD, LIGNES))
    assert apercu["format_propose"] == "inconnu"


def test_verification_y3_sans_alerte_de_format():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(ENTETES_Y3)
    ws.append(["E1", "411001", "TIERS FICTIF", 0, 0, 100, 0, 100, 0, 100, 0])
    tampon = io.BytesIO()
    wb.save(tampon)
    tampon.seek(0)
    resultat = verif.verifier_fichier(FileStorage(stream=tampon, filename="clients_2025.xlsx"), "auxiliaire_client", "2025")
    assert resultat["alertes"] == []
    assert "Ancien format (balance auxiliaire Y3) reconnu." in resultat["informations"]


# --- Soldes non numériques --------------------------------------------------------

LIGNES_SOLDE_TEXTE = [
    ("4111001", "Client fictif A", 1000, 400, 600),
    ("4111002", "Client fictif B", 0, 250, "1 234,50"),
    ("4111003", "Client fictif C", 0, 0, None),
]


def test_solde_texte_jamais_converti():
    fichier = _classeur(ENTETES_STANDARD, LIGNES_SOLDE_TEXTE)
    analyse = apercu_service.analyser_format_auxiliaire(fichier)
    fichier.stream.seek(0)
    lignes = apercu_service.lire_lignes_selon_mapping(fichier, analyse["mapping"], analyse["positions"])
    assert lignes[0]["solde"] == 600.0
    assert lignes[1]["solde"] is None
    assert lignes[1]["solde_valeur_lue"] == "1 234,50"
    assert lignes[2]["solde"] is None
    assert "solde_valeur_lue" not in lignes[2]


def test_controle_des_soldes_non_numeriques_liste_les_lignes():
    fichier = _classeur(ENTETES_STANDARD, LIGNES_SOLDE_TEXTE)
    analyse = apercu_service.analyser_format_auxiliaire(fichier)
    fichier.stream.seek(0)
    lignes = apercu_service.lire_lignes_selon_mapping(fichier, analyse["mapping"], analyse["positions"])
    controle = cp_service.controler_soldes_non_numeriques(lignes)
    assert controle["applicable"] is True
    assert controle["lignes"] == [
        {"ligne_excel": 3, "numero_compte": "4111002", "valeur_lue": "1 234,50"},
        {"ligne_excel": 4, "numero_compte": "4111003", "valeur_lue": "(cellule vide)"},
    ]


def test_controle_des_soldes_non_applicable_a_l_ancien_format():
    assert cp_service.controler_soldes_non_numeriques([{"numero_compte": "411", "solde_final_debit": 1}])["applicable"] is False


def test_verification_alerte_soldes_non_numeriques():
    resultat = verif.verifier_fichier(
        _classeur(ENTETES_STANDARD, LIGNES_SOLDE_TEXTE, nom="clients.xlsx"), "auxiliaire_client", "2025")
    alerte = next(a for a in resultat["alertes"] if a["code"] == "solde_non_numerique")
    assert "2 ligne(s) ont un solde non numérique" in alerte["message"]
    assert "ligne 3, compte 4111002, valeur lue « 1 234,50 »" in alerte["message"]
    assert [l["numero_compte"] for l in alerte["lignes"]] == ["4111002", "4111003"]


# --- Solde utilisé par le rapprochement IPE et la circularisation ------------------

def test_rapprochement_utilise_uniquement_la_colonne_solde():
    # La colonne Solde fait foi, même si les mouvements donneraient autre chose.
    assert ipe._solde_ligne_auxiliaire({"mouvement_debit": 1000, "mouvement_credit": 0, "solde": -250.0}) == -250.0
    assert ipe._solde_ligne_auxiliaire({"solde": None, "solde_valeur_lue": "1 234,50"}) is None
    # Fichiers déjà importés : inchangé.
    assert ipe._solde_ligne_auxiliaire({"solde_final_debit": 100, "solde_final_credit": 30}) == 70
    assert ipe._solde_ligne_auxiliaire({"montant": -40}) == -40


def test_solde_non_numerique_rend_la_ligne_non_calculable():
    bg = [{"numero_compte": "411000", "solde_reel": 600.0}]
    aux = [{"numero_compte": "4111001", "solde": 600.0}, {"numero_compte": "4111002", "solde": None}]
    resultat = ipe.rapprocher_famille(bg, aux, ipe.RACINES_COLLECTIFS["clients"], "numero_compte")
    assert resultat["lignes_non_calculables"] == [{"numero": "4111002"}]
    assert resultat["collectifs"][0]["solde_auxiliaire"] == 600.0


def _lignes_exemple(nom):
    fichier = _exemple(nom)
    analyse = apercu_service.analyser_format_auxiliaire(fichier)
    fichier.stream.seek(0)
    return apercu_service.lire_lignes_selon_mapping(fichier, analyse["mapping"], analyse["positions"])


def _bg_exemple():
    fichier = _exemple("balance_generale_exemple_auxiliaires.xlsx")
    apercu = apercu_service.generer_apercu_mapping(fichier)
    fichier.stream.seek(0)
    lignes = apercu_service.lire_lignes_selon_mapping(fichier, apercu["mapping_propose"])
    return [{"numero_compte": l["numero"], "debit_fin": l["debit_fin"], "credit_fin": l["credit_fin"]} for l in lignes]


@pytest.mark.parametrize("nom, famille, collectif, solde", [
    ("balance_auxiliaire_clients_standard.xlsx", "clients", "411", 950_000.0),
    ("balance_auxiliaire_fournisseurs_standard.xlsx", "fournisseurs", "401", -1_970_000.0),
])
def test_exemples_rapproches_sans_ecart(nom, famille, collectif, solde):
    resultat = ipe.rapprocher_famille(_bg_exemple(), _lignes_exemple(nom), ipe.RACINES_COLLECTIFS[famille], "numero_compte")
    assert len(resultat["collectifs"]) == 1
    ligne = resultat["collectifs"][0]
    assert (ligne["numero_compte"], ligne["solde_auxiliaire"], ligne["ecart"], ligne["nb_tiers_rattaches"]) == (collectif, solde, 0, 5)
    assert resultat["ok"] is True


def test_circularisation_lit_le_solde_signe():
    population = circularisation_service.lignes_population(_lignes_exemple("balance_auxiliaire_fournisseurs_standard.xlsx"))
    assert [t["solde"] for t in population] == [-500_000.0, -1_200_000.0, 80_000.0, -300_000.0, -50_000.0]


def test_totaux_mouvements_et_soldes_debiteurs_crediteurs():
    totaux = fc_service._calculer_totaux(_lignes_exemple("balance_auxiliaire_fournisseurs_standard.xlsx"))
    assert totaux["mode"] == "paires_debit_credit"
    assert totaux["totaux"]["mouvements"] == {"debit": 3_830_000.0, "credit": 5_800_000.0}
    assert totaux["totaux"]["solde_final"] == {"debit": 80_000.0, "credit": 2_050_000.0}


# --- Import de bout en bout (base remplacée par un faux objet) ---------------------

class _FausseCollection:
    def __init__(self):
        self.documents = []

    def insert_one(self, document):
        self.documents.append(document)

        class _Resultat:
            inserted_id = "id_fictif"
        return _Resultat()


class _FausseBase:
    def __init__(self):
        self.Balance = _FausseCollection()


@pytest.fixture
def base_fictive(monkeypatch):
    base = _FausseBase()
    monkeypatch.setattr(aux_service, "get_database", lambda: base)
    monkeypatch.setattr(fc_service, "archiver_version_active", lambda mission_id, type_stocke: None)
    monkeypatch.setattr(fc_service, "prochaine_version", lambda mission_id, type_stocke: 1)
    monkeypatch.setattr(verrou_ipe_service, "invalider_si_fichier_remplace", lambda *a, **k: None)
    return base


@pytest.mark.parametrize("nom, type_auxiliaire", [
    ("balance_auxiliaire_clients_standard.xlsx", "client"),
    ("balance_auxiliaire_fournisseurs_standard.xlsx", "fournisseur"),
])
def test_import_des_fichiers_d_exemple(base_fictive, nom, type_auxiliaire):
    resultat = aux_service.importer_balance_auxiliaire(_exemple(nom), type_auxiliaire, "client_fictif", "mission_fictive", "2025")
    assert resultat["nb_lignes"] == 5
    assert resultat["format_detecte"] == "auxiliaire_standard"
    assert resultat["lecture"] == "entetes"
    assert resultat["nb_soldes_non_numeriques"] == 0

    document = base_fictive.Balance.documents[0]
    assert document["type"] == f"auxiliaire_{type_auxiliaire}"
    cp = document["controles_preliminaires"]
    assert cp["format_lecture"]["format"] == "auxiliaire_standard"
    assert cp["soldes_non_numeriques"] == {"applicable": True, "nb": 0, "lignes": []}
    assert cp["bouclage_ligne"]["applicable"] is False  # pas de colonnes d'ouverture
    assert all("_ligne_excel" not in l for l in document["balance"])


def test_import_refuse_un_fichier_non_reconnu(base_fictive):
    fichier = _classeur(["Compte", "Libellé", "Débit", "Crédit"], [("4111001", "Client fictif A", 1000, 400)])
    with pytest.raises(ValueError, match="Format de balance auxiliaire non reconnu"):
        aux_service.importer_balance_auxiliaire(fichier, "client", "client_fictif", "mission_fictive", "2025")
    assert base_fictive.Balance.documents == []


def test_import_trace_les_soldes_non_numeriques(base_fictive):
    fichier = _classeur(ENTETES_STANDARD, LIGNES_SOLDE_TEXTE)
    resultat = aux_service.importer_balance_auxiliaire(fichier, "client", "client_fictif", "mission_fictive", "2025")
    assert resultat["nb_soldes_non_numeriques"] == 2
    document = base_fictive.Balance.documents[0]
    assert document["balance"][1]["solde"] is None
    assert document["balance"][1]["solde_valeur_lue"] == "1 234,50"


# --- Ordre de priorité ----------------------------------------------------------------

def test_format_standard_avant_le_mapping_memorise(monkeypatch):
    def interdit(*a, **k):
        raise AssertionError("le mapping mémorisé ne doit pas être consulté pour un fichier standard")
    monkeypatch.setattr(aux_service.mapping_memorise_service, "recuperer_mapping", interdit)
    resolu = aux_service._resoudre_mapping(_classeur(ENTETES_STANDARD, LIGNES), "c1", "Sage", None)
    assert resolu["format"] == "auxiliaire_standard"


def test_mapping_fourni_reste_prioritaire():
    mapping = {"numero_compte": "N° de compte", "montant": "Solde"}
    resolu = aux_service._resoudre_mapping(_classeur(ENTETES_STANDARD, LIGNES), "c1", None, mapping)
    assert resolu["format"] == "mapping_fourni"
    assert resolu["mapping"] == mapping
    assert resolu["positions"] is None


def test_mapping_memorise_avant_l_ancien_format(monkeypatch, classeur_balance_auxiliaire_fictif):
    memorise = {"numero_compte": "NUMERO_COMPTE", "montant": "SOLDE_FINAL_DEBIT"}
    monkeypatch.setattr(aux_service.mapping_memorise_service, "recuperer_mapping", lambda *a: {"mapping": memorise})
    resolu = aux_service._resoudre_mapping(classeur_balance_auxiliaire_fictif, "c1", "Sage", None)
    assert resolu["format"] == "mapping_memorise"
    assert resolu["mapping"] == memorise
