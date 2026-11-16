"""
Conversion des lettres de circularisation du cabinet en modèles docxtpl
(docs/PLAN_modeles_cabinet.md, lot A).

Lit les originaux de docs/modeles_cabinet/ (JAMAIS modifiés) et écrit les
copies converties dans api/src/modeles/courriers/ : chaque champ écrit à la
main devient une balise docxtpl tenant dans un seul « run » Word (mise en
forme du premier morceau conservée), sans autre changement de mise en page.
Seuls ajouts : sous le destinataire des lettres Clients et Fournisseurs, une
ligne adresse et une ligne ville, retirées au remplissage si la donnée est
vide (PLAN Q1). Les liens e-mail pointent vers l'adresse affichée (PLAN Q2).

Usage, depuis api/ :  virtualenv\\Scripts\\python.exe convertir_modeles_cabinet.py
Le script est reproductible : relancé, il réécrit les mêmes copies.
"""
import copy
import re
import sys
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn

RACINE = Path(__file__).resolve().parent.parent
ORIGINAUX = RACINE / "docs" / "modeles_cabinet"
COPIES = Path(__file__).resolve().parent / "src" / "modeles" / "courriers"

# (fichier original, code du modèle, type de tiers, variante)
MODELES = (
    ("Y3_Demande_confirmation_Clients_CAC_modele.docx", "C1", "clients", "CAC"),
    ("Y3_Demande_confirmation_Clients_EC_modele.docx", "C1", "clients", "EC"),
    ("Y3_Demande_confirmation_Fournisseurs_CAC_modele.docx", "C2", "fournisseurs", "CAC"),
    ("Y3_Demande_confirmation_Fournisseurs_EC_modele.docx", "C2", "fournisseurs", "EC"),
    ("Y3_Demande_confirmation_Avocats_CAC_modele.docx", "C3", "avocats", "CAC"),
    ("Y3_Demande_confirmation_Avocats_EC_modele.docx", "C3", "avocats", "EC"),
    ("Y3_Demande_confirmation_Banques_CAC_modele.docx", "C5", "banques", "CAC"),
    ("Y3_Demande_confirmation_Banques_EC_modele.docx", "C5", "banques", "EC"),
)

# Remplacements valables pour toutes les lettres (texte -> balise).
# « Georges YAO-YAO » / « YAO YAO » et georges.yaoyao@ycubeac.com restent tels
# quels dans les versions CAC : TODO(décision : signataire fixe ou associé de la mission).
# « P.J.- relevés de comptes » (Clients) reste tel quel : le relevé est joint à
# la main, l'outil ne le produit pas — TODO(décision).
COMMUNS = (
    (re.compile(r"Abidjan,\s*le\s*[….]+\s*"), "Abidjan, le {{ date_courrier }}"),
    (re.compile(r"\[date de clôture\]"), "{{ date_cloture }}"),
    (re.compile(r"\[N\]"), "{{ exercice }}"),
    (re.compile(r"\[associé en charge de la mission\]"), "{{ associe_nom }}"),
    (re.compile(r"\[e-mail de l[’']associé\]@ycubeac\.com"), "{{ associe_email }}"),
    (re.compile(r"\[e-mail du chef de mission\]@ycubeac\.com"), "{{ chef_mission_email }}"),
    (re.compile(r"^(\s*)Le Directeur [Gg]énéral\s*$"), r"\1Le {{ fonction_signataire }}"),
    (re.compile(r"^(\s*)Le Gérant\s*$"), r"\1Le {{ fonction_signataire }}"),
)
NOS_REF = re.compile(r"^(Nos Réf\s*:)\s*$")
BALISE_REF = r"\1 {{ reference_mission }} / {{ tiers_numero }}"

# Remplacements propres à un type de tiers : (paragraphe complet attendu, nouveau texte).
PROPRES = {
    "clients": (
        (re.compile(r"(Monsieur le Directeur général de )…+\s*$"), r"\1{{ tiers_raison_sociale }}"),
        (re.compile(r"^(Solde au \{\{ date_cloture \}\}\s*:)\s*$"), r"\1 {{ solde }}"),
    ),
    "fournisseurs": (
        (re.compile(r"^-{5,},\s*$"), "{{ tiers_raison_sociale }},"),
    ),
    "banques": (
        (re.compile(r"^(A l’attention de)\s*$"), r"\1 {{ tiers_raison_sociale }}"),
        (re.compile(r"^Adresse$"), "{{ tiers_adresse }}"),
        (re.compile(r"^Ville$"), "{{ tiers_ville }}"),
    ),
}
# Avocats : les deux lignes pointillées du destinataire, dans l'ordre.
POINTILLES = re.compile(r"^…+\.?\s*$")
LIGNES_AVOCATS = ("{{ tiers_raison_sociale }}", "{{ tiers_adresse_postale }}")
# Clients et Fournisseurs : lignes ajoutées sous le destinataire (PLAN Q1).
LIGNES_AJOUTEES = (("tiers_adresse", "{{ tiers_adresse }}"), ("tiers_ville", "{{ tiers_ville }}"))
DESTINATAIRE = {"clients": "{{ tiers_raison_sociale }}", "fournisseurs": "{{ tiers_raison_sociale }},"}


