# PLAN — IPE : procédure alternative (CAC-045) et alertes (CAC-046)

Statut : **plan à valider, aucun code écrit.** Rédigé le 17/11/2026, après le lot qui applique les lignes CAC-042, CAC-044 et CAC-116 de la grille de vérification (voir CLAUDE.md, section « Grille de vérification officielle »).

## 1. Ce que demande la grille

Source : grille de vérification officielle, onglet « Fonctionnalités ». Texte recopié tel quel.

| Ligne | Fonctionnalité | Comportement attendu | Comment vérifier | Priorité · phase | Source |
|---|---|---|---|---|---|
| CAC-045 | Procédure alternative : éligibilité et validation en 4 niveaux | Seulement si IPE inexistante, non extractible dans les délais ou écart réconcilié ; description > 50 caractères ; validation Senior → Manager → Associé (justification obligatoire) ; log IPE_ALTERNATIVE_APPROVED. | Tenter de débloquer sans justification Associé → refus. | Critique · P0 | IPE-01 v1.1 §6 |
| CAC-046 | Alertes IPE obsolète et IPE non signée | IPE extraite plus de 7 j avant la balance → alerte ; IPE validée sans Manager → alerte. | Cas test pour chaque alerte. | Moyenne · P0 | IPE-01 v1.0 §4 |

Lignes liées : CAC-043 (cycle bloqué tant que l'IPE n'est pas fiable) et CAC-044 (au-delà de la tolérance, « procédure alternative obligatoire »).

## 2. Ce qui existe après le lot du 17/11/2026

- Un écart au-delà de 1 000 FCFA met le module au statut `ecart`. Chaque rapprochement force alors `ipe_fiabilite_validee = False`, et la validation est refusée même si l'écart est qualifié (`revue_ipe_service.refus_validation`, message qui renvoie vers CAC-045). **Aucune voie ne permet aujourd'hui de rendre fiable une IPE en écart** : c'est le manque que comble CAC-045.
- Le circuit de revue existe : `en_cours` → `soumis_pour_revue` → `valide`, avec retour en `en_attente_correction`. Il trace l'auteur sous forme de texte libre (`utilisateur_id`) et ne contrôle aucun rôle.
- Un module « non évaluable » (fichier absent, ou aucun compte rapproché, ex. 410000) se valide aujourd'hui avec une simple justification écrite. C'est probablement le cas « IPE inexistante » de CAC-045 (voir Q2).
- Dates disponibles : chaque fichier complémentaire porte `date_import`, une date technique d'enregistrement. **Aucune date d'extraction de l'IPE ni date d'arrêté de la balance n'est enregistrée.** La balance générale V1 n'a même pas de `date_import`.
- Utilisateurs : `Personnel` porte `role` (Administrateur, Manager, Auditeur Senior, Auditeur, Stagiaire) et `grade` (Pre-emploi … Senior Manager). **Il n'y a ni rôle ni grade « Associé ».** Pour les missions, l'utilisateur est un nom lu dans `sessionStorage` : il n'y a ni authentification ni cloisonnement (point de sécurité connu, CLAUDE.md).

## 3. Prérequis bloquants

Sans ces trois points, CAC-045 et la seconde alerte de CAC-046 ne peuvent pas être réellement opposables :

1. **Identité vérifiée côté serveur** : qui agit, avec quel rôle. Aujourd'hui l'écran envoie un nom libre, et n'importe qui peut se déclarer « Associé ».
2. **Un rôle Associé**, et la correspondance entre Senior / Manager / Associé de la grille et les rôles et grades en base. La vigilance 8 de la grille demande aussi si « Signataire » désigne l'Associé de la mission.
3. **Les dates de CAC-046** : date d'extraction de chaque IPE et date de référence de la balance.

Je propose de coder la mécanique (états, règles, journal, alertes) **avec le même niveau de contrôle que le circuit actuel**, c'est-à-dire un utilisateur identifié mais sans contrôle de rôle, affiché comme tel à l'écran. Le contrôle de rôle se branchera sur l'authentification quand elle existera. C'est à confirmer (Q1).

## 4. CAC-045 : procédure alternative

### 4.1 Données (proposition)

