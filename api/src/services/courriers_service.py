"""
Circularisation, sous-lot b (docs/PLAN_circularisation.md), maquette
4_Courriers : annuaire des coordonnées des tiers, bibliothèque de modèles
Word versionnés, état des tiers retenus et valeurs de fusion.

Les modèles sont rangés dans GridFS (pymongo) et leurs champs `{{ champ }}`
(syntaxe docxtpl) sont lus dans le XML du .docx. Chaque version de modèle est
« provisoire » à l'import, « validée » après une validation explicite
(docs/PLAN_generation_documents.md, Q1) ; la génération (moteur commun
generation_documents_service) est le lot 2 de ce plan. L'envoi reste manuel
(sous-lot c).

Collections : `CirCoordonnees` (annuaire par client, une version par
modification), `CirModele` (versions de chaque modèle C1 à C5, par variante
CAC / EC) ; actions au journal `CirJournal` (module « Courriers »). Rien n'est
supprimé.

Modèles du cabinet (docs/PLAN_modeles_cabinet.md, lot A) : chargés en base
par charger_modeles_cabinet (script api/charger_modeles_cabinet.py),
idempotent grâce à l'empreinte sha256 de chaque fichier.
"""
import hashlib
import html
import io
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from bson import ObjectId
from bson.errors import InvalidId

from src.utils.database import get_database
from src.services import circularisation_service as cir

COLLECTION_COORDONNEES = "CirCoordonnees"
COLLECTION_MODELE = "CirModele"
MODULE_JOURNAL = "Courriers"

# Modèles de la maquette 4_Courriers. TODO(spec: CAC-CIR-01) : modèles
# officiels du cabinet ; TODO(décision) : modèles communs au cabinet (choix
# provisoire) ou propres à chaque client ; qui peut les modifier (rôles).
MODELES = (
    {"code": "C1", "type_tiers": "clients", "libelle": "Clients"},
    {"code": "C2", "type_tiers": "fournisseurs", "libelle": "Fournisseurs"},
    {"code": "C3", "type_tiers": "avocats", "libelle": "Avocats"},
    {"code": "C4", "type_tiers": "bailleurs", "libelle": "Bailleurs"},
    {"code": "C5", "type_tiers": "banques", "libelle": "Banques"},
)
_MODELES = {m["code"]: m for m in MODELES}

# Variantes des lettres du cabinet : mission de commissariat aux comptes (CAC)
# ou d'expertise comptable (EC). Une version active par (code, variante).
VARIANTES = ("CAC", "EC")
# TODO(décision) : VARIANTE PROVISOIRE POUR TOUTES LES MISSIONS. Le choix
# CAC / EC dépend du type de mission, qui n'existe pas encore (lot B de
# docs/PLAN_modeles_cabinet.md). D'ici là, seule la variante CAC est proposée
# à l'écran et utilisée ; les versions EC sont chargées mais jamais proposées.
VARIANTE_PAR_DEFAUT = "CAC"

# Lettres du cabinet converties au lot A (commit b48c555), dans le dépôt :
# (code, variante, fichier). C4 Bailleurs : aucune lettre du cabinet, le
# modèle reste « à importer ».
DOSSIER_MODELES_CABINET = Path(__file__).resolve().parent.parent / "modeles" / "courriers"
MODELES_CABINET = (
    ("C1", "CAC", "C1_clients_CAC.docx"),
    ("C1", "EC", "C1_clients_EC.docx"),
    ("C2", "CAC", "C2_fournisseurs_CAC.docx"),
    ("C2", "EC", "C2_fournisseurs_EC.docx"),
    ("C3", "CAC", "C3_avocats_CAC.docx"),
    ("C3", "EC", "C3_avocats_EC.docx"),
    ("C5", "CAC", "C5_banques_CAC.docx"),
    ("C5", "EC", "C5_banques_EC.docx"),
)
IMPORTE_PAR_CHARGEMENT = "Chargement des modèles du cabinet"