def _textes(paragraphe):
    """Éléments w:t du paragraphe, y compris ceux des liens (absents de paragraph.runs)."""
    return paragraphe._p.findall(".//" + qn("w:t"))


def remplacer_dans(paragraphe, motif, nouveau) -> bool:
    """
    Remplace `motif` dans le texte du paragraphe : le résultat va dans le
    premier morceau (w:t) touché, qui garde sa mise en forme ; les morceaux
    suivants touchés perdent la partie remplacée. Une balise tient ainsi
    toujours dans un seul run.
    """
    morceaux = _textes(paragraphe)
    texte = "".join(m.text or "" for m in morceaux)
    trouve = motif.search(texte)
    if not trouve:
        return False
    debut, fin = trouve.span()
    remplacement = trouve.expand(nouveau)
    position = 0
    premier = True
    for m in morceaux:
        t = m.text or ""
        a, b = position, position + len(t)
        position = b
        if b <= debut or a >= fin:
            if a == b == debut and premier and debut == fin:
                pass
            continue
        avant = t[: max(0, debut - a)] if premier else ""
        apres = t[fin - a:] if fin < b else ""
        m.text = (avant + remplacement + apres) if premier else apres
        m.set(qn("xml:space"), "preserve")
        premier = False
    return True


def _paragraphe_apres(paragraphe, texte):
    """Nouveau paragraphe après `paragraphe`, même mise en forme (pPr et premier run), texte donné."""
    nouveau = copy.deepcopy(paragraphe._p)
    for enfant in list(nouveau):
        if enfant.tag not in (qn("w:pPr"),) and enfant.tag != qn("w:r"):
            nouveau.remove(enfant)
    runs = nouveau.findall(qn("w:r"))
    for r in runs[1:]:
        nouveau.remove(r)
    for t in runs[0].findall(qn("w:t")) if runs else []:
        t.text = texte
        t.set(qn("xml:space"), "preserve")
    for autre in runs[0].findall(qn("w:tab")) if runs else []:
        runs[0].remove(autre)
    paragraphe._p.addnext(nouveau)
    from docx.text.paragraph import Paragraph
    return Paragraph(nouveau, paragraphe._parent)


def _liens_vers_adresse_affichee(document) -> None:
    """Cible de chaque lien e-mail = adresse affichée (balise ou texte fixe), PLAN Q2."""
    parties = document.part
    for lien in document.element.body.iter(qn("w:hyperlink")):
        rid = lien.get(qn("r:id"))
        texte = "".join(t.text or "" for t in lien.iter(qn("w:t"))).strip()
        if rid and texte:
            parties.rels[rid]._target = f"mailto:{texte}"


def convertir(original: Path, type_tiers: str) -> Document:
    document = Document(str(original))
    paragraphes = list(document.paragraphs)
    for p in paragraphes:
        for motif, nouveau in COMMUNS:
            remplacer_dans(p, motif, nouveau)
        remplacer_dans(p, NOS_REF, BALISE_REF)
        for motif, nouveau in PROPRES.get(type_tiers, ()):
            remplacer_dans(p, motif, nouveau)
    if type_tiers == "avocats":
        lignes = iter(LIGNES_AVOCATS)
        for p in paragraphes[:6]:
            if POINTILLES.match(p.text):
                remplacer_dans(p, POINTILLES, next(lignes))
    if type_tiers in DESTINATAIRE:
        cible = next(p for p in document.paragraphs if p.text.strip().endswith(DESTINATAIRE[type_tiers]))
        dernier = cible
        for champ, balise in LIGNES_AJOUTEES:
            # Paragraphes de contrôle docxtpl {%p if %} / {%p endif %} : retirés au remplissage.
            dernier = _paragraphe_apres(dernier, f"{{%p if {champ} %}}")
            dernier = _paragraphe_apres(dernier, balise)
            dernier = _paragraphe_apres(dernier, "{%p endif %}")
    _liens_vers_adresse_affichee(document)
    return document


def nom_copie(code: str, type_tiers: str, variante: str) -> str:
    return f"{code}_{type_tiers}_{variante}.docx"


def main() -> int:
    COPIES.mkdir(parents=True, exist_ok=True)
    for fichier, code, type_tiers, variante in MODELES:
        source = ORIGINAUX / fichier
        if not source.is_file():
            print(f"ABSENT : {source}")
            return 1
        cible = COPIES / nom_copie(code, type_tiers, variante)
        convertir(source, type_tiers).save(str(cible))
        print(f"{fichier} -> {cible}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
