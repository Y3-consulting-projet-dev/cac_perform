"""
Moteur commun de génération des documents (docs/PLAN_generation_documents.md,
lot 1) : courriers de confirmation (lot 2) et mémo de sélection (lot 3).

Chaîne unique :
1. remplir le modèle Word avec docxtpl (champs `{{ champ }}`) ;
2. si le modèle n'est pas validé : filigrane « Modèle provisoire, non validé »
   dans l'en-tête, mention en tête du document, suffixe _PROVISOIRE ;
3. convertir en PDF ce même fichier Word avec LibreOffice sans interface ;
4. ranger chaque fichier dans GridFS (`cir_fichiers`) et le décrire dans
   `CirDocument` (version, empreinte sha256, auteur, date), rattaché à la
   mission. Rien n'est supprimé ni écrasé.

Aucun envoi : ce service produit des fichiers, il n'en expédie aucun.
"""
import hashlib
import io
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from bson import ObjectId
from bson.errors import InvalidId

from src.utils.database import get_database

COLLECTION_DOCUMENT = "CirDocument"
FORMATS = ("docx", "pdf")
TYPES_MIME = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}
FILIGRANE = "Modèle provisoire, non validé"
MENTION_PROVISOIRE = ("MODÈLE PROVISOIRE, NON VALIDÉ : document de travail, "
                      "il ne doit pas servir à un envoi réel.")
SUFFIXE_PROVISOIRE = "_PROVISOIRE"
# Q8 du plan, valeurs provisoires. TODO(décision) : le cahier des charges §5.4
# vise 500 courriers en moins de 3 minutes (file d'attente, conversions en
# parallèle) ; ici, génération à la suite dans la requête.
DELAI_CONVERSION_PDF = 60  # secondes par document
NB_MAX_PAR_LOT = 50
VARIABLE_SOFFICE = "LIBREOFFICE_SOFFICE"
EMPLACEMENTS_SOFFICE = (
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    "/usr/bin/soffice",
    "/usr/lib/libreoffice/program/soffice",
    "/opt/libreoffice/program/soffice",
)


def _maintenant() -> str:
    return datetime.now(timezone.utc).isoformat()


def _db():
    return get_database()


def _gridfs():
    import gridfs
    return gridfs.GridFS(_db(), collection="cir_fichiers")


# --- Fonctions pures --------------------------------------------------------------

def empreinte(contenu: bytes) -> str:
    return hashlib.sha256(contenu).hexdigest()


def champs_vides(champs: List[str], valeurs: Dict[str, Any]) -> List[str]:
    """Champs utilisés par le modèle sans valeur (None ou texte vide) : la génération est refusée."""
    return [c for c in champs if valeurs.get(c) is None or str(valeurs.get(c)).strip() == ""]


def remplir(modele: bytes, valeurs: Dict[str, Any], jinja_env=None) -> bytes:
    """
    Modèle Word rempli par docxtpl. ValueError si le modèle est illisible ou mal
    formé. `jinja_env` : seulement pour l'aperçu (environnement_apercu) ; la
    génération garde l'environnement par défaut de docxtpl.
    """
    from docxtpl import DocxTemplate
    from jinja2 import TemplateError
    try:
        document = DocxTemplate(io.BytesIO(modele))
        document.render(valeurs, jinja_env, autoescape=True)
    except TemplateError as e:
        raise ValueError(f"Le modèle contient une balise mal formée : {e}.")
    except Exception as e:  # fichier qui n'est pas un .docx, XML corrompu
        raise ValueError(f"Le modèle Word n'a pas pu être rempli : {e}.")
    sortie = io.BytesIO()
    document.save(sortie)
    return _remplir_cibles_de_liens(sortie.getvalue(), valeurs)


def _remplir_cibles_de_liens(docx: bytes, valeurs: Dict[str, Any]) -> bytes:
    """
    Cibles des liens (`word/_rels/*.rels`, ex. « mailto:{{ chef_mission_email }} ») :
    docxtpl ne remplit que le texte du document ; les cibles sont remplies ici
    avec les mêmes valeurs, pour qu'un lien pointe vers l'adresse affichée.
    """
    import zipfile
    from jinja2 import Environment
    environnement = Environment(autoescape=True)
    entree = zipfile.ZipFile(io.BytesIO(docx))
    if not any("{{" in entree.read(n).decode("utf-8", "replace") for n in entree.namelist() if n.endswith(".rels")):
        return docx
    sortie = io.BytesIO()
    with entree, zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as z:
        for info in entree.infolist():
            contenu = entree.read(info.filename)
            if info.filename.endswith(".rels") and b"{{" in contenu:
                contenu = environnement.from_string(contenu.decode("utf-8")).render(valeurs).encode("utf-8")
            z.writestr(info, contenu)
    return sortie.getvalue()


