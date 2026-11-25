# PLAN — Lot B : paramètres de circularisation de la mission

Statut : **plan validé en partie, aucun code écrit.** Rédigé le 25/11/2026 et mis à jour le même jour avec les réponses. Ce plan suit `docs/PLAN_modeles_cabinet.md` (lot B), après le chargement des lettres du cabinet (commit `fa329ef`) et l'aperçu rendu par docxtpl (commit `5f8760e`). Les lettres d'expertise comptable (EC) ont été retirées : il n'y a plus de type de mission CAC / EC, ni de champs d'associé.

**Avant de coder**, trois points restent à confirmer avec le responsable : la source de `chef_mission_email` (§2), l'affichage du sens du solde (§2) et la règle de numérotation de `reference_mission` (§2).

## 1. Objet

Remplir les champs des 4 lettres du cabinet que l'outil ne sait pas encore alimenter. Aujourd'hui, l'aperçu les affiche « [champ manquant] » et la génération les refuserait :

| Champ | Lettres qui l'utilisent |
|---|---|
| `date_courrier` | C1, C2, C3, C5 |
| `date_cloture` | C1, C2, C3, C5 |
| `reference_mission` | C1, C2, C3 |
| `chef_mission_email` | C1, C2, C3, C5 (texte et lien e-mail) |
| `fonction_signataire` | C1, C2, C3, C5 |
| `tiers_ville` | C1, C2, C5 (dans une condition pour C1 et C2) |
| `tiers_adresse_postale` | C3 seulement |

Il faut aussi fixer le format du solde de C1 (`solde`, déjà alimenté mais affiché brut).

## 2. Source de chaque champ (décisions)

