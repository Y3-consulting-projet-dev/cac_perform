# Plan — génération des documents (circularisation, sous-lot b, suite)

Statut : **plan validé le 26/10/2026**. Lot 1 en cours.

### Réponses aux questions du §7 (26/10/2026)

- **Q1** : bouton « Valider le modèle », commentaire ≥ 15 caractères ; l'écran
  indique « validation sans contrôle de rôle ». C1 et C2 repartent provisoires.
- **Q2** : le mémo de sélection doit être **validé** avant la génération des
  courriers.
- **Q3** : modèle du mémo **fourni par l'outil**, marqué provisoire jusqu'à
  approbation par la direction.
- **Q4** : ne pas refuser ces modèles. Cahier des charges §4.3 : la **date du
  courrier** vient du système (date de génération) ; la **référence de
  mission**, la **date de clôture**, l'**adresse de retour** et le
  **signataire** viennent des paramètres de la mission (nouvelle section
  « Paramètres de circularisation », modifiables et tracés). Génération
  refusée tant qu'un champ utilisé par le modèle est vide, avec la liste des
  champs manquants. → lot 2.
- **Q5** : un seul fichier avec une colonne « type de tiers ». Colonnes : type,
  compte, raison sociale, adresse, boîte postale, ville, pays, courriel, nom et
  fonction du contact, téléphone. Modèle Excel vide téléchargeable depuis
  l'écran. → lot 4.
- **Q6** : tiers hors population acceptés dans l'annuaire et signalés.
- **Q7** : envoi d'un courrier rédigé hors de l'outil toujours possible, avec un
  **motif obligatoire** et la mention « courrier rédigé hors de l'outil ».
- **Q8** : 60 s par conversion et 50 documents par lot pour l'instant ; le
  cahier des charges §5.4 vise **500 courriers en moins de 3 minutes**.

Environnement vérifié avant le lot 1 : l'API tourne dans `api/virtualenv`,
**Python 3.14.4** (le 3.12 du récap V1 est `cac_env`, un environnement Linux
d'une autre machine) ; lxml 6.1.3 existe compilé pour 3.14 (Windows) et 3.12
(Linux manylinux). Installés avec accord : docxtpl 0.20.2, python-docx 1.2.0,
lxml 6.1.3 ; LibreOffice par winget.

Périmètre : génération des courriers de confirmation (unitaire et en lot, Word
et PDF), téléchargement du mémo de sélection en Word et PDF avec le même
moteur, import du référentiel des tiers depuis Excel, garde-fous. Rien dans
`api/src/model.py` ni dans `/cors` : services dédiés dans `api/src/services/`,
routes `/api/v1/missions/<id>/…`, charte de CLAUDE.md, test de parcours, fins
de ligne.

Décisions déjà prises (rappel) :

- **docxtpl** remplit les modèles Word (syntaxe `{{ champ }}`, déjà celle des
  modèles C1 à C5 importés : `courriers_service.CHAMP_FUSION`) ;
- **LibreOffice sans interface** (`soffice --headless --convert-to pdf`)
  convertit en PDF **le fichier Word généré**, et pas une seconde mise en page ;
- stockage dans **GridFS**, rattaché à la mission, avec version, empreinte,
  auteur et date ;
- **référentiel des tiers par client**, importable depuis Excel ;
- un **modèle provisoire** produit des documents portant le filigrane
  « Modèle provisoire, non validé », qui ne doivent jamais servir à un envoi
  réel.

---

## 0. État des lieux : fonctions grisées des écrans V2 (lecture seule)

Relevé dans le code du 26/10/2026. « Serveur » : il manque du code serveur.
« Décision » : choix métier ou d'organisation à arrêter. « Spec » : règle
attendue d'un document du corpus (CAC-CIR-01, CAC-SEUILS-01, ECH-01,
CAC-IPE-01). « Document » : fichier ou modèle à fournir.

