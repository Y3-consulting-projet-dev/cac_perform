"""
Charge en base les 8 lettres de circularisation du cabinet converties au
lot A (api/src/modeles/courriers/, commit b48c555) : collection CirModele,
fichiers dans GridFS (cir_fichiers), comme un import à l'écran.

    Depuis api/ :
    virtualenv\\Scripts\\python.exe charger_modeles_cabinet.py
    virtualenv\\Scripts\\python.exe charger_modeles_cabinet.py --marquer-test <id_modele> [<id_modele> ...]

- Idempotent : relancé, il ne crée aucun doublon (empreinte sha256 de chaque
  fichier, voir courriers_service.charger_modeles_cabinet).
- Les modèles arrivent PROVISOIRES (filigrane sur les documents) : à valider
  à l'écran, « Valider le modèle ».
- --marquer-test : versions de modèle à marquer « test » (inactives, rien
  n'est supprimé), traitées avant le chargement.
- Aucun envoi de courrier.
"""
import argparse
import sys

from app import create_app

LIBELLES = {
    "charge": "chargé",
    "deja_charge": "déjà chargé, rien créé",
    "marque_test": "marqué « test », désactivé",
    "deja_marque_test": "déjà marqué « test », inchangé",
}


def main() -> int:
    # Console Windows (cp1252) : app.py affiche des émojis au démarrage.
    for flux in (sys.stdout, sys.stderr):
        flux.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Charger les modèles de courrier du cabinet en base.")
    parser.add_argument("--marquer-test", nargs="+", default=[], metavar="ID_MODELE",
                        help="Identifiants CirModele des fichiers de test à désactiver (rien n'est supprimé).")
    args = parser.parse_args()

    app = create_app()
    app = app[0] if isinstance(app, tuple) else app
    with app.app_context():
        from src.services import courriers_service as courriers

        try:
            for ligne in courriers.marquer_test(args.marquer_test):
                print(f"[test] {ligne['code']} · {ligne['nom_fichier']} ({ligne['_id']}) : {LIBELLES[ligne['action']]}")
            rapport = courriers.charger_modeles_cabinet()
        except ValueError as e:
            print(f"Erreur : {e}", file=sys.stderr)
            return 1

        for ligne in rapport:
            detail = f"version {ligne['version']}"
            if ligne["action"] == "deja_charge":
                detail += ", active" if ligne["actif"] else ", inactive"
            if ligne.get("archives"):
                detail += f", archive {', '.join(ligne['archives'])}"
            print(f"{ligne['code']} {ligne['variante']:<3} · {ligne['nom_fichier']} : {LIBELLES[ligne['action']]} ({detail})")
        nb = sum(1 for l in rapport if l["action"] == "charge")
        print(f"{nb} modèle(s) chargé(s), {len(rapport) - nb} déjà présent(s). "
              f"Variante proposée à l'écran : {courriers.VARIANTE_PAR_DEFAUT} (provisoire, TODO(décision)).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