# --- Aperçu à l'écran : même rendu docxtpl que la génération ---------------------
# Les valeurs fusionnées et les champs manquants sont entourés de caractères
# d'usage privé (invisibles, jamais dans un modèle) pour être surlignés à
# l'écran ; ils ne servent qu'à l'aperçu, jamais à un document généré.
DEBUT_VALEUR, FIN_VALEUR = "", ""
DEBUT_MANQUANT, FIN_MANQUANT = "", ""


def environnement_apercu():
    """
    Environnement Jinja de l'aperçu : un champ sans valeur s'affiche
    « [champ manquant] » (marqué) au lieu d'une chaîne vide, et reste FAUX dans
    une condition `{%p if champ %}` — exactement comme dans le Word généré,
    où la condition retire le paragraphe.
    """
    from jinja2 import Environment, Undefined

    class ChampManquant(Undefined):
        def __str__(self):
            return f"{DEBUT_MANQUANT}{self._undefined_name}{FIN_MANQUANT}"

    return Environment(autoescape=True, undefined=ChampManquant)


def valeurs_marquees(valeurs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Valeurs de l'aperçu : None ou texte vide -> absent (champ manquant) ; valeur
    vraie -> entourée des marques, même texte que dans le Word généré ; valeur
    fausse non vide (ex. 0) -> laissée telle quelle pour que les conditions
    s'évaluent comme à la génération.
    """
    marquees = {}
    for cle, valeur in valeurs.items():
        if valeur is None or str(valeur).strip() == "":
            continue
        marquees[cle] = f"{DEBUT_VALEUR}{valeur}{FIN_VALEUR}" if valeur else valeur
    return marquees


def segments(texte: str) -> List[Dict[str, str]]:
    """Découpe un paragraphe rendu en morceaux {texte} / {valeur} / {manquant: nom du champ}."""
    resultat: List[Dict[str, str]] = []
    motif = re.compile(f"{DEBUT_VALEUR}(.*?){FIN_VALEUR}|{DEBUT_MANQUANT}(.*?){FIN_MANQUANT}", re.S)
    dernier = 0
    for m in motif.finditer(texte):
        if m.start() > dernier:
            resultat.append({"texte": texte[dernier:m.start()]})
        resultat.append({"valeur": m.group(1)} if m.group(1) is not None else {"manquant": m.group(2)})
        dernier = m.end()
    if dernier < len(texte):
        resultat.append({"texte": texte[dernier:]})
    return resultat


def rendre_apercu(modele: bytes, valeurs: Dict[str, Any], provisoire: bool) -> bytes:
    """
    Word de l'aperçu : même remplissage que produire() (remplir, docxtpl :
    conditions et boucles comprises), puis même mention « provisoire » si le
    modèle n'est pas validé. Seules différences : marques autour des valeurs,
    champ manquant affiché au lieu d'un refus.
    """
    docx = remplir(modele, valeurs_marquees(valeurs), environnement_apercu())
    return ajouter_filigrane(docx) if provisoire else docx


_NS_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _xml_filigrane(texte: str) -> str:
    """Filigrane Word (forme VML « PowerPlusWaterMarkObject »), repris par LibreOffice à la conversion."""
    from xml.sax.saxutils import quoteattr
    return (
        f'<w:p xmlns:w="{_NS_W}" xmlns:v="urn:schemas-microsoft-com:vml" '
        'xmlns:o="urn:schemas-microsoft-com:office:office"><w:r><w:pict>'
        '<v:shapetype id="_x0000_t136" coordsize="21600,21600" o:spt="136" adj="10800" '
        'path="m@7,l@8,m@5,21600l@6,21600e"><v:path textpathok="t" o:connecttype="custom"/>'
        '<v:textpath on="t" fitshape="t"/></v:shapetype>'
        f'<v:shape id="PowerPlusWaterMarkObject{uuid.uuid4().hex[:8]}" type="#_x0000_t136" '
        'style="position:absolute;margin-left:0;margin-top:0;width:470pt;height:80pt;rotation:315;'
        'z-index:-251657216;mso-position-horizontal:center;mso-position-horizontal-relative:margin;'
        'mso-position-vertical:center;mso-position-vertical-relative:margin" '
        'o:allowincell="f" fillcolor="silver" stroked="f"><v:fill opacity=".5"/>'
        f'<v:textpath style="font-family:&quot;Arial&quot;;font-size:1pt" string={quoteattr(texte)}/>'
        '</v:shape></w:pict></w:r></w:p>'
    )


def ajouter_filigrane(docx: bytes, texte: str = FILIGRANE, mention: str = MENTION_PROVISOIRE) -> bytes:
    """
    Filigrane dans l'en-tête de chaque section qui a le sien (les autres héritent
    de la précédente) et mention en tête du corps, pour qu'un document provisoire
    reste reconnaissable hors de l'outil.
    """
    from docx import Document
    from docx.oxml import parse_xml
    from docx.shared import Pt, RGBColor

    document = Document(io.BytesIO(docx))
    for i, section in enumerate(document.sections):
        if i > 0 and section.header.is_linked_to_previous:
            continue
        en_tetes = [section.header]
        if section.different_first_page_header_footer:
            en_tetes.append(section.first_page_header)
        if document.settings.odd_and_even_pages_header_footer:
            en_tetes.append(section.even_page_header)
        for en_tete in en_tetes:
            en_tete._element.append(parse_xml(_xml_filigrane(texte)))
    premier = document.paragraphs[0] if document.paragraphs else document.add_paragraph()
    paragraphe = premier.insert_paragraph_before()
    run = paragraphe.add_run(mention)
    run.bold = True
    run.font.size = Pt(10)
    run.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)
    sortie = io.BytesIO()
    document.save(sortie)
    return sortie.getvalue()


def a_un_filigrane(docx: bytes, texte: str = FILIGRANE) -> bool:
    """Vrai si un en-tête du document porte le filigrane (contrôle et tests)."""
    import zipfile
    from xml.sax.saxutils import quoteattr
    cible = f"string={quoteattr(texte)}".encode("utf-8")
    with zipfile.ZipFile(io.BytesIO(docx)) as archive:
        return any(cible in archive.read(n) for n in archive.namelist()
                   if n.startswith("word/header") and n.endswith(".xml"))


def nom_fichier(base: str, format_: str, provisoire: bool) -> str:
    propre = "".join(c if c.isalnum() or c in "-_" else "_" for c in base).strip("_") or "document"
    return f"{propre}{SUFFIXE_PROVISOIRE if provisoire else ''}.{format_}"


# --- LibreOffice --------------------------------------------------------------------

def chemin_soffice() -> Optional[str]:
    """`soffice` : variable LIBREOFFICE_SOFFICE, sinon PATH, sinon emplacements standards ; None si absent."""
    configure = os.environ.get(VARIABLE_SOFFICE)
    if configure:
        return configure if Path(configure).is_file() else None
    trouve = shutil.which("soffice") or shutil.which("soffice.exe")
    if trouve:
        return trouve
    return next((p for p in EMPLACEMENTS_SOFFICE if Path(p).is_file()), None)


def pdf_disponible() -> Dict[str, Any]:
    chemin = chemin_soffice()
    return {"disponible": bool(chemin),
            "raison": None if chemin else "LibreOffice n'est pas installé sur le serveur : seul le format Word est disponible."}


def convertir_pdf(docx: bytes, delai: int = DELAI_CONVERSION_PDF) -> bytes:
    """
    PDF du fichier Word fourni, par LibreOffice sans interface. Profil
    LibreOffice temporaire propre à chaque conversion (deux conversions
    simultanées ne se bloquent pas), dossier temporaire supprimé ensuite.
    """
    soffice = chemin_soffice()
    if not soffice:
        raise ValueError(pdf_disponible()["raison"])
    with tempfile.TemporaryDirectory(prefix="cac_pdf_") as dossier:
        dossier = Path(dossier)
        source = dossier / "document.docx"
        source.write_bytes(docx)
        profil = (dossier / "profil").as_uri()
        commande = [soffice, f"-env:UserInstallation={profil}", "--headless", "--norestore", "--nolockcheck",
                    "--convert-to", "pdf", "--outdir", str(dossier), str(source)]
        try:
            resultat = subprocess.run(commande, capture_output=True, timeout=delai)
        except subprocess.TimeoutExpired:
            raise ValueError(f"Conversion PDF interrompue après {delai} secondes.")
        pdf = dossier / "document.pdf"
        if resultat.returncode != 0 or not pdf.is_file():
            detail = (resultat.stderr or resultat.stdout or b"").decode("utf-8", "replace").strip()[:300]
            raise ValueError(f"La conversion PDF a échoué{(' : ' + detail) if detail else ''}.")
        return pdf.read_bytes()


# --- Production et rangement --------------------------------------------------------

def produire(modele: bytes, valeurs: Dict[str, Any], champs: List[str], provisoire: bool,
             formats: List[str], base_nom: str) -> List[Dict[str, Any]]:
    """
    Fichiers d'un document : Word rempli (filigrane si provisoire), puis PDF tiré
    de ce même Word. ValueError si un champ utilisé est vide ou un format inconnu.
    """
    formats = [f for f in FORMATS if f in (formats or [])]
    if not formats:
        raise ValueError("Choisissez au moins un format (Word ou PDF).")
    vides = champs_vides(champs, valeurs)
    if vides:
        raise ValueError(f"Champs sans valeur : {', '.join(vides)}.")
    docx = remplir(modele, valeurs)
    if provisoire:
        docx = ajouter_filigrane(docx)
    fichiers = []
    if "docx" in formats:
        fichiers.append({"format": "docx", "contenu": docx, "nom_fichier": nom_fichier(base_nom, "docx", provisoire)})
    if "pdf" in formats:
        fichiers.append({"format": "pdf", "contenu": convertir_pdf(docx), "nom_fichier": nom_fichier(base_nom, "pdf", provisoire),
                         "source_docx_empreinte": empreinte(docx)})
    return fichiers


def resume_document(doc: Dict[str, Any]) -> Dict[str, Any]:
    return {k: (str(v) if isinstance(v, ObjectId) else v) for k, v in doc.items() if k != "valeurs"} | {
        "_id": str(doc["_id"])}


def ranger(mission_id: str, nature: str, cle: str, fichiers: List[Dict[str, Any]], modele: Dict[str, Any],
           valeurs: Dict[str, Any], utilisateur_id: str, **reference) -> List[Dict[str, Any]]:
    """
    Range les fichiers produits : GridFS + un `CirDocument` par fichier. La
    version est comptée par (mission, nature, clé, format) ; `provisoire` et le
    modèle sont figés à la génération (valider le modèle ensuite ne rend pas le
    document définitif). `cle` identifie l'objet du document (« fournisseurs:401000 »,
    identifiant du mémo).
    """
    db = _db()
    horodatage = _maintenant()
    lot_id = reference.pop("lot_id", None)
    ranges = []
    for f in fichiers:
        precedent = db[COLLECTION_DOCUMENT].find_one(
            {"mission_id": mission_id, "nature": nature, "cle": cle, "format": f["format"]}, sort=[("version", -1)])
        signature = empreinte(f["contenu"])
        fichier_id = _gridfs().put(f["contenu"], filename=f["nom_fichier"], mission_id=mission_id,
                                   nature=f"{nature}_genere", empreinte=signature)
        doc = {
            "mission_id": mission_id, "nature": nature, "cle": cle, "format": f["format"],
            "version": (precedent["version"] + 1) if precedent else 1, "fichier_id": fichier_id, "nom_fichier": f["nom_fichier"],
            "taille": len(f["contenu"]), "empreinte": signature,
            "source_docx_empreinte": f.get("source_docx_empreinte"),
            "modele": modele, "provisoire": bool(modele.get("statut") != "valide"),
            "valeurs": valeurs, "genere_par": utilisateur_id, "genere_le": horodatage, "lot_id": lot_id,
            **reference,
        }
        doc["_id"] = db[COLLECTION_DOCUMENT].insert_one(doc).inserted_id
        ranges.append(resume_document(doc))
    return ranges


def lire_fichier_document(mission_id: str, document_id: str) -> Dict[str, Any]:
    """Fichier d'un document généré de la mission (téléchargement)."""
    try:
        doc = _db()[COLLECTION_DOCUMENT].find_one({"_id": ObjectId(document_id), "mission_id": mission_id})
    except (InvalidId, TypeError):
        doc = None
    if not doc:
        raise ValueError("Document introuvable pour cette mission.")
    return {"nom_fichier": doc["nom_fichier"], "type_mime": TYPES_MIME[doc["format"]],
            "contenu": _gridfs().get(doc["fichier_id"]).read()}
