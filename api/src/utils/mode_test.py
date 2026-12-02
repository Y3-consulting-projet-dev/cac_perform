"""
Mode test sur le réseau local (config « test_reseau », api/serveur_mode_test.py).

- GET /api/v1/environnement, toujours présent : indique au client Vue s'il
  doit afficher le bandeau « Environnement de test – données fictives ».
- En mode test SEULEMENT : le client Vue compilé (clients/dist-test) est
  servi par le même serveur que l'API, pour une seule adresse et aucun
  problème de CORS. Les chemins de l'API (/api/, /cors/, /health) ne sont
  jamais servis comme des pages : une route inconnue de l'API reste une 404.

Rien n'est ajouté dans api/src/model.py ni dans les routes /cors.
"""
from pathlib import Path
from typing import Optional

from flask import abort, jsonify, send_from_directory

DOSSIER_CLIENT_PAR_DEFAUT = Path(__file__).resolve().parents[3] / "clients" / "dist-test"
PREFIXES_API = ("api", "cors", "health")


def est_chemin_api(chemin: str) -> bool:
    """Fonction pure : vrai si le chemin appartient à l'API (jamais servi comme une page du client)."""
    premier = (chemin or "").strip("/").split("/", 1)[0]
    return premier in PREFIXES_API


def fichier_a_servir(dossier: Path, chemin: str) -> Optional[str]:
    """
    Fonction pure (lecture du disque seulement) : fichier du client compilé à
    renvoyer pour un chemin, ou None pour une 404. Un fichier existant du
    dossier est renvoyé tel quel ; tout autre chemin (route de l'application
    Vue, ex. /grouping-analyse/<id>) renvoie index.html. Jamais en dehors du
    dossier, jamais pour un chemin de l'API.
    """
    if est_chemin_api(chemin):
        return None
    dossier = Path(dossier).resolve()
    if chemin:
        cible = (dossier / chemin).resolve()
        if dossier in cible.parents and cible.is_file():
            return cible.relative_to(dossier).as_posix()
    return "index.html" if (dossier / "index.html").is_file() else None


def enregistrer(app) -> None:
    """Ajoute l'indicateur d'environnement et, en mode test seulement, le client compilé."""
    mode_test = bool(app.config.get("MODE_TEST"))

    @app.route("/api/v1/environnement", methods=["GET"])
    def environnement():
        return jsonify({"success": True, "data": {"mode_test": mode_test}})

    if not mode_test:
        return

    @app.route("/", defaults={"chemin": ""})
    @app.route("/<path:chemin>")
    def client_compile(chemin):
        dossier = Path(app.config.get("DOSSIER_CLIENT") or DOSSIER_CLIENT_PAR_DEFAUT)
        fichier = fichier_a_servir(dossier, chemin)
        if fichier is None:
            abort(404)
        reponse = send_from_directory(dossier, fichier)
        if fichier == "index.html":
            # Toujours la dernière version compilée après une relance du script.
            reponse.headers["Cache-Control"] = "no-store"
        return reponse