Une procédure alternative **par module IPE**, stockée dans `Mission1.ipe.procedures_alternatives.<module>`. Chaque nouvelle version s'ajoute ; on ne supprime ni n'écrase rien, comme pour les autres circuits.

- `motif_eligibilite` : un des trois cas de la grille — `ipe_inexistante`, `non_extractible_dans_les_delais`, `ecart_reconcilie`.
- `description` : texte de **plus de 50 caractères**, donc 51 au minimum (« > 50 », voir Q5).
- `fichiers_references` : les versions des fichiers et des paramètres en vigueur (même mécanisme que `fichiers_references` et `parametres_evalues`).
- `niveaux` : une liste ordonnée Senior → Manager → Associé. Chaque niveau porte `decision` (approuvé / refusé), `justification`, `utilisateur_id`, `role_declare` et `horodatage`.
- `statut` : `brouillon` → `en_validation` → `approuvee` ou `refusee`.

### 4.2 Règles (proposition)

- **Éligibilité** : une procédure ne peut être ouverte que sur un module au statut `ecart` ou `non_evaluable`, avec un des trois motifs. Qui choisit le motif et ce qui le prouve restent à définir (Q3).
- **Ordre strict** : le Manager ne valide pas avant le Senior, ni l'Associé avant le Manager. Un refus à un niveau renvoie au `brouillon`.
- **Justification** : obligatoire au niveau Associé, ce qui correspond au test de la grille (« sans justification Associé → refus »). Pour les deux autres niveaux, voir Q4. Longueur minimale proposée : 15 caractères, la convention du circuit, sauf règle contraire.
- **Effet** : une procédure `approuvee` rend le module **fiable par procédure alternative**. `refus_validation` cesse alors de bloquer ce module, et le relancement d'un rapprochement sur les mêmes fichiers et paramètres ne force plus la fiabilité à non fiable. La validation finale de l'IPE reste l'acte manager existant (Q6).
- **Invalidation** : si un fichier, la balance N ou un paramètre change, la procédure est périmée, comme une validation IPE aujourd'hui (`verrou_ipe_service.invalider_si_fichier_remplace`).
- **Journal** : une entrée `IPE_ALTERNATIVE_APPROVED` à l'approbation, avec chacune des étapes intermédiaires, dans `ipe.historique` et dans le Journal d'audit (module « Fiabilité IPE »).

### 4.3 Écran

Dans Fiabilité IPE, sur chaque module en écart ou non évaluable, un bouton « Ouvrir une procédure alternative » ouvre une fenêtre (`FenetreCentree.vue`) pour choisir le motif et rédiger la description, avec un compteur de caractères. Le module affiche ensuite les trois niveaux sous forme de frise, avec un badge par niveau (charte : attente en orange, approuvé en vert, refusé en rouge), et pour chacun le bouton « Approuver / Refuser » qui demande une justification. Le message actuel « procédure alternative non disponible » disparaît. Une étape est à ajouter au test de parcours.

### 4.4 Tests prévus

- Fonctions pures : éligibilité (trois motifs acceptés, tout autre refusé, module `ok` refusé), description de 50 caractères refusée et de 51 acceptée, ordre des niveaux, refus sans justification Associé (le cas de la grille), péremption sur changement de fichier ou de paramètre, absence de forçage à non fiable après approbation.
- Service, avec la base en mémoire de `tests/` : circuit complet jusqu'à `IPE_ALTERNATIVE_APPROVED`, puis validation IPE acceptée.
- Parcours : ouverture d'une procédure sur l'écart de 150 000 FCFA des données de test.

## 5. CAC-046 : alertes

Ce sont des **alertes, pas des blocages** : la grille dit « alerte », et la priorité est Moyenne. Elles s'affichent dans Fiabilité IPE et dans la barre latérale, et sont enregistrées dans le journal.

### 5.1 « IPE obsolète » : extraite plus de 7 jours avant la balance

- Il faut deux dates qui n'existent pas encore (prérequis 3). Proposition : la **date d'extraction**, saisie obligatoirement à l'import de chaque fichier complémentaire (carte de Fichiers complémentaires), et la **date de la balance**, saisie à l'import de la balance N. Voir Q7 pour savoir s'il s'agit de la date d'arrêté de l'exercice (31/12/N) ou de la date d'extraction de la balance.
- Règle : alerte si `date_balance − date_extraction_IPE > 7 jours`. Le cas de 7 jours pile est à confirmer (Q8). L'alerte porte sur le module et cite les deux dates.
- Fichiers déjà importés sans date : l'état affiché est « Date d'extraction inconnue », jamais une fausse alerte ni une absence d'alerte silencieuse.