| Écran | Bouton ou option grisé | Ce qui manque | Traité par ce plan |
|---|---|---|---|
| Sélection des tiers | Onglets Avocats, Bailleurs, Banques (« à saisir », « relevés ») | **Spec** CAC-CIR-01 : source de la population (saisie, comptes de la balance générale, relevés bancaires) ; **document** : population ou relevés | Non |
| Sélection des tiers | Méthode « Seuils SS/SP/TS et échantillonnage MUS (ECH-01) · à venir », champ « Sélection automatique à venir » | **Spec** CAC-SEUILS-01 (correspondance avec les seuils de l'étape 5) et ECH-01 (méthode, graine) ; sous-lot d | Non |
| Sélection des tiers | « Ajouter un tiers manuellement » | **Spec** CAC-CIR-01 : un tiers hors population est-il admis, avec quelle justification | Non |
| Mémo de sélection | « Télécharger » → PDF, Word | **Serveur** : moteur de génération ; **document** : modèle Word du mémo (§3.2) | **Oui (lot 3)** |
| Mémo de sélection | « Verser au dossier de travail » | **Décision** : le dossier de travail n'existe pas dans l'outil (structure, qui y verse, quoi) | Non |
| Courriers | Étape « 4 · Génération » jamais cochée ; « Formats » PDF et Word ; « Confirmer la génération » ; `generation_disponible: False` côté serveur | **Serveur** : moteur, documents générés, téléchargement | **Oui (lot 2)** |
| Courriers | « Envoi » : Courriel, Courrier postal | **Décision**, déjà prise : aucun envoi réel par l'outil tant qu'il n'y a ni authentification ni serveur d'envoi validé. Reste grisé. | Garde-fou (§5) |
| Courriers | Coordonnées saisies une à une seulement (pas de bouton d'import) | **Serveur** : import Excel du référentiel ; **décision** : colonnes du fichier (§4) | **Oui (lot 4)** |
| Suivi des réponses | « Alerte du Manager » à J+30 seulement affichée | **Décision** : canal de notification (aucun, faute d'authentification) | Non |
| Paramètres | « Activer / Désactiver le verrou » | **Serveur** + **décision** : authentification et rôle administrateur ; ⚠️ verrou à ne pas activer en production sans CAC-IPE-01 | Non |
| Paramètres | Racines des collectifs, tolérance, cadence de relance, seuils proposés, étapes bloquées (lecture seule) | **Serveur** + **décision** : rôles (qui modifie) ; **spec** CAC-IPE-01, CAC-CIR-01, CAC-SEUILS-01 pour les valeurs | Non |
| Paramètres | « Circularisation · non bloquée (décision à prendre) » | **Décision** : la circularisation est-elle bloquée par le verrou IPE | Non |
| Fiabilité IPE | Boutons du circuit grisés selon l'état (soumettre, valider, demander une correction) | Rien : grisés **par règle**, pas faute de code. Restent `TODO(spec: CAC-IPE-01)` : tolérance, orphelins, dépréciations (29), modules non évaluables | Non |
| Barre latérale | Aucune entrée « à venir » restante | — | — |

---

## 1. Modèle de données

### 1.1 Statut des modèles : `CirModele.statut`

Aujourd'hui, un modèle importé (C1 à C5) n'a qu'une version et un drapeau
`actif`. Il faut distinguer **provisoire** et **validé** :

- `statut` : `"provisoire"` à l'import (valeur par défaut, y compris pour les
  versions déjà en base : C1 et C2 importés par le cabinet) ; `"valide"` après
  une action « Valider le modèle » (commentaire ≥ 15 caractères, utilisateur
  identifié, horodatage, journal) ;
- une nouvelle version importée repart **provisoire** ;
- **qui valide un modèle** : `TODO(décision)`, comme pour le circuit IPE,
  aucun contrôle de rôle tant qu'il n'y a pas d'authentification (question Q1).

### 1.2 Documents générés : collection `CirDocument`

Un document par fichier produit, jamais supprimé ni écrasé :

```
CirDocument {
  mission_id, nature: "courrier" | "memo_selection",
  type_tiers, numero (courrier) | memo_id + memo_version (mémo),
  format: "docx" | "pdf",
  fichier_id (GridFS cir_fichiers), nom_fichier, taille,
  empreinte: sha256 du fichier,
  source_docx_id + source_docx_empreinte (PDF : le Word dont il est tiré),
  modele: { id, code, version, statut, empreinte }   # figé à la génération
  provisoire: bool                                  # = modele.statut != "valide"
  valeurs: { champ: valeur }                        # valeurs fusionnées, figées
  selection_id, selection_version, statut_selection,
  version: n (par tiers et format, ou par mémo et format),
  genere_par, genere_le, lot_id (génération en lot)
}
```

Métadonnées GridFS (`cir_fichiers`) : `mission_id`, `nature`
(`courrier_genere`, `memo_genere`), `document_id`, `empreinte`. Les modèles
sources restent dans le même GridFS (`nature: modele_courrier`, déjà en place).

### 1.3 Référentiel des tiers : `CirCoordonnees`

Collection existante (annuaire par client, une version par modification) :
l'import Excel **ajoute des versions**, sans nouvelle collection. Chaque ligne
importée garde `source: { import_id, nom_fichier, ligne }`. Un document
`CirImportCoordonnees` trace l'import (fichier en GridFS, empreinte, auteur,
date, lignes créées / inchangées / rejetées avec leur motif).

---

## 2. Moteur commun : `api/src/services/generation_documents_service.py`

Une seule chaîne pour les courriers et le mémo :

1. **Remplir** : `docxtpl.DocxTemplate(modele).render(valeurs)`.
   - Avant de remplir, contrôle des champs du modèle (`champs_du_modele`) :
     un champ que l'outil ne sait pas alimenter (absent de
     `CHAMPS_DISPONIBLES`) **refuse** la génération avec la liste des champs ;
     un champ connu sans valeur pour un tiers (ex. adresse absente) **refuse ce
     tiers**, avec la raison. Jamais de champ laissé vide en silence.
   - Erreur de syntaxe du modèle (accolades mal fermées) : refus lisible
     (« Le modèle C2 v3 contient une balise mal formée : … »).
