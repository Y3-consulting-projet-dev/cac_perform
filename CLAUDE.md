# CLAUDE.md — CAC PERFORM

Ce fichier cadre le travail sur la V2 de CAC PERFORM. Il s'appuie sur le code réel du dépôt (voir `RECAP_V1_CAC_PERFORM.md` pour l'état des lieux détaillé de la V1), pas sur des suppositions.

## Contexte

CAC PERFORM est un outil d'audit pour des missions de commissariat aux comptes en zone **OHADA/SYSCOHADA**, en **FCFA**, avec une interface entièrement en **français**.

La V2 **s'ajoute** à l'existant. La V1 a 9 des 11 étapes de son workflow d'audit réellement codées et fonctionnelles (contrôle de cohérence, contrôle d'intangibilité, matérialité, analyses quantitative/qualitative, présentation des comptes significatifs, grouping, états financiers préliminaires, revue analytique finale) : **on ne casse rien de ce qui fonctionne déjà**.

## Règle d'or

On développe contre le corpus de specs — **CAC-IPE-01 v1.0**, **CAC-CIR-01 v1.2**, **CAC-SEUILS-01 v1.4**, **ECH-01** — pas contre le cahier des charges général.

Ces specs **ne sont pas dans le dépôt**. Là où une règle précise manque pour les implémenter :
- **Ne rien inventer.**
- Poser un commentaire du type `TODO(spec: CAC-IPE-01 §2)` à l'endroit concerné.
- Demander confirmation avant de coder la règle manquante.

## Grille de vérification officielle (fait foi)

La direction a transmis la **grille de vérification officielle** (`Y3_CAC_Perform_Grille_Verification_Fonctionnalites_Fusion_20261113.xlsx`, hors dépôt, onglet « Fonctionnalités », une ligne `CAC-0xx` par fonctionnalité). Elle suit les **amendements, qui font foi sur le cahier des charges** (et sur les versions de base en cas de divergence). Une règle reprise de la grille cite sa ligne dans le code, les tests et l'écran Paramètres : **« Grille de vérification, ligne CAC-0xx »** (catégorie de source `grille_verification` dans `parametres_service.py`, badge vert).

Règles appliquées (17/11/2026) :
- **CAC-042** — comptes rapprochés : clients **411, 412, 418** ; fournisseurs **401, 402, 408** ; immobilisations **2xxx brut et 28xxx** (20 à 27 brut, 28 amortissements, 29 exclus). Définis à **un seul endroit** : `RACINES_COLLECTIFS` dans `rapprochement_ipe_service.py`, lu aussi par `verification_fichier_service` (alertes à l'import) et `parametres_service`. Les autres comptes de la même classe (ex. **410000**, 416, 419, 409) ne sont **plus rapprochés** : listés à part (`comptes_hors_perimetre`), sans effet sur le statut ; un plan de comptes dont le seul collectif clients est 410000 (ex. KDG) donne un module **non évaluable**.
- **CAC-044** — tolérance d'écart IPE : **1 000 FCFA** par défaut (`TOLERANCE_ECART_IPE`), un écart égal à la tolérance reste dans la tolérance. Au-delà : statut « Écart », **fiabilité forcée à non fiable** à chaque rapprochement (`ipe_fiabilite_validee = False`, circuit « valide » ramené à « en cours », trace `fiabilite_forcee_non_fiable` dans l'historique) et **validation refusée même écart qualifié** (`revue_ipe_service.refus_validation`). La soumission pour revue reste possible (écarts qualifiés). Débloquer suppose la procédure alternative **CAC-045, non développée** (voir `docs/PLAN_procedure_alternative_IPE.md`).
- **Paramètres enregistrés avec chaque rapprochement** (`Mission1.ipe.parametres_evalues`) : si les comptes rapprochés ou la tolérance changent, soumission et validation sont refusées tant que le rapprochement n'est pas relancé (`revue_ipe_service.refus_parametres`). Les rapprochements antérieurs au 17/11/2026 sont donc à relancer.
- **CAC-116** — circularisation : **forme positive uniquement**. Le mode négatif est retiré de l'écran et **refusé explicitement par le serveur** (`circularisation_service.REFUS_MODE_NEGATIF`). L'historique n'est pas supprimé : une sélection ou un mémo déjà enregistré en négatif reste lisible tel quel ; une sélection encore modifiable en négatif doit être rétablie en positif avant de soumettre son mémo.

