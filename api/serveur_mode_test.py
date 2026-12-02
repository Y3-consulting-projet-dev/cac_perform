"""
Serveur du mode test sur le réseau local du cabinet (lancé par
scripts/lancer_mode_test.ps1, qui compile d'abord le client et prépare les
données fictives).

    Depuis api/ :
    virtualenv\\Scripts\\python.exe serveur_mode_test.py [--port 8080] [--hote 0.0.0.0]

- Configuration « test_reseau » (config.py) : base cac_perform_recette,
  données FICTIVES, DEBUG désactivé, bandeau « Environnement de test ».
- Serveur waitress (pas le serveur de développement Flask) ; l'API et le
  client Vue compilé (clients/dist-test) partagent la même adresse.
- MongoDB reste sur localhost : seule l'application est joignable.
- Arrêt : Ctrl+C.
"""
import argparse
import os
import socket
import sys
from pathlib import Path

BASE_RECETTE = "cac_perform_recette"


def adresses_reseau():
    """Adresses IPv4 de ce poste hors boucle locale (pour information ; le script PowerShell affiche la bonne)."""
    try:
        return sorted({ip for ip in socket.gethostbyname_ex(socket.gethostname())[2] if not ip.startswith("127.")})
    except OSError:
        return []


def main() -> int:
    for flux in (sys.stdout, sys.stderr):
        flux.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Serveur du mode test (réseau local, données fictives).")
    parser.add_argument("--port", type=int, default=int(os.getenv("MODE_TEST_PORT", "8080")))
    parser.add_argument("--hote", default=os.getenv("MODE_TEST_HOTE", "0.0.0.0"),
                        help="Adresse d'écoute (0.0.0.0 : tout le réseau local ; 127.0.0.1 : ce poste seulement).")
    parser.add_argument("--dossier-client", default=str(Path(__file__).resolve().parent.parent / "clients" / "dist-test"))
    args = parser.parse_args()

    dossier = Path(args.dossier_client)
    if not (dossier / "index.html").is_file():
        print(f"Client compilé introuvable : {dossier}\\index.html. Lancez scripts\\lancer_mode_test.ps1.", file=sys.stderr)
        return 1

    from app import create_app
    app, nom_config = create_app("test_reseau")
    app.config["DOSSIER_CLIENT"] = str(dossier)

    # Garde-fous : jamais la base de travail, jamais le mode debug sur le réseau.
    base = app.db_manager.get_db().name
    if nom_config != "test_reseau" or base != BASE_RECETTE or app.debug:
        print(f"Refus : configuration {nom_config}, base {base}, debug {app.debug}.", file=sys.stderr)
        return 1

    from waitress import serve
    print("=" * 70)
    print(f"Mode test : base {base} (données fictives), écoute sur {args.hote}:{args.port}")
    print(f"Sur ce poste : http://127.0.0.1:{args.port}")
    for ip in adresses_reseau():
        print(f"Sur le réseau : http://{ip}:{args.port}")
    print("Arrêt : Ctrl+C")
    print("=" * 70)
    serve(app, host=args.hote, port=args.port, threads=8)
    return 0


if __name__ == "__main__":
    sys.exit(main())