2. **Filigrane** si le modèle n'est pas validé : forme de filigrane Word dans
   l'en-tête de chaque section (texte en diagonale « Modèle provisoire, non
   validé »), plus une ligne de mention en tête du document, plus le suffixe
   `_PROVISOIRE` dans le nom du fichier. LibreOffice reprend le filigrane Word
   à la conversion ; un test le vérifie sur le PDF produit (texte extrait par
   LibreOffice, sans autre bibliothèque).
3. **Convertir en PDF** le fichier Word produit à l'étape 1-2 :
   `soffice --headless --norestore -env:UserInstallation=<profil temporaire>
   --convert-to pdf --outdir <dossier temporaire> <fichier.docx>`.
   - Profil LibreOffice **temporaire par conversion** (deux conversions
     simultanées ne se bloquent pas), dossier temporaire supprimé après ;
   - délai maximal (`TODO(décision)`, proposé : 60 s), refus lisible au-delà ;
   - chemin de `soffice` lu dans la variable d'environnement
     `LIBREOFFICE_SOFFICE`, sinon recherche dans le PATH et les emplacements
     standards ; **LibreOffice absent** : la génération Word fonctionne, le PDF
     est refusé avec la raison (« LibreOffice n'est pas installé sur le
     serveur »), et l'écran l'affiche.
4. **Ranger** : fichier dans GridFS, document `CirDocument` (empreinte sha256,
   version, auteur, date), entrée au journal `CirJournal` (module
   « Courriers » ou « Sélection des tiers »).

Dépendance ajoutée à `api/requirements.txt` : `docxtpl` (tire `python-docx`,
`docxcompose`, `lxml` ; `Jinja2` est déjà là). Point à vérifier au lot 1 : le
poste tourne sous **Python 3.14** ; il faut des roues `lxml` pour cette version
(sinon compilation, à éviter).

---

## 3. Lots

### Lot 1 : moteur, statut des modèles, installation

- Ajout de `docxtpl` ; installation de LibreOffice sur ce poste (§5) — **avec
  ton accord** au moment du lot, c'est une installation système.
- `generation_documents_service.py` (remplir, filigrane, convertir, ranger) ;
  `CirDocument` ; `CirModele.statut` et action « Valider le modèle » (serveur,
  bouton dans la bibliothèque des modèles de Courriers, badge
  « Provisoire » / « Validé »).
- Tests : remplissage d'un `.docx` construit dans le test (aucun vrai modèle
  de client), champ inconnu refusé, valeur manquante refusée, filigrane présent
  si provisoire et absent si validé, empreinte, versions ; conversion PDF
  testée quand LibreOffice est présent, test marqué « ignoré » sinon (avec la
  raison affichée).
- Mise à jour de CLAUDE.md (la ligne « Aucune bibliothèque de génération
  Word/PDF installée… » devient la décision prise).

### Lot 2 : génération des courriers, unitaire et en lot

