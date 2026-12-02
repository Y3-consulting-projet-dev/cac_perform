# Mode test sur le réseau local du cabinet

Permet aux collègues de tester CAC PERFORM depuis leur ordinateur, sur le réseau du cabinet, à partir d'un poste qui fait office de serveur. **Pas d'exposition sur Internet** (ni ngrok ni tunnel) : l'outil n'a pas encore d'authentification réelle.

## Ce que fait le mode test

- **Une seule adresse** : le client Vue est compilé (`clients/dist-test`, non commité) et servi par le même serveur que l'API, `http://<IP du poste>:8080`.
- **Une base séparée** : `cac_perform_recette`. La base de travail `cac_perform` n'est **jamais modifiée** : le script n'y fait que lire la liste des utilisateurs.
- **Données fictives** :
  - **SOCIÉTÉ EXEMPLE SARL** : mission 2025 avec balances N et N-1, balances auxiliaires clients et fournisseurs, fichier des immobilisations. Le rapprochement IPE est sans écart.
  - **DISTRIBUTION FICTIVE SA** : mission 2025 avec un écart de 250 000 FCFA sur les fournisseurs, et pas de fichier des immobilisations.
  - Les 4 lettres de circularisation du cabinet.
- **Comptes** : les utilisateurs de `cac_perform` sont recopiés à chaque lancement, **identité seulement** : jamais leur vrai mot de passe. Les comptes créés reçoivent un **mot de passe de test commun**, généré au hasard et affiché une seule fois.
- **Bandeau** « Environnement de test – données fictives » sur tous les écrans.
- **Sécurité** : serveur waitress (pas le serveur de développement), debug désactivé, MongoDB reste accessible depuis ce poste seulement. `IPE_VERROU_ACTIF` garde sa valeur par défaut. Aucun envoi de courrier.

## Lancer

Depuis le dossier `cac_perform`, dans PowerShell :

```powershell
powershell -ExecutionPolicy Bypass -File scripts\lancer_mode_test.ps1
```

Le script vérifie MongoDB et waitress, compile le client et prépare la base de test. Il affiche ensuite **l'adresse à donner aux collègues** (ex. `http://10.10.10.21:8080`) et démarre le serveur. **Ctrl+C** l'arrête.

Options :

| Option | Effet |
|---|---|
| `-Compte "Prénom;Nom;e-mail"` | ajoute un compte dans la base de test seulement (ex. une personne absente de `cac_perform`) ; répétable ; `;rôle;grade` en option |
| `-NouveauMotDePasse` | nouveau mot de passe de test commun à **tous** les comptes, affiché une fois |
| `-Reinitialiser` | efface la base de test et recrée tout (données fictives, comptes, nouveau mot de passe) |
| `-SansCompilation` | réutilise le client déjà compilé (lancement plus rapide) |
| `-Port 8080` | autre port d'écoute |

Pendant les tests, le poste doit rester **allumé, sans mise en veille**, avec le script lancé.

## Pare-feu Windows

Sans règle d'entrée, les collègues ne peuvent pas joindre le poste. Le script le signale au lancement.

**Avec les droits administrateur** (PowerShell, « Exécuter en tant qu'administrateur ») :

```powershell
New-NetFirewallRule -DisplayName "CAC PERFORM - mode test" -Direction Inbound -Protocol TCP -LocalPort 8080 -RemoteAddress LocalSubnet -Action Allow -Profile Private,Public
```

Pour retirer la règle après les tests :

```powershell
Remove-NetFirewallRule -DisplayName "CAC PERFORM - mode test"
```

La règle est limitée aux postes du même sous-réseau (`LocalSubnet`). Le profil `Public` n'est nécessaire que si Windows classe le réseau du cabinet comme public, ce qui est le cas du Wi-Fi « Y3-Private » sur le poste actuel.

**Sans les droits : à demander au service informatique**

1. Une règle de pare-feu entrante, **TCP 8080**, limitée au sous-réseau du cabinet, sur ce poste.
2. Reclasser le réseau « Y3-Private » en **Privé** (ou domaine) plutôt que Public.
3. Vérifier que le Wi-Fi **n'isole pas les postes entre eux** (« isolation des clients ») : sinon personne ne pourra joindre le poste, même avec le pare-feu ouvert.
4. Si possible, une **adresse IP fixe** (réservation DHCP) pour ce poste, pour que l'adresse donnée aux collègues ne change pas.

## Ce qu'il faut aux testeurs

- Un **navigateur récent** (Chrome, Edge ou Firefox) : rien à installer.
- Être sur le **réseau du cabinet** (Wi-Fi « Y3-Private » ou câble, même sous-réseau).
- Leur **e-mail professionnel** et le **mot de passe de test** communiqué de vive voix.
- Le navigateur affichera « Non sécurisé » : c'est normal en HTTP sur le réseau local.

## Règles pour les testeurs

- **N'importer aucun fichier réel d'un client** : uniquement les données fictives, ou des fichiers inventés.
- Toute personne connectée au réseau du cabinet peut ouvrir l'outil et modifier les données de test. Le nom affiché sur une action est celui du compte connecté, mais il n'y a pas encore de contrôle d'accès réel.
- Si les données de test sont abîmées : relancer avec `-Reinitialiser`.