# Champs de fusion que l'outil sait alimenter aujourd'hui, avec leur source.
# TODO(spec: CAC-CIR-01) : liste officielle des champs et de leur syntaxe.
# Manquent notamment : adresse de retour Y3, référence de mission, date du
# courrier, date d'arrêté, détail des postes (aucun grand livre importé).
CHAMPS_DISPONIBLES = {
    "entite": "Raison sociale de l'entité (fiche client)",
    "adresse_entite": "Adresse de l'entité (fiche client)",
    "exercice": "Exercice audité (mission)",
    "tiers_numero": "Numéro du tiers (balance auxiliaire)",
    "tiers_raison_sociale": "Raison sociale du tiers (annuaire, sinon libellé de la balance)",
    "tiers_adresse": "Adresse du tiers (annuaire)",
    "tiers_courriel": "Courriel du tiers (annuaire)",
    "tiers_contact": "Contact chez le tiers (annuaire)",
    "solde": "Solde du tiers dans les livres de l'entité (population photographiée)",
}

TAILLE_MAX_MODELE = 10 * 1024 * 1024  # TODO(décision) : limite provisoire
PARTIES_DOCX = re.compile(r"^word/(document|header\d*|footer\d*)\.xml$")
CHAMP_FUSION = re.compile(r"\{\{\s*([A-Za-z_][\w.]*)\s*\}\}")
COURRIEL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Statut d'une version de modèle (PLAN_generation_documents Q1). Une version
# sans statut (importée avant ce lot, ex. C1 et C2) est provisoire. Validation
# sans contrôle de rôle : TODO(décision) qui peut valider, faute d'authentification.
STATUT_PROVISOIRE = "provisoire"
STATUT_VALIDE = "valide"


def _maintenant() -> str:
    return datetime.now(timezone.utc).isoformat()


def _db():
    return get_database()


def _journaliser(mission_id: str, utilisateur_id: Optional[str], action: str, detail: str, **reference) -> None:
    _db()[cir.COLLECTION_JOURNAL].insert_one({
        "mission_id": mission_id, "horodatage": _maintenant(), "utilisateur_id": utilisateur_id,
        "module": MODULE_JOURNAL, "action": action, "detail": detail, "reference": reference,
    })


# --- Modèles (fonctions pures) ---------------------------------------------------

def champs_du_modele(contenu: bytes) -> List[str]:
    """
    Champs `{{ champ }}` d'un .docx, dans l'ordre d'apparition, sans doublon.
    Les balises XML sont retirées avant la recherche : Word découpe souvent un
    champ en plusieurs morceaux de texte. ValueError si le fichier n'est pas
    un document Word (.docx).
    """
    try:
        archive = zipfile.ZipFile(io.BytesIO(contenu))
    except zipfile.BadZipFile:
        raise ValueError("Le fichier n'est pas un document Word (.docx).")
    with archive:
        parties = sorted(n for n in archive.namelist() if PARTIES_DOCX.match(n))
        if "word/document.xml" not in parties:
            raise ValueError("Le fichier n'est pas un document Word (.docx).")
        texte = " ".join(re.sub(r"<[^>]+>", "", archive.read(n).decode("utf-8", "replace")) for n in parties)
    champs = []
    for champ in CHAMP_FUSION.findall(texte):
        if champ not in champs:
            champs.append(champ)
    return champs


def paragraphes_du_modele(contenu: bytes) -> List[str]:
    """
    Texte du corps du document, paragraphe par paragraphe (aperçu à l'écran,
    sans mise en page). Tabulations et sauts de ligne Word conservés comme
    espace et retour à la ligne ; paragraphes vides successifs fusionnés.
    """
    with zipfile.ZipFile(io.BytesIO(contenu)) as archive:
        xml = archive.read("word/document.xml").decode("utf-8", "replace")
    paragraphes: List[str] = []
    for morceau in xml.split("</w:p>")[:-1] if "</w:p>" in xml else [xml]:
        morceau = re.sub(r"<w:tab\s*/>", " ", morceau)
        morceau = re.sub(r"<w:br\s*/>", "\n", morceau)
        texte = html.unescape(re.sub(r"<[^>]+>", "", morceau)).strip()
        if texte or (paragraphes and paragraphes[-1]):
            paragraphes.append(texte)
    while paragraphes and not paragraphes[-1]:
        paragraphes.pop()
    return paragraphes