## Décisions d'architecture arrêtées

- La V2 se greffe sur la **génération moderne** de l'API : `/api/v1`, dossiers `api/src/resources/`, `api/src/services/`, `api/src/schemas/`.
- **On n'ajoute rien** dans `api/src/model.py` (fichier historique, ~7800 lignes) ni dans les routes `/cors/mission/...`. On construit propre, à côté, dans des services dédiés.
- Le nouveau parsing d'import va dans un **service dédié** (`api/src/services/`), pas dans `model.py`.
- **Code mort à ignorer** : `api/src/customer/` (`routes.py`, `routes_new.py`), `api/src/collaborateur/`, `api/src/model_controle_intangibilite.py`. Ne pas s'en servir de référence. Ne pas le supprimer pour l'instant.

## Priorité de campagne

1. Refonte de l'import (balances + fichiers manquants + mapping de colonnes).
2. Verrou IPE (Module 1).

## Séquencement métier

```
import → contrôle IPE / rapprochements → ouverture des cycles → sélection → courriers → transverses
```

## Module 1 (IPE-01) — le verrou

Le Module 1 est une **nouvelle brique**, pas un détournement de l'étape 3 existante (« Contrôle de cohérence »), qui reste un contrôle **arithmétique sur une seule balance** (débit = crédit) et n'est pas modifiée par ce chantier.

Règles connues :
- **IPE-1** : clients ↔ comptes `411`, `412`, `418` (Grille de vérification, ligne CAC-042 — `RACINES_COLLECTIFS` dans `rapprochement_ipe_service.py` ; remplace la racine provisoire « 41 » du cahier des charges §2.4)
- **IPE-2** : fournisseurs ↔ comptes `401`, `402`, `408` (même ligne, même paramètre ; remplace « 40 »)
- **IPE-3** : immobilisations ↔ comptes `2xxx` brut (20 à 27) et `28xxx` (même ligne)
- **Tolérance d'écart** : 1 000 FCFA ; au-delà, IPE non fiable (Grille de vérification, ligne CAC-044)
- **R4 croisé** : à arbitrer — **ne pas développer** tant que ce n'est pas tranché.
- **IPE-GLOBAL-01** : si `ipe_fiabilite_validee = FALSE`, le cycle est **bloqué**.

## Terminologie opposable

Toujours dire **« poste significatif »**. Ne jamais dire « PRAS ».

## Charte d'interface (obligatoire pour tout nouvel écran)

Relevée sur le code réel de `ClientSpace.vue`, `ClientsView.vue`, `MissionsView.vue` et `GroupingAnalyse.vue` — pas inventée. Tout nouvel écran V2 doit s'y conformer ; ne pas introduire une nouvelle convention sans la documenter ici.

**Maquettes (`docs/maquettes/`) et charte — règle définitive** : la maquette fait foi pour la **disposition** (ordre des cartes, panneau latéral, largeurs, espacements, arrondis, tailles de police) ; la charte ci-dessous fait foi pour les **couleurs** et la **police**. Les couleurs et la police des maquettes sont des estimations faites à partir de captures d'écran : ne jamais les reprendre (pas de jeton de couleur propre aux maquettes, pas de police propre à un écran).

**Palette** (définie en `@theme` CSS, `clients/src/assets/style.css` — Tailwind v4, pas `tailwind.config.js`) :
- `blue-ycube` `#043C5D` — couleur principale (sidebar, en-têtes de tableau, titres, boutons primaires). Variantes : `blue-ycube-1` `#053D5E`, `blue-ycube-2` `#8faadc`, `blue-ycube-3` `#156082`.
- `green-ycube` `#589654` / `green-ycube-2` `#7FC241` — vert (actions positives, validation).
- `gray-ycube` `#F2F2F2` / `gray-ycube-1` `#B2B2B2` — gris neutres.
- Les classes `.btn-*` de `style.css` existent mais ne sont utilisées par aucun des 4 écrans de référence : ne pas les introduire ; composer directement les classes Tailwind ci-dessous.

