# PLAN — Lot B : paramètres de circularisation de la mission

Statut : **plan à valider, aucun code écrit.** Rédigé le 25/11/2026. Ce plan suit `docs/PLAN_modeles_cabinet.md` (lot B), après le chargement des 8 lettres du cabinet (commit `fa329ef`) et l'aperçu rendu par docxtpl (commit `5f8760e`).

## 1. Objet

Remplir les champs des lettres du cabinet que l'outil ne sait pas encore alimenter. Aujourd'hui, l'aperçu les affiche « [champ manquant] » et la génération les refuserait :

| Champ | Lettres qui l'utilisent |
|---|---|
| `date_courrier` | C1, C2, C3, C5 |
| `date_cloture` | C1, C2, C3, C5 |
| `reference_mission` | C1, C2, C3 |
| `chef_mission_email` | C1, C2, C3, C5 (texte et lien e-mail) |
| `fonction_signataire` | C1, C2, C3, C5 |
| `tiers_ville` | C1, C2, C5 (dans une condition pour C1 et C2) |
| `tiers_adresse_postale` | C3 seulement |

Hors de ce lot : `associe_nom` et `associe_email`, qui ne servent qu'aux variantes EC, non proposées tant que le type de mission n'existe pas (`VARIANTE_PAR_DEFAUT`, `TODO(décision)`).

## 2. Source de chaque champ

« Déjà en base » signifie que la donnée existe dans une collection existante, sans changement de `api/src/model.py`.