| Champ | Source retenue | Où le modifier | État |
|---|---|---|---|
| `date_courrier` | Par défaut, le **jour de la génération**, modifiable avant de générer (un auditeur prépare parfois les lettres la veille de l'envoi). La date retenue est **enregistrée avec le courrier** (`CirDocument`). | Au moment de générer | Décidé (Q1) |
| `date_cloture` | **`Mission1.date_fin`** (fin d'exercice saisie à la création de la mission) | Remplaçable dans les paramètres de circularisation | Décidé (Q3) |
| `reference_mission` | **Saisie libre** dans les paramètres de circularisation de la mission | Paramètres de circularisation | Décidé pour la saisie ; règle de numérotation : `TODO(décision)`, à confirmer avec le responsable |
| `chef_mission_email` | **`Mission1.responsable_id`, puis `Personnel.email`** | Remplaçable dans les paramètres de circularisation | `TODO(décision)` : le « responsable de la mission » est-il bien le chef de mission dont l'e-mail figure sur la lettre ? À confirmer avec le responsable ; source gardée en attendant (Q5) |
| `fonction_signataire` | **`Client_db.responsable_function`** (fonction du dirigeant sur la fiche client ; vide pour une partie des clients) | Remplaçable par mission, dans les paramètres de circularisation | Décidé (Q6) |
| `tiers_ville` | Nouveau champ **Ville** dans l'annuaire des tiers du client (`CirCoordonnees`, fenêtre « Compléter »). Pas de découpage automatique des adresses existantes. | Fiche tiers | Décidé ; facultatif pour C1 et C2 (Q7) |
| `tiers_adresse_postale` (C3) | **Aucun champ pour l'instant** : `TODO(décision)`. Il n'y a pas encore de population Avocats. | — | Hors lot B, en attendant la spec CAC-CIR-01 (Q8) |

### Formats (Q2)

- **Dates** (`date_courrier`, `date_cloture`) : en toutes lettres, par exemple « 16 novembre 2026 ».
- **Solde** (C1) : séparateur des milliers, sans décimales, suivi de « FCFA », par exemple « 600 000 FCFA ».
- **Sens du solde** (débiteur ou créditeur) : `TODO(décision)`, à confirmer avec le responsable. Aucun libellé n'est inventé d'ici là.

### Champs facultatifs à la génération (Q7)

Un champ ne bloque pas la génération quand la lettre retire sa ligne s'il est vide, c'est-à-dire quand il est dans une condition `{%p if … %}`. C'est le cas de `tiers_adresse` et `tiers_ville` pour C1 et C2. **Tous les autres champs restent obligatoires** : la génération est refusée, et l'outil affiche la liste des champs manquants. La liste des champs facultatifs est déduite des conditions du modèle, pas recopiée à la main.

### Date du courrier et suivi des relances (Q1, précision)

Le **J0 du suivi reste la date d'envoi saisie dans Suivi des réponses** : c'est l'envoi réel qui fait courir les relances. La date du courrier sert seulement de **valeur proposée** pour la date d'envoi, et l'auditeur peut la changer. **Le calcul actuel des échéances (`CADENCE_RELANCES`) n'est pas modifié.**

## 3. Proposition technique

- **Stockage.** Un sous-document `Mission1.circularisation.parametres` est écrit par un **nouveau service** `parametres_circularisation_service.py`, jamais par `model.py` ni par une route `/cors`. Chaque modification crée une nouvelle version : valeurs, auteur, date. L'historique est conservé et chaque modification est tracée au Journal d'audit (module « Courriers »).
- **Valeurs reprises.** Pour `date_cloture`, `chef_mission_email` et `fonction_signataire`, seule une **valeur remplacée** est enregistrée. La valeur utilisée est la valeur remplacée si elle existe, sinon la source (mission, responsable, fiche client). L'écran affiche la source, par exemple « repris de la fiche client ».
- **Fusion et formats.** `courriers_service.valeurs_fusion` reçoit les paramètres de la mission et met en forme les dates et le solde côté serveur. L'aperçu et la génération restent alimentés par la **même fonction**, donc l'aperçu reste identique au Word.
- **Génération.** `produire` ignore les champs dans une condition `{%p if %}` quand ils sont vides (Q7). Il enregistre la date du courrier retenue avec le document.
- **Suivi des réponses.** La date d'envoi est pré-remplie avec la date du courrier enregistrée, et reste modifiable. Les échéances ne changent pas.
- **Écran.**
  - Une carte « Paramètres de circularisation » à l'étape 1 de Courriers, au-dessus du tableau des modèles. Elle respecte la charte. Chaque champ montre sa valeur, sa source et le bouton « Modifier », avec un commentaire de 15 caractères au moins, comme les autres saisies tracées.
  - Un champ « Ville » dans la fenêtre « Compléter » des coordonnées.
  - Un champ « Date du courrier » dans la fenêtre de génération, pré-rempli avec le jour.

## 4. Tests prévus

- Service : versions et historique des paramètres, valeur remplacée prioritaire sur la source, source absente (client sans fonction, mission sans responsable), Journal d'audit.
- Fusion : chaque champ, ses formats (dates en toutes lettres, « 600 000 FCFA ») et le cas « source absente ».
- Génération : un champ facultatif vide n'empêche pas la génération, un champ obligatoire vide l'empêche avec sa liste, et la date du courrier est enregistrée.
- Suivi : la date d'envoi proposée vaut la date du courrier, et les échéances sont inchangées.
- Aperçu : pour chaque lettre, plus aucun « [champ manquant] » quand tout est renseigné, et un texte toujours identique au Word rempli (test existant).
- Parcours : la carte « Paramètres de circularisation », le champ Ville dans « Compléter » et la date du courrier.

## 5. Questions

Réponses obtenues le 25/11/2026 :

| Question | Réponse |
|---|---|
| Q1 `date_courrier` | Le jour de la génération, modifiable, enregistré avec le courrier ; ce n'est pas le J0 du suivi |
| Q2 Formats | Dates en toutes lettres ; solde « 600 000 FCFA » |
| Q3 `date_cloture` | `Mission1.date_fin`, modifiable |
| Q4 `reference_mission` | Saisie libre |
| Q6 `fonction_signataire` | Fiche client, remplaçable par mission |
| Q7 Champs facultatifs | Seulement ceux qu'une condition retire |
| Q8 C3 Avocats | Hors lot B (`tiers_adresse_postale` : `TODO(décision)`) |

**En attente (responsable) :**
- **Q5** : responsable de la mission = chef de mission ?
- **Q2** : affichage du sens du solde.
- **Q4** : règle de numérotation de la référence.

## 6. Hors périmètre

- La population Avocats et `tiers_adresse_postale` (spec CAC-CIR-01).
- L'import Excel du référentiel des tiers (lot 4 du plan de génération).
- Tout envoi réel par l'outil.