def statut_modele(doc: Optional[Dict[str, Any]]) -> str:
    return (doc or {}).get("statut") or STATUT_PROVISOIRE


def resume_modele(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not doc:
        return None
    return {
        "_id": str(doc["_id"]), "version": doc["version"], "nom_fichier": doc["nom_fichier"],
        "variante": doc.get("variante"), "origine": (doc.get("origine") or {}).get("type") or "import_manuel",
        "importe_par": doc["importe_par"], "importe_le": doc["importe_le"], "champs": doc["champs"],
        "paragraphes": doc.get("paragraphes") or [],
        "champs_inconnus": [c for c in doc["champs"] if c not in CHAMPS_DISPONIBLES],
        "statut": statut_modele(doc), "validation": doc.get("validation"),
    }


# --- Coordonnées et valeurs de fusion (fonctions pures) -----------------------------

def etat_tiers(coordonnees: Optional[Dict[str, Any]]) -> str:
    """« pret » (courriel), « courriel_manquant » (adresse seule), « coordonnees_manquantes »."""
    if coordonnees and coordonnees.get("courriel"):
        return "pret"
    if coordonnees and coordonnees.get("adresse"):
        return "courriel_manquant"
    return "coordonnees_manquantes"


def valeurs_fusion(entite: Dict[str, Any], tiers: Dict[str, Any], coordonnees: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Valeur de chaque champ disponible pour un tiers (None si inconnue)."""
    c = coordonnees or {}
    return {
        "entite": entite.get("entite"),
        "adresse_entite": entite.get("adresse"),
        "exercice": entite.get("exercice"),
        "tiers_numero": tiers["numero"],
        "tiers_raison_sociale": c.get("raison_sociale") or tiers.get("libelle"),
        "tiers_adresse": c.get("adresse"),
        "tiers_courriel": c.get("courriel"),
        "tiers_contact": c.get("contact"),
        "solde": tiers.get("solde"),
    }


# --- Lectures --------------------------------------------------------------------

def _mission(mission_id: str) -> Dict[str, Any]:
    try:
        oid = ObjectId(mission_id)
    except (InvalidId, TypeError):
        raise ValueError("Identifiant de mission invalide.")
    mission = _db()["Mission1"].find_one({"_id": oid}, {"id_client": 1, "annee_auditee": 1})
    if not mission:
        raise ValueError("Mission introuvable.")
    return mission


def _entite(mission: Dict[str, Any]) -> Dict[str, Any]:
    client = None
    try:
        client = _db()["Client_db"].find_one({"_id": ObjectId(str(mission.get("id_client")))},
                                             {"company_name": 1, "address": 1})
    except (InvalidId, TypeError):
        pass
    annee = mission.get("annee_auditee")
    if isinstance(annee, list):
        annee = annee[0] if annee else None
    return {"entite": (client or {}).get("company_name"), "adresse": (client or {}).get("address"), "exercice": annee}


def _modele_actif(code: str, variante: str = VARIANTE_PAR_DEFAUT) -> Optional[Dict[str, Any]]:
    """
    Version active d'un modèle pour une variante (CAC par défaut, voir
    VARIANTE_PAR_DEFAUT). Une version sans variante (importée avant le
    chargement des modèles du cabinet) n'est plus proposée.
    """
    return _db()[COLLECTION_MODELE].find_one({"code": code, "variante": variante, "actif": True})


def _derniere_version(code: str, variante: str) -> int:
    """Numéro de version le plus élevé de la lignée (les versions sans variante comptent dans la variante par défaut)."""
    docs = _db()[COLLECTION_MODELE].find({"code": code, "variante": variante})
    if variante == VARIANTE_PAR_DEFAUT:
        docs = list(docs) + list(_db()[COLLECTION_MODELE].find({"code": code, "variante": None}))
    return max((d.get("version") or 0 for d in docs), default=0)


def _coordonnees(id_client: str, type_tiers: str, numero: str) -> Optional[Dict[str, Any]]:
    return _db()[COLLECTION_COORDONNEES].find_one(
        {"id_client": id_client, "type_tiers": type_tiers, "numero": numero, "actif": True})


def lire_courriers(mission_id: str) -> Dict[str, Any]:
    """Bibliothèque des modèles, tiers retenus de chaque sélection active avec leur état et leurs valeurs de fusion."""
    mission = _mission(mission_id)
    entite = _entite(mission)
    id_client = str(mission.get("id_client"))
    modeles = [{**m, "actif": resume_modele(_modele_actif(m["code"]))} for m in MODELES]
    groupes = []
    for config in cir.TYPES_TIERS:
        selection = cir._selection_active(mission_id, config["cle"])
        if not selection:
            continue
        courantes = cir.decisions_courantes(selection["decisions"])
        tiers = []
        for t in selection["population"]["lignes"]:
            if not courantes.get(t["numero"], {}).get("retenu"):
                continue
            coord = _coordonnees(id_client, config["cle"], t["numero"])
            tiers.append({
                **t,
                "coordonnees": None if not coord else {k: coord.get(k) for k in (
                    "raison_sociale", "adresse", "courriel", "contact", "version", "modifie_par", "modifie_le")},
                "etat": etat_tiers(coord),
                "valeurs": valeurs_fusion(entite, t, coord),
            })
        modele = next(m for m in MODELES if m["type_tiers"] == config["cle"])
        groupes.append({"type_tiers": config["cle"], "libelle": config["libelle"], "code_modele": modele["code"],
                        "statut_selection": selection["statut"], "tiers": tiers})
    return {
        "entite": entite,
        "modeles": modeles,
        # TODO(décision) : variante unique en attendant le type de mission (VARIANTE_PAR_DEFAUT).
        "variante": {"utilisee": VARIANTE_PAR_DEFAUT, "provisoire": True},
        "champs_disponibles": CHAMPS_DISPONIBLES,
        "groupes": groupes,
        "generation_disponible": False,  # en attente des bibliothèques (PLAN §5)
    }


def apercu_courrier(mission_id: str, type_tiers: str, numero: str) -> Dict[str, Any]:
    """
    Aperçu de la lettre d'un tiers retenu, rendu par le MÊME moteur que la
    génération (generation_documents_service.rendre_apercu : docxtpl,
    conditions et boucles, mention « provisoire »), avec les valeurs de
    fusion qui serviront à la génération. Paragraphes découpés en morceaux :
    texte, valeur fusionnée, champ manquant.
    """
    from src.services import generation_documents_service as generation

    mission = _mission(mission_id)
    config = cir._type(type_tiers)
    selection = cir._selection_active(mission_id, type_tiers)
    courantes = cir.decisions_courantes((selection or {}).get("decisions") or [])
    tiers = next((t for t in (selection or {}).get("population", {}).get("lignes", [])
                  if t["numero"] == numero and courantes.get(numero, {}).get("retenu")), None)
    if not tiers:
        raise ValueError(f"Tiers {numero} non retenu dans la sélection {config['libelle'].lower()} de la mission.")
    code = next(m["code"] for m in MODELES if m["type_tiers"] == type_tiers)
    modele = _modele_actif(code)
    if not modele:
        raise ValueError(f"Modèle {code} à importer : aucun aperçu possible.")
    coordonnees = _coordonnees(str(mission.get("id_client")), type_tiers, numero)
    valeurs = valeurs_fusion(_entite(mission), tiers, coordonnees)
    provisoire = statut_modele(modele) != STATUT_VALIDE
    docx = generation.rendre_apercu(_gridfs().get(modele["fichier_id"]).read(), valeurs, provisoire)
    paragraphes = [generation.segments(p) for p in paragraphes_du_modele(docx)]
    manquants = []
    for p in paragraphes:
        for m in p:
            if "manquant" in m and m["manquant"] not in manquants:
                manquants.append(m["manquant"])
    return {
        "type_tiers": type_tiers, "numero": numero,
        "modele": {"_id": str(modele["_id"]), "code": code, "version": modele["version"],
                   "nom_fichier": modele["nom_fichier"], "variante": modele.get("variante"),
                   "statut": statut_modele(modele)},
        "provisoire": provisoire,
        "paragraphes": paragraphes,
        # Champs affichés « [champ manquant] » dans la lettre.
        "champs_manquants": manquants,
        # Champs du modèle sans valeur : generation_documents_service.produire
        # refuse aujourd'hui la génération tant qu'il en reste, y compris un
        # champ qu'une condition retire de la lettre (ex. tiers_ville).
        "champs_sans_valeur": generation.champs_vides(modele["champs"], valeurs),
    }


# --- Actions ---------------------------------------------------------------------

def enregistrer_coordonnees(mission_id: str, type_tiers: str, numero: str, donnees: Dict[str, Any],
                            utilisateur_id: Optional[str]) -> Dict[str, Any]:
    """
    Coordonnées d'un tiers dans l'annuaire du client (réutilisées d'une
    mission à l'autre) : nouvelle version, la précédente est archivée.
    Le tiers doit appartenir à la population photographiée de la mission.
    """
    mission = _mission(mission_id)
    config = cir._type(type_tiers)
    utilisateur_id = cir._exiger_utilisateur(utilisateur_id, "Coordonnées du tiers")
    valeurs = {k: (str(donnees.get(k) or "").strip() or None) for k in ("raison_sociale", "adresse", "courriel", "contact")}
    if not valeurs["adresse"] and not valeurs["courriel"]:
        raise ValueError("Indiquez au moins une adresse postale ou un courriel.")
    if valeurs["courriel"] and not COURRIEL.match(valeurs["courriel"]):
        raise ValueError("Adresse de courriel invalide.")
    selection = cir._selection_active(mission_id, type_tiers)
    tiers = next((t for t in (selection or {}).get("population", {}).get("lignes", []) if t["numero"] == numero), None)
    if not tiers:
        raise ValueError(f"Tiers {numero} absent de la population {config['libelle'].lower()} de la mission.")
    id_client = str(mission.get("id_client"))
    db = _db()
    precedente = _coordonnees(id_client, type_tiers, numero)
    if precedente and all(precedente.get(k) == v for k, v in valeurs.items()):
        raise ValueError("Aucune modification.")
    if precedente:
        db[COLLECTION_COORDONNEES].update_one({"_id": precedente["_id"]}, {"$set": {"actif": False}})
    db[COLLECTION_COORDONNEES].insert_one({
        "id_client": id_client, "type_tiers": type_tiers, "numero": numero, **valeurs,
        "version": (precedente["version"] + 1) if precedente else 1, "actif": True,
        "modifie_par": utilisateur_id, "modifie_le": _maintenant(), "mission_id": mission_id,
    })
    _journaliser(mission_id, utilisateur_id, "Coordonnées du tiers enregistrées",
                 f"{config['libelle']} · {numero} · {tiers['libelle']}"
                 + (f" · {valeurs['courriel']}" if valeurs["courriel"] else " · sans courriel"),
                 type_tiers=type_tiers, numero=numero)
    return lire_courriers(mission_id)


def _gridfs():
    import gridfs
    return gridfs.GridFS(_db(), collection="cir_fichiers")


def importer_modele(mission_id: str, code: str, nom_fichier: Optional[str], contenu: bytes,
                    utilisateur_id: Optional[str]) -> Dict[str, Any]:
    """
    Nouvelle version d'un modèle Word : fichier dans GridFS, champs détectés,
    version précédente archivée. Toujours dans la variante par défaut
    (VARIANTE_PAR_DEFAUT, TODO(décision)) : la seule proposée à l'écran.
    """
    _mission(mission_id)
    if code not in _MODELES:
        raise ValueError(f"Modèle inconnu : {code}.")
    utilisateur_id = cir._exiger_utilisateur(utilisateur_id, "Import d'un modèle")
    if not (nom_fichier or "").lower().endswith(".docx"):
        raise ValueError("Format attendu : document Word (.docx).")
    if len(contenu) > TAILLE_MAX_MODELE:
        raise ValueError("Fichier trop volumineux (10 Mo au plus).")
    champs = champs_du_modele(contenu)
    paragraphes = paragraphes_du_modele(contenu)
    fichier_id = _gridfs().put(contenu, filename=nom_fichier, mission_id=mission_id, nature="modele_courrier")
    db = _db()
    precedent = _modele_actif(code)
    if precedent:
        db[COLLECTION_MODELE].update_one({"_id": precedent["_id"]}, {"$set": {"actif": False}})
    version = _derniere_version(code, VARIANTE_PAR_DEFAUT) + 1
    db[COLLECTION_MODELE].insert_one({
        "code": code, "type_tiers": _MODELES[code]["type_tiers"], "variante": VARIANTE_PAR_DEFAUT,
        "version": version, "actif": True, "origine": {"type": "import_manuel"},
        "empreinte": hashlib.sha256(contenu).hexdigest(),
        "nom_fichier": nom_fichier, "fichier_id": fichier_id, "champs": champs, "paragraphes": paragraphes,
        "importe_par": utilisateur_id, "importe_le": _maintenant(), "mission_id": mission_id,
        "statut": STATUT_PROVISOIRE, "validation": None,
    })
    inconnus = [c for c in champs if c not in CHAMPS_DISPONIBLES]
    _journaliser(mission_id, utilisateur_id, "Modèle importé",
                 f"{code} · {_MODELES[code]['libelle']} · {nom_fichier} · v{version} · {len(champs)} champ(s)"
                 + (f" dont inconnus : {', '.join(inconnus)}" if inconnus else ""), code=code)
    return lire_courriers(mission_id)


def valider_modele(mission_id: str, modele_id: str, commentaire: Optional[str],
                   utilisateur_id: Optional[str]) -> Dict[str, Any]:
    """
    Valide la version active d'un modèle (PLAN_generation_documents Q1) :
    commentaire d'au moins 15 caractères, utilisateur identifié, SANS contrôle
    de rôle (TODO(décision)). Les documents déjà générés depuis cette version
    restent provisoires : il faut les régénérer.
    """
    _mission(mission_id)
    utilisateur_id = cir._exiger_utilisateur(utilisateur_id, "Validation du modèle")
    commentaire = cir._exiger_motif(commentaire, "Le commentaire")
    try:
        doc = _db()[COLLECTION_MODELE].find_one({"_id": ObjectId(modele_id)})
    except (InvalidId, TypeError):
        doc = None
    if not doc:
        raise ValueError("Modèle introuvable.")
    if not doc.get("actif"):
        raise ValueError("Seule la version active d'un modèle peut être validée.")
    if statut_modele(doc) == STATUT_VALIDE:
        raise ValueError(f"Le modèle {doc['code']} v{doc['version']} est déjà validé.")
    validation = {"par": utilisateur_id, "le": _maintenant(), "commentaire": commentaire, "controle_role": False}
    _db()[COLLECTION_MODELE].update_one({"_id": doc["_id"]}, {"$set": {"statut": STATUT_VALIDE, "validation": validation}})
    _journaliser(mission_id, utilisateur_id, "Modèle validé",
                 f"{doc['code']} · {_MODELES[doc['code']]['libelle']} · v{doc['version']} · validation sans contrôle "
                 f"de rôle · {commentaire}", code=doc["code"], modele_id=str(doc["_id"]))
    return lire_courriers(mission_id)


def lire_fichier_modele(modele_id: str) -> Dict[str, Any]:
    """Fichier Word d'une version de modèle (téléchargement)."""
    try:
        doc = _db()[COLLECTION_MODELE].find_one({"_id": ObjectId(modele_id)})
    except (InvalidId, TypeError):
        doc = None
    if not doc:
        raise ValueError("Modèle introuvable.")
    return {"nom_fichier": doc["nom_fichier"], "contenu": _gridfs().get(doc["fichier_id"]).read()}


# --- Modèles du cabinet : chargement en base (script api/charger_modeles_cabinet.py) ---

def marquer_test(modele_ids: List[str]) -> List[Dict[str, Any]]:
    """
    Marque des versions de modèle comme fichiers de TEST : inactives, champ
    `test`, rien n'est supprimé (fichier GridFS et validation conservés dans
    l'historique). Idempotent : une version déjà marquée n'est pas modifiée.
    Identifiant inconnu -> ValueError, rien n'est écrit.
    """
    db = _db()
    docs = []
    for modele_id in modele_ids:
        try:
            doc = db[COLLECTION_MODELE].find_one({"_id": ObjectId(modele_id)})
        except (InvalidId, TypeError):
            doc = None
        if not doc:
            raise ValueError(f"Modèle introuvable : {modele_id}.")
        docs.append(doc)
    rapport = []
    for doc in docs:
        ligne = {"_id": str(doc["_id"]), "code": doc["code"], "nom_fichier": doc["nom_fichier"]}
        if doc.get("test"):
            rapport.append({**ligne, "action": "deja_marque_test"})
            continue
        db[COLLECTION_MODELE].update_one({"_id": doc["_id"]}, {"$set": {
            "actif": False, "test": True, "marque_test_le": _maintenant(), "marque_test_par": IMPORTE_PAR_CHARGEMENT,
        }})
        rapport.append({**ligne, "action": "marque_test"})
    return rapport


def charger_modeles_cabinet(dossier: Path = DOSSIER_MODELES_CABINET) -> List[Dict[str, Any]]:
    """
    Charge les lettres du cabinet (MODELES_CABINET) comme nouvelles versions
    PROVISOIRES de leur (code, variante), fichiers dans GridFS comme un import
    à l'écran. Idempotent : un fichier dont l'empreinte sha256 existe déjà pour
    ce (code, variante), active ou non, n'est pas rechargé — un modèle importé
    ensuite à l'écran n'est donc jamais écrasé par une relance.

    Dans la variante par défaut, une version active sans variante (importée
    avant ce chargement) est archivée (actif=False), jamais supprimée.
    Aucun envoi, aucune mission : pas d'entrée au Journal d'audit (tenu par
    mission) ; la trace est sur chaque version (importe_par, origine, empreinte).
    """
    db = _db()
    fichiers = []
    for code, variante, nom in MODELES_CABINET:
        chemin = Path(dossier) / nom
        if not chemin.is_file():
            raise ValueError(f"Fichier du modèle introuvable : {chemin}.")
        fichiers.append((code, variante, nom, chemin.read_bytes()))

    rapport = []
    for code, variante, nom, contenu in fichiers:
        empreinte = hashlib.sha256(contenu).hexdigest()
        ligne = {"code": code, "variante": variante, "nom_fichier": nom}
        existant = db[COLLECTION_MODELE].find_one({"code": code, "variante": variante, "empreinte": empreinte})
        if existant:
            rapport.append({**ligne, "action": "deja_charge", "version": existant["version"],
                            "actif": bool(existant.get("actif"))})
            continue

        horodatage = _maintenant()
        archives = [d for d in [_modele_actif(code, variante)] if d]
        if variante == VARIANTE_PAR_DEFAUT:
            archives += list(db[COLLECTION_MODELE].find({"code": code, "variante": None, "actif": True}))
        version = _derniere_version(code, variante) + 1
        fichier_id = _gridfs().put(contenu, filename=nom, mission_id=None, nature="modele_courrier", origine="depot")
        nouveau_id = db[COLLECTION_MODELE].insert_one({
            "code": code, "type_tiers": _MODELES[code]["type_tiers"], "variante": variante,
            "version": version, "actif": True, "nom_fichier": nom, "fichier_id": fichier_id,
            "champs": champs_du_modele(contenu), "paragraphes": paragraphes_du_modele(contenu),
            "importe_par": IMPORTE_PAR_CHARGEMENT, "importe_le": horodatage, "mission_id": None,
            "statut": STATUT_PROVISOIRE, "validation": None,
            "origine": {"type": "depot", "chemin": f"api/src/modeles/courriers/{nom}"},
            "empreinte": empreinte,
        }).inserted_id
        for doc in archives:
            db[COLLECTION_MODELE].update_one({"_id": doc["_id"]}, {"$set": {
                "actif": False, "remplace_par": nouveau_id, "remplace_le": horodatage}})
        rapport.append({**ligne, "action": "charge", "version": version,
                        "archives": [str(d["_id"]) for d in archives]})
    return rapport
