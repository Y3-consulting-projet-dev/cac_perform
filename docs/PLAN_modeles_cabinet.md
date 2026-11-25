# Plan — intégration des modèles de lettres du cabinet

Statut : plan du 16/11/2026, mis à jour le 25/11/2026. Lot A fait
(`b48c555`) ; chargement en base fait (`fa329ef`, voir lot C) ; lots B et D
non faits.

**Mise à jour du 25/11/2026 — lettres EC retirées.** Les lettres d'expertise
comptable (EC) n'ont rien à voir avec CAC PERFORM : originaux, copies
converties et modèles en base supprimés (git garde l'historique). Il n'y a
plus de variante ni de choix selon le type de mission : une seule lettre du
cabinet par type de tiers.

Source : `docs/modeles_cabinet/`, 4 fichiers Word de commissariat aux comptes
(Clients, Fournisseurs, Avocats, Banques), aucun modèle Bailleurs. Les originaux ne sont
**jamais modifiés** : la conversion travaille sur des copies. Règles
habituelles : rien dans `model.py` ni `/cors`, charte, test de parcours, fins
de ligne, commits sur version2.

## 0. Constats de l'analyse (lecture seule)

1. **Liens e-mail erronés.** Les adresses affichées (`georges.yaoyao@ycubeac.com`,
   `[e-mail du chef de mission]@ycubeac.com`) sont des liens Word dont la cible
   réelle est une ancienne adresse `@ci.gt.com` (ex. `elsa.pitah@ci.gt.com`,
   `fidel.kouakoussui@ci.gt.com`, `Anelone.konan@ci.gt.com`). Un clic dans le
   Word ou le PDF écrirait à la mauvaise personne. → Q2.
2. **Destinataire incomplet** dans Clients et Fournisseurs : une seule ligne
   (« Monsieur le Directeur général de ……… », « ------------------------------, »),
   aucune ligne d'adresse ni de ville. Avocats (2 lignes pointillées) et Banques
   (« A l'attention de / Adresse / Ville ») en ont. → Q1.
3. Les lettres n'ont **ni en-tête ni logo** : elles sont émises par l'entité
   auditée (signature « Le Directeur général » / « Le Gérant ») sur son papier.
4. Plusieurs repères sont **découpés en plusieurs morceaux de texte Word**
   (« Le / Directeur gén / é / ral », « Abidjan, le / …… / ……. / . ») : la copie
   regroupe chaque balise dans un seul morceau (« run ») en gardant la mise en
   forme du premier ; un test le vérifie sur les 4 copies.
5. Avocats (C3) et Banques (C5) **n'ont pas encore de population** (source à
   confirmer par CAC-CIR-01) : leurs modèles seront convertis et chargés, mais
   ne pourront produire de lettre réelle qu'une fois ces populations disponibles.
6. Les C1 et C2 actifs dans la base sont un même fichier
   « CR01_QRA_Outil de veille réglementaire_20260827.docx », qui n'est pas une
   lettre de circularisation. → Q7.

## 1. Champs convertis (proposition)

| Repère dans l'original | Balise docxtpl | Source |
|---|---|---|
| « Abidjan, le …… » | `Abidjan, le {{ date_courrier }}` | date de génération (« 16 novembre 2026 ») |
| Avocats : 2 lignes « ………. » | `{{ tiers_raison_sociale }}` / `{{ tiers_adresse_postale }}` | référentiel des tiers (adresse, BP, ville) |
| Banques : « A l'attention de », « Adresse », « Ville » | `… de {{ tiers_raison_sociale }}`, `{{ tiers_adresse }}`, `{{ tiers_ville }}` | référentiel des tiers |
| Clients : « Monsieur le Directeur général de ……… » | `… de {{ tiers_raison_sociale }}` | référentiel des tiers |
| Fournisseurs : « ------------------------------, » | `{{ tiers_raison_sociale }},` | référentiel des tiers |
| « Nos Réf : » | `Nos Réf : {{ reference_mission }} / {{ tiers_numero }}` | mission + compte du tiers |
| « [date de clôture] » | `{{ date_cloture }}` | paramètres de circularisation (défaut : fin de l'exercice de la mission) |
| « [N] » (Fournisseurs) | `{{ exercice }}` | mission |
| Clients : « Solde au [date de clôture] : » | `Solde au {{ date_cloture }} : {{ solde }}` | population photographiée, format français + sens (« 1 202 665 FCFA, solde débiteur ») |
| « [e-mail du chef de mission]@ycubeac.com » | `{{ chef_mission_email }}` | paramètres de circularisation |
| « Le Directeur général » / « Le Gérant » | `Le {{ fonction_signataire }}` | fiche client (fonction du responsable) |
| « Georges YAO-YAO », `georges.yaoyao@ycubeac.com` | inchangés | `TODO(décision : signataire fixe ou associé de la mission)` |
| Clients : « P.J.- relevés de comptes » | inchangé | aperçu : « relevé à joindre manuellement », `TODO(décision)` |

Génération refusée tant qu'un champ utilisé par le modèle est vide, avec la
liste des champs manquants (décision Q4 du plan de génération).

## 2. Lots (arrêt après chacun)

- **Lot A — conversion (fait, `b48c555`).** Script reproductible
  `api/convertir_modeles_cabinet.py` : lit les originaux, écrit les 4
  copies converties dans `api/src/modeles/courriers/`, ne touche jamais
  `docs/modeles_cabinet/`. Tests : chaque balise tient dans un seul run, aucun
  repère « …… », « [..] » ou « ------ » ne reste, texte hors balises identique à
  l'original, mise en page (marges, tailles de page, styles) identique.
- **Lot B — paramètres de circularisation de la mission** : plan détaillé dans
  `docs/PLAN_parametres_circularisation.md` (référence de mission, date de
  clôture, date du courrier, e-mail du chef de mission, fonction du
  signataire, ville du tiers). Plus de type de mission CAC / EC ni d'associé.
- **Lot C — bibliothèque (chargement fait, `fa329ef`).** C1, C2, C3, C5 chargés
  comme nouvelles versions **provisoires** par `api/charger_modeles_cabinet.py`
  (idempotent, bouton « Valider le modèle » inchangé) ; une seule lettre par
  type de tiers, sans variante. C4 Bailleurs sans modèle, reste « à importer ».
  Restent à faire : référentiel des tiers enrichi (boîte postale, ville, pays,
  contact, fonction, téléphone) dans la saisie existante — l'import Excel reste
  le lot 4 du plan de génération ; aperçu Clients : « relevé à joindre
  manuellement ».
- **Lot D — exemples et contrôle visuel.** Une lettre Word de chaque modèle (4)
  sur une mission fictive, puis capture de chaque page à côté de l'original.

## 3. Questions avant de coder

- **Q1** Clients et Fournisseurs n'ont qu'une ligne de destinataire : y mettre
  la raison sociale seule (mise en page inchangée, recommandé), ou ajouter des
  lignes adresse / ville (la mise en page bouge d'une ou deux lignes) ?
- **Q2** Liens e-mail vers d'anciennes adresses `@ci.gt.com` : les retirer dans
  les copies en gardant exactement l'apparence (recommandé), ou les faire
  pointer vers l'adresse affichée ?
- **Q3** Formats : date en toutes lettres (« 16 novembre 2026 ») ; solde
  « 1 202 665 FCFA, solde débiteur » (sens vu des livres de l'entité). D'accord ?
- **Q4** Versionner dans git les copies converties (`api/src/modeles/courriers/`,
  nécessaires au déploiement) ? Et les originaux de `docs/modeles_cabinet/`
  (aujourd'hui non suivis) ?
- **Q5** Captures du lot D : il faut un moteur de rendu. LibreOffice n'est
  toujours pas installé (installation annulée le 26/10). Le réinstaller (à
  accepter à l'écran, utile aussi pour le PDF), ou utiliser Word sur ce poste
  uniquement pour les captures de contrôle ?
- **Q6** Date de clôture : reprise de la fin d'exercice de la mission par
  défaut, modifiable dans les paramètres de circularisation ?
- **Q7** Remplacer les C1 et C2 actifs de la base (fichier « Outil de veille
  réglementaire ») par les nouvelles versions : ils restent dans l'historique,
  rien n'est supprimé. D'accord ?