- Routes :
  - `POST /api/v1/missions/<id>/courriers/generation` — corps :
    `{ "portee": "tiers" | "type" | "tous", "type_tiers", "numero",
    "formats": ["docx", "pdf"], "utilisateur_id" }` ; réponse : documents
    produits et tiers refusés avec leur raison (un refus n'arrête pas le lot) ;
  - `GET /api/v1/missions/<id>/courriers/documents` — historique (versions,
    empreintes, provisoire ou non) ;
  - `GET /api/v1/missions/<id>/courriers/documents/<document_id>/fichier` —
    un fichier ;
  - `GET /api/v1/missions/<id>/courriers/documents/lot/<lot_id>.zip` — tous
    les fichiers d'un lot (`zipfile`, bibliothèque standard).
- Écran Courriers, étape « 4 · Génération » : fenêtre actuelle activée
  (portée, formats), résumé des refus, liste des documents générés avec
  « Télécharger », badge « Modèle provisoire » ; « Envoi » reste grisé.
- Valeurs fusionnées **figées** dans le document : une coordonnée modifiée
  ensuite ne change pas le document déjà produit (il faut régénérer : nouvelle
  version).
- Garde-fou d'envoi (§6) livré dans ce lot, puisque c'est la génération qui
  crée le risque.
- Parcours : générer un courrier pour le tiers fictif, le télécharger.

### Lot 3 : mémo de sélection en Word et PDF

- Même moteur ; **modèle Word du mémo** (§7, Q3) ; contenu = `CirMemo.contenu`
  de la version **soumise ou validée** (figée). Brouillon : bouton grisé avec
  la raison « Soumettez le mémo pour le télécharger ».
- Route : `POST /api/v1/missions/<id>/circularisation/<type_tiers>/memo/documents`
  (formats) et lecture du fichier comme au lot 2.
- Écran Mémo : « Télécharger » → PDF et Word activés ; « Verser au dossier de
  travail » reste grisé.
- Parcours : télécharger le mémo de la mission fictive.

### Lot 4 : import du référentiel des tiers depuis Excel

- `api/src/services/import_coordonnees_service.py` (pas dans `model.py`),
  `openpyxl` (déjà installé).
- Déroulé : choix du type de tiers → fichier `.xlsx` → **aperçu** (lignes
  reconnues, créées, inchangées, rejetées avec le motif : courriel invalide,
  ni adresse ni courriel, numéro absent) → confirmation → versions dans
  `CirCoordonnees`, trace `CirImportCoordonnees`, journal.
- Colonnes : `numero` (obligatoire), `raison_sociale`, `adresse`, `courriel`,
  `contact` ; reconnaissance des en-têtes sans tenir compte de la casse et des
  accents, liste des variantes acceptées à valider (Q5). Pas d'écrasement en
  silence : une ligne qui modifie une coordonnée existante est signalée dans
  l'aperçu (« remplace … »).
- Écran Courriers, étape « 2 · Coordonnées » : bouton « Importer depuis
  Excel » et fenêtre d'aperçu (`FenetreCentree`).
- Tests : fichier construit dans le test (jamais un vrai fichier de client).

Chaque lot : pytest, build, `npm run test:unit`, `npm run test:parcours`,
fins de ligne, commit sur version2, arrêt.

---

## 4. Référentiel des tiers : ce qui est proposé

- Rattaché au **client** (comme aujourd'hui), réutilisé d'une mission à
  l'autre ; chaque import ajoute des versions, rien n'est supprimé.
- Un fichier par type de tiers (choisi à l'écran) ; une colonne `type` dans le
  fichier est une variante possible (Q5).
- Tiers absents de la population de la mission : **acceptés** dans l'annuaire
  (il sert d'une mission à l'autre) mais signalés dans l'aperçu (Q6) —
  aujourd'hui la saisie unitaire, elle, exige un tiers de la population.

---

## 5. LibreOffice : ce poste et le serveur

**Ce poste (vérifié le 26/10/2026)** : LibreOffice **n'est pas installé**
(`soffice` absent du PATH, de `C:\Program Files\LibreOffice` et du registre).
Microsoft 365 est installé mais **n'est pas utilisé** (conversion par Word =
automatisation de l'interface, à éviter sur un serveur). `docxtpl` n'est pas
installé ; `openpyxl` 3.1.2 et `Jinja2` 3.1.2 le sont. Python 3.14.4.

Installation proposée sur ce poste, au lot 1, avec ton accord :
`winget install TheDocumentFoundation.LibreOffice` (ou l'installeur MSI),
puis `LIBREOFFICE_SOFFICE="C:\Program Files\LibreOffice\program\soffice.exe"`
dans l'environnement de l'API.

**Serveur** (système inconnu à ce jour, à confirmer avec la personne qui le
gère) :

| | Linux (Debian, Ubuntu) | Windows Server |
|---|---|---|
| Paquet | `libreoffice-writer-nogui` (Writer seul, sans interface) ; à défaut `libreoffice-writer` | Installeur MSI LibreOffice, installation silencieuse (`msiexec /qn`) |
| Polices | Polices des modèles du cabinet ; à défaut, équivalents métriques : `fonts-crosextra-carlito` (Calibri), `fonts-crosextra-caladea` (Cambria), `fonts-liberation2` (Arial, Times) | Polices Windows présentes |
| Variable | `LIBREOFFICE_SOFFICE=/usr/bin/soffice` | `LIBREOFFICE_SOFFICE=C:\Program Files\LibreOffice\program\soffice.exe` |
| Compte de service | Dossier temporaire inscriptible (profils LibreOffice temporaires) | Idem |
| Python | `pip install docxtpl` (roues `lxml` pour la version de Python du serveur) | Idem |

À vérifier sur le serveur : une conversion de test d'un modèle du cabinet
(mise en page, polices, filigrane) avant toute mise en service.

---

## 6. Garde-fous

1. **Aucun envoi réel** : aucun code d'envoi (pas de `smtplib`, pas de
   bibliothèque de messagerie, pas d'impression) ; « Envoi » reste grisé dans
   Courriers. Un test vérifie qu'aucun service n'importe `smtplib` ni
   `email.mime`.
2. **Un document provisoire ne peut pas être marqué « envoyé »** :
   - `CirDocument.provisoire` est figé à la génération (statut du modèle à cet
     instant) ; valider le modèle ensuite **ne rend pas** le document
     définitif : il faut régénérer ;
   - `enregistrer_envoi` (Suivi des réponses) reçoit le `document_id` du
     courrier envoyé ; **refus serveur** si le document est provisoire, s'il
     n'appartient pas à la mission ou au tiers, ou s'il n'est pas la dernière
     version générée pour ce tiers ; l'écran Suivi ne propose que les
     documents non provisoires (les autres grisés, avec la raison) ;
   - si aucun document n'a été généré pour le tiers : voir Q7 ;
   - test serveur pour chaque refus.
3. Filigrane + mention + suffixe de nom de fichier : un document provisoire
   reste reconnaissable même hors de l'outil.
4. Tout est tracé (journal) : génération, validation d'un modèle, import du
   référentiel, téléchargement d'un document (`TODO(décision)` : tracer les
   téléchargements ? proposé : oui).

---

## 7. Questions à trancher avant de coder

- **Q1 — Validation d'un modèle** : bouton « Valider le modèle » sans contrôle
  de rôle (comme le circuit IPE), commentaire ≥ 15 caractères et utilisateur
  identifié ? Les modèles C1 et C2 déjà importés repartent **provisoires**.
- **Q2 — Générer avant la validation du mémo ?** Proposé : génération
  autorisée seulement quand le mémo de sélection du type est **validé**
  (séquencement « sélection → courriers »), refusée sinon avec la raison. Ou
  autorisée avec une mention « Sélection non validée » dans le document ?
- **Q3 — Modèle Word du mémo** : le cabinet le fournit (nouveau code « M1 »
  dans la même bibliothèque, mêmes statuts), ou l'outil en fournit un, qui
  reste **provisoire** (filigrane) tant que le cabinet ne l'a pas validé ?
- **Q4 — Champs manquants** : la liste `CHAMPS_DISPONIBLES` n'a ni date du
  courrier, ni référence de mission, ni date d'arrêté des comptes, ni adresse
  de retour du cabinet (`TODO(spec: CAC-CIR-01)`). Les ajouter (lesquels,
  d'où viennent-ils) ou refuser tout modèle qui les utilise (proposé) ?
- **Q5 — Fichier Excel du référentiel** : un fichier par type de tiers ou une
  colonne `type` ; noms de colonnes attendus (as-tu un exemple de fichier, sans
  données réelles) ?
- **Q6 — Tiers hors population** dans l'import : acceptés dans l'annuaire et
  signalés (proposé), ou rejetés ?
- **Q7 — Envoi sans document généré** : un courrier rédigé hors de l'outil
  peut-il encore être enregistré comme envoyé (aujourd'hui oui) ? Proposé :
  oui tant qu'aucun document n'a été généré pour ce tiers ; dès qu'un document
  existe, l'envoi doit en citer un, non provisoire.
- **Q8 — Délai de conversion PDF** : 60 s par document proposé ; génération en
  lot faite à la suite dans la requête (pas de file d'attente) jusqu'à
  `TODO(décision)` tiers, proposé 50 ; au-delà, refus avec la raison.