| Champ | Source proposée | Déjà en base ? | Où la saisir sinon | Décision |
|---|---|---|---|---|
| `date_courrier` | Date du jour de la génération, ou date saisie dans les paramètres de circularisation de la mission | Non | Paramètres de circularisation (mission) | `TODO(décision)` : date automatique (jour de la génération) ou saisie ? Format proposé : « 16 novembre 2026 », non confirmé (Q3 du plan des modèles). |
| `date_cloture` | `Mission1.date_fin`, la date de fin d'exercice saisie à la création de la mission (format « AAAA-MM-JJ ») | **Oui** (mission) | Valeur modifiable dans les paramètres de circularisation (Q6 du plan des modèles) | `TODO(décision)` : reprise seule, ou reprise modifiable ? Même question de format que `date_courrier`. |
| `reference_mission` | Rien en base | Non | Paramètres de circularisation (mission) | `TODO(décision)` : saisie libre, ou numérotation du cabinet (règle à fournir) ? |
| `chef_mission_email` | `Mission1.responsable_id`, puis `Personnel.email` (5 missions sur 6 ont un responsable en base de développement) | **Oui**, indirectement | Remplaçable dans les paramètres de circularisation | `TODO(décision)` : le « responsable » de la mission (aujourd'hui souvent un Senior Manager) est-il bien le chef de mission des lettres ? |
| `fonction_signataire` | `Client_db.responsable_function`, la fonction du dirigeant sur la fiche client (lettre signée par l'entité) | **Oui** (fiche client), mais vide pour une partie des clients | Remplaçable dans les paramètres de circularisation | `TODO(décision)` : reprise de la fiche client modifiable par mission, ou correction obligatoire sur la fiche client ? |
| `tiers_ville` | Nouveau champ `ville` dans l'annuaire des tiers du client (`CirCoordonnees`, fenêtre « Compléter ») | Non : l'adresse actuelle est un seul texte libre, parfois avec la ville dedans | Fiche tiers (annuaire, réutilisée d'une mission à l'autre) | Aucun découpage automatique des adresses existantes. Ville facultative ? `TODO(décision)`, voir Q7. |
| `tiers_adresse_postale` (C3) | Composée à partir de la fiche tiers (adresse + ville), ou champ propre aux avocats | Non | Fiche tiers | `TODO(décision)`. De plus, il n'y a pas de population Avocats (« à saisir », CAC-CIR-01) : la lettre C3 ne peut servir à personne tant que cette population n'existe pas. |

## 3. Proposition technique

- **Stockage.** Un sous-document `Mission1.circularisation.parametres` est écrit par un **nouveau service** `parametres_circularisation_service.py`, jamais par `model.py` ni par une route `/cors`. Chaque modification crée une nouvelle version : valeurs, auteur, date. L'historique est conservé et chaque modification est tracée au Journal d'audit (module « Courriers »).
- **Valeurs reprises.** Pour `date_cloture`, `chef_mission_email` et `fonction_signataire`, on enregistre seulement une **valeur remplacée**. La valeur utilisée est la valeur remplacée si elle existe, sinon la source (mission, responsable, fiche client). L'écran affiche la source (« repris de la fiche client »), et une correction de la fiche client se propage tant que rien n'a été remplacé.
- **Fusion.** `courriers_service.valeurs_fusion` reçoit les paramètres de la mission. Aperçu et génération restent alimentés par **la même fonction**, donc l'aperçu reste identique au Word.
- **Mise en forme des valeurs.** Elle se fait au même endroit, côté serveur : les dates, et le solde de C1, qui s'affiche aujourd'hui brut, par exemple « -600000.0 ». Format en attente de décision (Q3 du plan des modèles).
- **Écran.**
  - Une carte « Paramètres de circularisation » à l'étape 1 de Courriers, au-dessus du tableau des modèles. Elle reprend la disposition des cartes existantes et respecte la charte. Chaque champ montre sa valeur, sa source et le bouton « Modifier », avec un commentaire de 15 caractères au moins, comme les autres saisies tracées.
  - Un champ « Ville » dans la fenêtre « Compléter » des coordonnées.
- **Génération.** Aujourd'hui `produire` refuse un champ vide, **même si une condition retire la ligne** (cas de `tiers_ville` pour C1 et C2). Il faudra décider quels champs sont facultatifs (Q7).

## 4. Tests prévus

- Service : version et historique des paramètres, valeur remplacée prioritaire sur la source, source absente (client sans fonction renseignée, mission sans responsable), Journal d'audit.
- Fusion : chaque champ du tableau, ses formats et le cas « source absente ».
- Aperçu : pour chaque lettre CAC, plus aucun « [champ manquant] » quand tout est renseigné, et un texte toujours identique au Word rempli (test existant étendu).
- Parcours : la carte « Paramètres de circularisation » (modification d'un champ) et le champ Ville dans « Compléter ».

## 5. Questions à trancher

- **Q1** `date_courrier` : date du jour de la génération (automatique) ou date saisie ?
- **Q2** Formats : dates en toutes lettres (« 16 novembre 2026 ») ? Solde de C1 « 1 202 665 FCFA, solde débiteur », sens vu des livres de l'entité ?
- **Q3** `date_cloture` : reprise de la fin d'exercice de la mission, modifiable dans les paramètres ?
- **Q4** `reference_mission` : saisie libre, ou règle de numérotation du cabinet (laquelle) ?
- **Q5** `chef_mission_email` : le responsable de la mission est-il le chef de mission ? Peut-on le remplacer par mission ?
- **Q6** `fonction_signataire` : reprise de la fiche client modifiable par mission, ou fiche client seule ?
- **Q7** Champs facultatifs : la génération doit-elle accepter une ville ou une adresse vide quand la lettre retire la ligne (`{%p if %}`) ?
- **Q8** C3 Avocats : `tiers_adresse_postale` composée de l'adresse et de la ville, ou champ propre ? Et d'où vient la population des avocats (CAC-CIR-01) ?

## 6. Hors périmètre

- Le type de mission CAC / EC, les champs `associe_nom` et `associe_email`, et le choix de la variante.
- L'import Excel du référentiel des tiers (lot 4 du plan de génération).
- La génération et l'envoi : aucun envoi réel par l'outil.