**En-tête de page** (référence : `ClientSpace.vue`, la fiche client) — barre blanche en tête du contenu, `bg-white shadow-sm px-6 py-4 flex items-center justify-between` :
- gauche : retour en **lien**, jamais un bouton plein — `text-blue-ycube font-semibold hover:underline flex items-center gap-2` + icône `fa-solid fa-arrow-left` ;
- centre : titre `text-xl font-bold text-blue-ycube`, sous-titre `text-sm text-gray-500` ;
- droite : groupe d'actions, `flex gap-3`.

**Cartes** : fond blanc, coins `rounded-xl`, `shadow` simple (jamais `shadow-lg`/`shadow-xl` hors modale) — `bg-white rounded-xl shadow p-6` (carte d'information, `ClientSpace.vue`) ou `p-4` pour une carte plus dense (liste, `ClientsView.vue`).

**Tableaux** — en-tête **bleu marine**, texte blanc (référence : tableau des missions dans `ClientSpace.vue`) :
```html
<table class="min-w-full text-sm">
  <thead class="bg-blue-ycube text-white h-12 text-left">
    <tr><th class="px-3">…</th></tr>
  </thead>
  <tbody>
    <tr class="h-12 border-b hover:bg-gray-50"><td class="px-3">…</td></tr>
  </tbody>
</table>
```
(`ClientsView.vue`/`MissionsView.vue` ont par endroits un en-tête `bg-gray-100 text-gray-700`, plus ancien — **l'en-tête bleu marine de `ClientSpace.vue` est la convention à suivre pour tout nouvel écran**.)

**Boutons** :
- *Primaire* : fond plein coloré (`bg-blue-ycube text-white` ou `bg-green-ycube-2 text-white` selon la nature de l'action), `font-semibold`, coins `rounded-lg`/`rounded-xl`, `hover:` fonce la couleur. Ex. `ClientSpace.vue` « Nouvelle mission » : `px-5 py-2 rounded-lg bg-green-ycube-2 text-white font-semibold hover:bg-green-ycube transition`.
- *Secondaire* : contour, pas de fond — `border border-gray-300 text-gray-700 font-semibold hover:bg-gray-100 transition` (« Annuler »), ou variante colorée `border border-blue-ycube text-blue-ycube font-semibold hover:bg-blue-ycube hover:text-white transition` (« Modifier client »).
- *Destructeur* : `bg-red-500 text-white rounded hover:bg-red-600` (petit, dans une ligne de tableau).
- *Pagination* : `px-3 py-1 border rounded disabled:opacity-50`.

**Titres / libellés / valeurs** : titre de page `text-xl font-bold text-blue-ycube` ; titre de section `font-semibold text-sm uppercase text-blue-ycube` ; libellé `text-gray-500 text-sm` ; valeur `font-semibold text-gray-800`.

**Badges de statut** (référence : statut de mission, `MissionsView.vue`) — pilule `px-3 py-1 rounded-full text-xs font-semibold`, couleur selon le sens : positif `bg-green-100 text-green-700`, négatif/écart `bg-red-100 text-red-700`, neutre/en attente `bg-orange-100 text-orange-700`, « rien à signaler »/non applicable `bg-gray-100 text-gray-700`. Le rouge est réservé à un vrai écart, jamais à « rien à comparer ».

**Modales** (référence : `ClientsView.vue`, composant commun `components/FenetreCentree.vue` pour les écrans V2) — fond `fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4` ; panneau `bg-white rounded-2xl w-full max-w-3xl border-[22px] border-white p-0.5 relative max-h-[90vh] overflow-auto`. Le cadre est une **bordure blanche** (22 px + 2 px de marge intérieure = 24 px), jamais `p-6` : une bordure reste hors de la zone qui défile, donc les quatre côtés gardent la même largeur même quand la fenêtre défile (avec `p-6`, la barre de défilement mangeait le côté droit et le contenu était coupé contre le bord bas).

**Mise en page/défilement** : toute vue rendue par `pageLayout.vue` porte sa propre hauteur et son propre défilement à la racine — `h-full w-full overflow-y-auto` (jamais `h-screen`/`min-h-screen`, qui dépasse la hauteur réellement allouée dès que le `Header` est affiché, et rend le bas de l'écran inaccessible).

## Mode test sur le réseau local

Voir `docs/MODE_TEST_RESEAU.md`. Lancement : `scripts/lancer_mode_test.ps1` (configuration `test_reseau` de `config.py`, serveur waitress `api/serveur_mode_test.py`, données `api/donnees_mode_test.py`).
- **Jamais par défaut** : `development` reste la configuration par défaut (`127.0.0.1:5000`, base `cac_perform`). Le mode test écoute sur `0.0.0.0:8080`, debug **désactivé** (la console de débogage Werkzeug ne doit jamais être joignable depuis le réseau). MongoDB reste sur localhost.
- **Base `cac_perform_recette`** (séparée de `cac_perform`, et de `cac_perform_test` de `TestingConfig`) : données **fictives** uniquement (marqueur `donnees_fictives`). Les scripts refusent toute autre base.
- **Comptes** : les utilisateurs de `cac_perform` sont recopiés en **lecture seule**, identité seulement : **jamais `mot_de_passe`**, `last_login`, `login_attempts`. Mot de passe de test commun généré au hasard, affiché une fois. Une personne retirée ou désactivée dans `cac_perform` est désactivée en test.
- **Client** : compilé dans `clients/dist-test` (ignoré par git) avec `VITE_API_V1=/api/v1` et `VITE_API_BASE_URL=/cors`, servi par Flask (`api/src/utils/mode_test.py` : `/api/`, `/cors/`, `/health` jamais servis comme des pages). L'adresse `/api/v1` du client est définie à **un seul endroit** : `clients/src/api/adresses.js` (défaut inchangé : `http://localhost:5000/api/v1`). Ne plus écrire `localhost:5000` ailleurs dans le client.
- **Bandeau** « Environnement de test – données fictives » : `Layouts/pageLayout.vue`, affiché si `GET /api/v1/environnement` renvoie `mode_test: true`.

## Test de parcours de l'interface

**Après chaque lot qui touche au frontend, lancer le test de parcours** : `npm run test:parcours` depuis `clients/` (API Flask et Vite démarrés). Sous Windows, si `python` n'est pas dans le PATH : `PARCOURS_PYTHON=<chemin>/api/virtualenv/Scripts/python.exe`. Il clique sur les boutons de navigation principaux (liste des clients, fiche client, liste des missions, barre latérale, Fichiers complémentaires) et vérifie l'écran ouvert et l'absence d'erreur en console. Il crée puis supprime un client et une mission fictifs (`api/parcours_donnees_test.py`, marqueur `test_parcours`). Captures dans `clients/tests/parcours/captures/` (non commitées). Ajouter une étape au parcours pour tout nouveau bouton de navigation.

## Décisions prises durant le développement (circularisation) — provisoires

Voir `docs/PLAN_circularisation.md` (questions de spec, choix du sous-lot a). Specs CAC-CIR-01, CAC-SEUILS-01, ECH-01 absentes : aucune règle de sélection automatique.

- Collections `CirSelection` (population photographiée dedans, versions), `CirMemo` (versions figées), `CirJournal` (ajout seul, lu par le Journal d'audit). Rien n'est supprimé.
- Circularisation **non bloquée par le verrou** et utilisable avant la validation IPE (bandeau + état IPE figé) — `TODO(décision)`.
- Retenir/exclure un tiers, décision sur le mémo : motif/commentaire ≥ 15 caractères et utilisateur identifié, **sans contrôle de rôle**. La confirmation négative n'existe plus (Grille de vérification, ligne CAC-116 : forme positive uniquement, voir la section « Grille de vérification officielle »).
- Courriers (sous-lot b) : fichiers dans **GridFS** (`cir_fichiers`) ; coordonnées des tiers **saisies**, dans un **annuaire par client** (`CirCoordonnees`, versionné) ; modèles C1 à C5 **communs au cabinet** (`CirModele`, versionnés, champs `{{ champ }}`). Génération : voir « Décisions prises durant le développement (génération des documents) » ci-dessous.
- Suivi des réponses (sous-lot c) : **aucun envoi automatique** (ni courriel ni courrier) tant qu'il n'y a ni authentification ni serveur d'envoi validé ; l'auditeur enregistre envois et relances (`CirEnvoi`), échéances figées à l'envoi depuis `CADENCE_RELANCES`. Écart = |solde comptable| − solde confirmé, sans tolérance (`TODO(spec)`).
- Seuils de l'étape 5 affichés sous leurs noms V1 (`materiality`, `performance_materiality`, `trivial_misstatements`) : **ne pas les présenter comme SS/SP/TS** tant que CAC-SEUILS-01 n'établit pas la correspondance.

## Décisions prises durant le développement (génération des documents)

Voir `docs/PLAN_generation_documents.md` (plan validé le 26/10/2026, réponses Q1 à Q8).

- Moteur commun `api/src/services/generation_documents_service.py` : **docxtpl** remplit le modèle Word, **LibreOffice sans interface** convertit en PDF **ce même fichier Word** ; fichiers dans **GridFS** (`cir_fichiers`), décrits dans `CirDocument` (mission, version, empreinte sha256, auteur, date, modèle et statut figés, valeurs fusionnées figées). Rien n'est supprimé ni écrasé.
- Dépendances : `docxtpl`, `python-docx`, `lxml` dans `api/requirements.txt` (environnement réel : `api/virtualenv`, **Python 3.14**) ; LibreOffice installé hors pip, chemin dans `LIBREOFFICE_SOFFICE` sinon PATH ou emplacements standards ; absent → Word seul, PDF refusé avec la raison.
- **Statut des modèles** : chaque version importée est **provisoire** (y compris les versions importées avant ce lot) ; « Valider le modèle » : commentaire ≥ 15 caractères, utilisateur identifié, **sans contrôle de rôle** (affiché à l'écran). Une nouvelle version repart provisoire.
- **Document provisoire** (modèle non validé à la génération) : filigrane « Modèle provisoire, non validé » dans l'en-tête, mention en tête, suffixe `_PROVISOIRE` ; il le reste même si le modèle est validé ensuite (régénérer). **Ne doit jamais servir à un envoi réel.**
- **Modèles du cabinet en base** (25/11/2026) : les 4 lettres de commissariat aux comptes converties au lot A (`api/src/modeles/courriers/`, C1, C2, C3, C5) se chargent avec `api/charger_modeles_cabinet.py` (`courriers_service.charger_modeles_cabinet`) : versions **provisoires**, fichiers dans GridFS, `importe_par = "Chargement des modèles du cabinet"`, `origine` = dépôt + chemin, `empreinte` sha256 (script **idempotent** : un fichier déjà chargé pour ce code, actif ou non, n'est jamais rechargé). Une version active par code. `--marquer-test <id>` désactive un fichier de test (`test: True`), rien n'est supprimé. C4 Bailleurs : aucune lettre du cabinet, reste « à importer ». **Lettres d'expertise comptable (EC) retirées** : elles ne concernent pas CAC PERFORM (pas de variante, pas de choix selon le type de mission). ⚠️ Relancer `convertir_modeles_cabinet.py` réécrit les copies avec de nouvelles dates zip (contenu identique, empreinte différente) : le chargement créerait alors de nouvelles versions provisoires ; restaurer les copies suivies par git si le contenu n'a pas changé.
- **Aperçu des courriers = même rendu que la génération** : `GET /api/v1/missions/<id>/courriers/apercu?type_tiers=&numero=` (`courriers_service.apercu_courrier`) remplit le modèle actif avec **`generation_documents_service.remplir` (docxtpl)** et les valeurs de `valeurs_fusion`, puis ajoute la même mention « provisoire » que `produire` (`rendre_apercu`). Conditions `{%p if %}` et boucles interprétées comme dans le Word ; un champ affiché sans valeur sort « [champ manquant] » (Jinja `Undefined` dédié, faux dans une condition) ; valeurs entourées de caractères d'usage privé pour le surlignage, jamais dans un document généré. Aucune valeur n'est mise en forme côté écran : le solde s'affiche tel que le Word le recevra (format `TODO(décision)`, plan du lot B). `champs_sans_valeur` : champs que `produire` refuserait encore (y compris un champ retiré par une condition, ex. `tiers_ville`).
- **Aucun envoi par l'outil** : aucun code d'envoi de courriel (test qui vérifie l'absence de `smtplib` / `email.mime` dans les services).
- Valeurs provisoires : 60 s par conversion PDF, 50 documents par lot, génération à la suite dans la requête — `TODO(décision)` : le cahier des charges §5.4 vise 500 courriers en moins de 3 minutes.

## Fins de ligne

**Ne jamais modifier les fins de ligne d'un fichier. Avant chaque commit, vérifier `git diff --stat` : un nombre de lignes anormalement élevé signale un problème de fins de ligne.** Ce dépôt a `core.autocrlf=true` et des fichiers enregistrés en CRLF (ex. `GroupingAnalyse.vue`) comme en LF : une réécriture complète d'un fichier peut convertir toutes ses lignes. Contrôle : `git diff --stat` comparé à `git diff --stat --ignore-cr-at-eol` (les deux doivent donner le même nombre de lignes). Pour enregistrer un fichier CRLF tel quel : `git -c core.autocrlf=false add <fichier>`.

**Avant tout enregistrement (`git add`), vérifier le format stocké de chaque fichier** avec `git ls-files --eol <fichier>` (colonne `i/` : `i/lf` ou `i/crlf`). N'utiliser `git -c core.autocrlf=false add` **que pour les fichiers stockés en CRLF** (`i/crlf`) ; un fichier stocké en LF (`i/lf`) s'enregistre avec un `git add` ordinaire — l'enregistrer avec `core.autocrlf=false` le convertit entièrement en CRLF dans le dépôt. Un nouveau fichier s'enregistre avec un `git add` ordinaire.

## Point de sécurité connu (à garder en tête, pas à régler maintenant)

Aujourd'hui, **aucune authentification ni cloisonnement par mission** ne s'applique aux clients et aux missions (voir `RECAP_V1_CAC_PERFORM.md`, section 5). Ce chantier ne refait pas l'authentification. On pose seulement, dans le nouveau code, les bases d'un filtrage par mission (ex. prévoir un champ/paramètre de mission dans les nouveaux services), sans l'appliquer rétroactivement à l'existant.

## Décisions prises durant le développement (import refondu)

- **`Mission1.balances` n'est pas restructuré** dans ce lot : on garde la liste actuelle de `_id` de balances générales, compatible avec `api/src/model.py`. Les fichiers complémentaires (auxiliaires, immobilisations) sont tracés séparément dans `Balance.mission_id` + `Balance.type`, pas dans `Mission1.balances`.
- **Collection `MappingImport`** : conçue librement côté développement, avec deux contraintes imposées — un mapping est identifié par `(id_client, logiciel_comptable)`, et chaque sauvegarde crée une nouvelle version horodatée (`version`, `created_at`) plutôt que d'écraser la précédente.
- **Contrôles avant import d'un fichier complémentaire** (`api/src/services/verification_fichier_service.py`) — provisoires : ce sont des **alertes**, jamais un refus (l'utilisateur annule ou importe quand même). Type : alerte si moins de la moitié des comptes reconnus relèvent de la famille attendue (clients 411/412/418 et fournisseurs 401/402/408 — les comptes rapprochés par l'IPE, `RACINES_COLLECTIFS` —, 2x immobilisations) — seuil `TODO(décision)` ; codes tiers alphanumériques = non vérifiable, pas d'alerte. Exercice : alerte si des années sont lues (nom du fichier, lignes de titre) et qu'aucune n'est l'exercice audité — tolérance exacte `TODO(spec)`.
- **Action « Retirer »** : archive la version active (`actif=False` + `retrait` {utilisateur, commentaire ≥ 15 caractères, horodatage}), rien n'est supprimé ; utilisateur identifié obligatoire. La version précédente n'est **pas** réactivée. Si le fichier avait servi à une validation IPE positive, celle-ci est invalidée automatiquement (comme un remplacement).

- **Balance générale N — import V2** (`api/src/services/balance_generale_service.py`, `POST /api/v1/missions/<id>/balance-generale`, carte « Balance générale » de Fichiers complémentaires) : remplacement de la balance N d'une mission **existante** ; la création de mission reste sur l'import V1. Document `Balance` de **même forme** que l'import V1 (lu par `model.py` sans changement), remplacé à la **même position** dans `Mission1.balances` (la V1 lit N en `[0]`, N-1 en `[1]`) ; l'ancien document n'est jamais supprimé (`remplace_balance_id`). Invalide une validation IPE positive.
- **Sous-totaux d'une balance générale** (règle validée, complétée) : une ligne est écartée si son numéro est le préfixe d'autres comptes du fichier **et** si, pour les trois paires (ouverture, mouvements, solde final), ses montants égalent la somme de ces comptes, **en brut ou en net** (débit − crédit) ; numéros les plus longs d'abord (pas de double comptage) ; **jamais de lecture du libellé** ; lignes écartées tracées et visibles.
- **Ligne ambiguë** (forme de sous-total, montants qui ne correspondent pas) : ni gardée ni écartée en silence. Alerte avant l'enregistrement avec l'écart par paire ; l'auditeur choisit « Écarter » ou « Garder » ; chaque choix relance la vérification (le parent peut changer de statut) ; l'import est refusé tant qu'une ligne n'a pas de décision. Choix tracé (utilisateur, horodatage) dans le document Balance et dans `Mission1.balance_generale_remplacements`.
- **Équilibre** : après retrait des sous-totaux, total débit = total crédit pour chaque paire, sinon alerte avec l'écart (alerte, pas un refus).
- **Données V1 dérivées non recalculées** au remplacement de la balance N (`balance_variation`, `grouping`, `efi`) — `TODO(décision)` pour le recalcul. Bandeau « Calculée sur une version précédente de la balance générale (version X, remplacée le …) » sur les étapes qui les utilisent (`DONNEES_PAR_ETAPE` dans `balance_generale_service.py` : seuils, analyses quantitative/qualitative, décision finale, états financiers, revue). Une donnée est considérée à jour si son empreinte a changé depuis le remplacement (recalcul par la V1, ex. étape 9 pour `balance_variation`/`grouping` ; `efi` n'est jamais recalculé).
- **Mesure d'impact** : `api/mesure_impact_sous_totaux.py --uri … [--base …]`, lecture seule (accès limité à `find`/`find_one`). **Ne la lancer sur aucune autre base que celle de développement sans accord explicite.**

## Décisions prises durant le développement (verrou IPE) — provisoires, à documenter/réviser avec CAC-IPE-01

Voir `docs/PLAN_verrou_IPE.md` pour le détail technique. Décisions tranchées pour pouvoir coder, explicitement provisoires :

- **`verrou_applicable`** : chaque mission fige, à sa création, l'état du flag global `IPE_VERROU_ACTIF` dans `Mission1.ipe.verrou_applicable` (jamais recalculé ensuite). Mission avec `verrou_applicable=true` et `ipe_fiabilite_validee` inconnu (absent/`null`) → **bloquée** (prudence par défaut). Mission avec `verrou_applicable=false` → **« antérieure au verrou »**, jamais bloquée, signalée comme telle à l'écran.
- **Validation sans contrôle de rôle** : en l'absence de tout système d'authentification/droits sur les missions (point de sécurité connu, ci-dessus), la validation manager de `ipe_fiabilite_validee` est enregistrée sans vérifier qui valide ; `utilisateur_id` à `null` est accepté dans l'historique pour cette ossature.
- **⚠️ Ne jamais activer `IPE_VERROU_ACTIF` en production tant que les droits (qui valide ?) et la spec CAC-IPE-01 (rattachement tiers↔collectif, orphelins, conditions de `TRUE`, procédure alternative CAC-045) ne sont pas intégrés.** Le flag reste à `false` par défaut précisément pour ça. (La tolérance est fixée par la ligne CAC-044.)
- **R4 croisé** : confirmé hors périmètre, non développé (inchangé).
- **Liste des endpoints verrouillables** : un paramètre unique (`ENDPOINTS_VERROUILLABLES` dans `api/src/services/verrou_ipe_service.py`), pas des conditions dispersées — son contenu exact reste une **décision métier à confirmer**, déduite du séquencement ci-dessus, pas une règle actée par CAC-IPE-01.
- **Rattachement tiers ↔ compte collectif, traitement des orphelins, conditions de passage à `TRUE`** : `TODO(spec: CAC-IPE-01 §2)`, non tranchés — voir le code pour les hypothèses de travail explicitement marquées comme telles. Comptes rapprochés, périmètre IPE-3 et tolérance d'écart : tranchés par la grille de vérification (lignes CAC-042 et CAC-044).
- **Circuit de revue** (`api/src/services/revue_ipe_service.py`) : statuts `en_cours` → `soumis_pour_revue` → `valide`, retour `en_attente_correction` sur demande du manager ; `ipe_fiabilite_validee` reste le champ de blocage et vaut `True` seulement au statut `valide`. Un écart au-delà de la tolérance le force à `False` (ligne CAC-044).
- **Qualification d'un écart** = une cause choisie dans `CAUSES_ECART` + un commentaire, par compte collectif. Liste **provisoire** issue du cahier des charges §2.3.4 (« Cut-off », « Erreur d'imputation », « En cours de justification », « Partie liée ») — `TODO(spec: CAC-IPE-01)`, à modifier à ce seul endroit. Exigée pour soumettre et pour valider ; une simple remarque ne qualifie pas.
- **Demandes de correction** : remarques de type `demande_correction` (dont celle créée par « Demander une correction ») ; non traitées, elles bloquent la validation (pas la re-soumission). **Une demande de correction ne peut pas être créée sans utilisateur identifié.** Seul l'auteur enregistré, identifié, peut marquer une remarque traitée ou la rouvrir, et « traitée » seulement après la réponse de l'auditeur — contrôle sur l'utilisateur envoyé par le frontend, **pas un contrôle d'accès** (`TODO(décision)` : rôles). Un utilisateur non identifié ne peut marquer aucune remarque ; une remarque informative d'auteur non identifié reste donc non traitable, sans conséquence (elle ne bloque rien).
- **Rapprochement exigé avant « Soumettre pour revue »** (décision du 20/10/2026), serveur et écran : le rapprochement doit avoir été lancé **sur les versions actuelles des fichiers**. Chaque rapprochement enregistre les fichiers utilisés (`ipe.fichiers_evalues`) ; si un fichier a été remplacé, importé ou retiré depuis, la soumission est refusée avec la raison (« Relancez le rapprochement : le fichier « … » a été remplacé. »). `revue_ipe_service.refus_rapprochement`. Modules exigés : `TODO(spec: CAC-IPE-01)`.
- **Gel après soumission** : la qualification des écarts et la justification des modules non évaluables ne sont modifiables qu'« En cours » ou « En attente de correction ».
- **Modules non évaluables** : une justification écrite par module concerné est exigée **dès « Soumettre pour revue »** (comme la qualification des écarts) et à nouveau à la validation ; leur traitement métier reste `TODO(spec: CAC-IPE-01)`.
- **Longueur minimale de 15 caractères** pour tout commentaire du circuit (validation, invalidation, demande de correction, qualification d'écart, justification).