### 5.2 « IPE non signée » : validée sans Manager

- Règle : alerte si `ipe_fiabilite_validee = True` et qu'aucun acteur de rôle Manager n'apparaît dans la validation (ou, une fois CAC-045 en place, dans les niveaux de la procédure alternative).
- Dépend des prérequis 1 et 2 : sans rôle enregistré, la règle ne peut pas être évaluée. Faute de mieux, je propose d'enregistrer dès maintenant le `role_declare` à la validation, et d'afficher « rôle non vérifié » tant qu'il n'y a pas d'authentification (Q1).
- Les validations déjà enregistrées n'ont pas de rôle : elles s'affichent « validée, rôle du validateur inconnu ». Exemple dans la base de développement : une mission Microsoft 2024 est validée (`ipe_fiabilite_validee = True`) avec des écarts enregistrés au-delà de 1 000 FCFA.

### 5.3 Tests prévus

Un cas par alerte, plus les cas limites : 7 jours et 8 jours, date inconnue, validation sans rôle, validation par un Manager.

## 6. Questions à trancher avant de coder

- **Q1** : Coder CAC-045 et CAC-046 **avant** l'authentification, avec les rôles déclarés et un affichage « rôle non vérifié », ou attendre l'authentification ?
- **Q2** : « IPE inexistante » correspond-il à un module **non évaluable** (fichier absent, ou aucun compte rapproché comme 410000) ? Ce cas devra-t-il **aussi** passer par la procédure alternative, au lieu de la simple justification actuelle ?
- **Q3** : Quelle preuve exige chaque motif ? Par exemple une pièce jointe pour « non extractible dans les délais » ? Que signifie précisément « écart réconcilié » : l'écart reste au-delà de 1 000 FCFA mais il est expliqué ?
- **Q4** : La justification est-elle obligatoire aux trois niveaux, ou seulement chez l'Associé ? Quelle longueur minimale ?
- **Q5** : Les « 4 niveaux » du titre de CAC-045 sont-ils le préparateur plus Senior, Manager et Associé ? Le préparateur peut-il être lui-même Senior ? Une même personne peut-elle valider deux niveaux ?
- **Q6** : Une procédure approuvée vaut-elle validation de la fiabilité IPE du module (`ipe_fiabilite_validee = True` sans autre acte), ou la validation manager existante reste-t-elle nécessaire ?
- **Q7** : « Avant la balance » : faut-il comparer à la date d'arrêté de l'exercice (31/12/N), ou à la date d'extraction de la balance générale ?
- **Q8** : À exactement 7 jours, faut-il une alerte (la grille dit « plus de 7 j », donc a priori non) ?
- **Q9** : Qui est l'Associé : un rôle ou grade à créer dans `Personnel`, ou l'Associé désigné sur la mission (vigilance 8, « Signataire ») ?

## 7. Découpage proposé

1. **Lot A, dates** (CAC-046, partie 1) : saisie et enregistrement de la date d'extraction et de la date de balance, alerte « IPE obsolète ». Il ne dépend pas de l'authentification.
2. **Lot B, procédure alternative** (CAC-045) : données, règles, journal `IPE_ALTERNATIVE_APPROVED`, écran, avec des rôles déclarés si Q1 le permet.
3. **Lot C, « IPE non signée »** (CAC-046, partie 2) : il s'appuie sur les rôles enregistrés au lot B.

Pour chaque lot : tests unitaires, test de parcours, contrôle des fins de ligne, mise à jour de CLAUDE.md et de l'écran Paramètres (délai de 7 jours, longueur de 50 caractères, niveaux de validation, avec la source « Grille de vérification, ligne CAC-0xx »).

## 8. Hors périmètre

- R4 croisé (toujours à arbitrer, CLAUDE.md).
- Le blocage du tirage MUS (CAC-043 et CAC-098) : l'échantillonnage n'existe pas encore.
- La refonte de l'authentification elle-même.
