"""
Système de routes centralisé pour l'application CAC Perform
"""

from flask import Blueprint
from src.resources.client_resources import (
    new_cust,
    show_cust,
    show_info,
    update_cust,
    delete_cust,
    ClientResource
)
from src.resources.user_resources import (
    UserRegistrationResource,
    UserLoginResource,
    UserProfileResource,
    UserListResource,
    UserManagementResource,
    UserPasswordResource,
    UserStatsResource,
    UserMetadataResource,
    UserDirectoryResource,
    UserLogoutResource,
    LegacyLoginResource
)
from src.resources.mission_resources import MissionResource
from src.resources.import_resources import ImportResource
from src.resources.ipe_resources import IpeResource
from src.resources.journal_resources import JournalResource
from src.resources.parametres_resources import ParametresResource
from src.resources.circularisation_resources import CircularisationResource
from src.resources.courriers_resources import CourriersResource
from src.resources.suivi_reponses_resources import SuiviReponsesResource
from src.mission import mission
from src.services.verrou_ipe_service import (
    verifier_verrou_ipe,
    capturer_verrou_apres_creation_mission,
)

def register_routes(app):
    """
    Enregistre toutes les routes de l'application
    
    Args:
        app: Instance de l'application Flask
    """
    
    # ========================================
    # Routes Client (API REST moderne)
    # ========================================
    
    # Blueprint pour les clients avec préfixe
    client_bp = Blueprint('client_api', __name__, url_prefix='/api/v1/clients')
    
    # Routes RESTful modernes
    @client_bp.route('/', methods=['GET'])
    def list_clients():
        """GET /api/v1/clients/ - Liste tous les clients"""
        return ClientResource.get_all_clients()
    
    @client_bp.route('/', methods=['POST'])
    def create_client():
        """POST /api/v1/clients/ - Crée un nouveau client"""
        return ClientResource.create_client()
    
    @client_bp.route('/<client_id>', methods=['GET'])
    def get_client(client_id):
        """GET /api/v1/clients/<id> - Récupère un client spécifique"""
        return ClientResource.get_client_info(client_id)
    
    @client_bp.route('/<client_id>', methods=['PUT'])
    def update_client(client_id):
        """PUT /api/v1/clients/<id> - Met à jour un client"""
        from flask import request
        data = request.get_json()
        if data:
            data['_id'] = client_id
        return ClientResource.update_client()
    
    @client_bp.route('/<client_id>', methods=['DELETE'])
    def delete_client(client_id):
        """DELETE /api/v1/clients/<id> - Supprime un client"""
        return ClientResource.delete_client(client_id)
    
    @client_bp.route('/referentiels', methods=['GET'])
    def get_referentiels():
        """GET /api/v1/clients/referentiels - Liste les référentiels disponibles"""
        return ClientResource.get_referentiels()
    
    # Enregistrer le blueprint client
    app.register_blueprint(client_bp)
    
    
    # ========================================
    # Routes Mission (API REST moderne)
    # ========================================
    
    # Blueprint pour les missions avec préfixe
    mission_bp = Blueprint('mission_api', __name__, url_prefix='/api/v1/missions')
    
    @mission_bp.route('/', methods=['POST'])
    def create_mission():
        """POST /api/v1/missions/ - Crée une nouvelle mission"""
        return MissionResource.create_mission()

    @mission_bp.route('/', methods=['GET'])
    def get_all_missions():
        """GET /api/v1/missions/ - Liste toutes les missions"""
        return MissionResource.get_all_missions()
    
    @mission_bp.route('/<mission_id>', methods=['GET'])
    def get_mission(mission_id):
        """GET /api/v1/missions/<id> - Récupère une mission spécifique"""
        return MissionResource.get_mission(mission_id)
    
    @mission_bp.route('/<mission_id>', methods=['DELETE'])
    def delete_mission(mission_id):
        """DELETE /api/v1/missions/<id> - Supprime une mission"""
        return MissionResource.delete_mission(mission_id)
    
    @mission_bp.route('/client/<client_id>', methods=['GET'])
    def get_client_missions(client_id):
        """GET /api/v1/missions/client/<client_id> - Liste toutes les missions d'un client"""
        return MissionResource.get_client_missions(client_id)

    # --- Refonte import V2 (docs/PLAN_import_refonte.md) : plomberie des
    # fichiers complémentaires, rattachée à une mission existante. N'altère
    # aucune route mission existante ci-dessus. ---
    @mission_bp.route('/<mission_id>/balances-auxiliaires', methods=['POST'])
    def importer_balance_auxiliaire(mission_id):
        """POST /api/v1/missions/<id>/balances-auxiliaires - Importe une balance auxiliaire (clients/fournisseurs)"""
        return ImportResource.importer_balance_auxiliaire(mission_id)

    @mission_bp.route('/<mission_id>/immobilisations', methods=['POST'])
    def importer_immobilisations(mission_id):
        """POST /api/v1/missions/<id>/immobilisations - Importe le fichier des immobilisations"""
        return ImportResource.importer_immobilisations(mission_id)

    @mission_bp.route('/<mission_id>/balance-generale', methods=['GET'])
    def lire_balance_generale(mission_id):
        """GET /api/v1/missions/<id>/balance-generale - Balance générale N en vigueur et versions précédentes"""
        return ImportResource.lire_balance_generale(mission_id)

    @mission_bp.route('/<mission_id>/balance-generale', methods=['POST'])
    def importer_balance_generale(mission_id):
        """POST /api/v1/missions/<id>/balance-generale - Remplace la balance générale N (import V2)"""
        return ImportResource.importer_balance_generale(mission_id)

    @mission_bp.route('/<mission_id>/balance-generale/fraicheur', methods=['GET'])
    def fraicheur_donnees_v1(mission_id):
        """GET /api/v1/missions/<id>/balance-generale/fraicheur - Étapes V1 calculées sur une version précédente de la balance"""
        return ImportResource.fraicheur_donnees_v1(mission_id)

    @mission_bp.route('/<mission_id>/balance-generale/pistes-coherence', methods=['GET'])
    def pistes_coherence_balance(mission_id):
        """GET /api/v1/missions/<id>/balance-generale/pistes-coherence - Pistes d'analyse de l'étape 3 (lecture seule)"""
        return ImportResource.pistes_coherence(mission_id)

    @mission_bp.route('/<mission_id>/balance-generale/<balance_id>', methods=['GET'])
    def detail_balance_generale(mission_id, balance_id):
        """GET /api/v1/missions/<id>/balance-generale/<balance_id> - Détail d'une balance générale"""
        return ImportResource.detail_balance_generale(mission_id, balance_id)

    @mission_bp.route('/<mission_id>/fichiers-complementaires', methods=['GET'])
    def lister_fichiers_complementaires(mission_id):
        """GET /api/v1/missions/<id>/fichiers-complementaires - Liste les fichiers complémentaires (lecture seule)"""
        return ImportResource.lister_fichiers_complementaires(mission_id)

    @mission_bp.route('/<mission_id>/fichiers-complementaires/verification', methods=['POST'])
    def verifier_fichier_complementaire(mission_id):
        """POST /api/v1/missions/<id>/fichiers-complementaires/verification - Alertes type/exercice avant import (n'écrit rien)"""
        return ImportResource.verifier_fichier_complementaire(mission_id)

    @mission_bp.route('/<mission_id>/fichiers-complementaires/<fichier_id>/retrait', methods=['POST'])
    def retirer_fichier_complementaire(mission_id, fichier_id):
        """POST /api/v1/missions/<id>/fichiers-complementaires/<fichier_id>/retrait - Archive la version active, tracée"""
        return ImportResource.retirer_fichier_complementaire(mission_id, fichier_id)

    @mission_bp.route('/<mission_id>/fichiers-complementaires/<type_fichier>/historique', methods=['GET'])
    def historique_fichiers_complementaires(mission_id, type_fichier):
        """GET /api/v1/missions/<id>/fichiers-complementaires/<type>/historique - Versions active + archivées (lecture seule)"""
        return ImportResource.historique_fichiers_complementaires(mission_id, type_fichier)

    @mission_bp.route('/<mission_id>/fichiers-complementaires/<fichier_id>', methods=['GET'])
    def detail_fichier_complementaire(mission_id, fichier_id):
        """GET /api/v1/missions/<id>/fichiers-complementaires/<fichier_id> - Détail d'un fichier complémentaire"""
        return ImportResource.detail_fichier_complementaire(mission_id, fichier_id)

    # --- Verrou IPE (Module 1, CAC-IPE-01) — docs/PLAN_verrou_IPE.md ---
    # Écran de diagnostic, pas une étape du workflow : même logique que
    # fichiers-complementaires ci-dessus.
    @mission_bp.route('/<mission_id>/ipe', methods=['GET'])
    def obtenir_etat_ipe(mission_id):
        """GET /api/v1/missions/<id>/ipe - État IPE courant de la mission"""
        return IpeResource.obtenir_etat(mission_id)

    @mission_bp.route('/<mission_id>/ipe/evaluer', methods=['POST'])
    def evaluer_ipe(mission_id):
        """POST /api/v1/missions/<id>/ipe/evaluer - Lance le rapprochement IPE-1/2/3"""
        return IpeResource.evaluer(mission_id)

    @mission_bp.route('/<mission_id>/ipe/validation', methods=['POST'])
    def valider_ipe(mission_id):
        """POST /api/v1/missions/<id>/ipe/validation - Validation manager de la fiabilité IPE"""
        return IpeResource.valider(mission_id)

    # --- Circuit de revue du contrôle IPE — docs/PLAN_verrou_IPE.md ---
    @mission_bp.route('/<mission_id>/ipe/soumettre', methods=['POST'])
    def soumettre_ipe(mission_id):
        """POST /api/v1/missions/<id>/ipe/soumettre - Action auditeur : soumet le contrôle IPE pour revue"""
        return IpeResource.soumettre(mission_id)

    @mission_bp.route('/<mission_id>/ipe/demander-correction', methods=['POST'])
    def demander_correction_ipe(mission_id):
        """POST /api/v1/missions/<id>/ipe/demander-correction - Action manager : demande une correction"""
        return IpeResource.demander_correction(mission_id)

    @mission_bp.route('/<mission_id>/ipe/qualifications', methods=['PUT'])
    def qualifier_ecart_ipe(mission_id):
        """PUT /api/v1/missions/<id>/ipe/qualifications - Qualifie un écart (cause + commentaire)"""
        return IpeResource.qualifier_ecart(mission_id)

    @mission_bp.route('/<mission_id>/ipe/justifications-non-evaluables', methods=['PUT'])
    def justifier_non_evaluable_ipe(mission_id):
        """PUT /api/v1/missions/<id>/ipe/justifications-non-evaluables - Justifie un module non évaluable"""
        return IpeResource.justifier_non_evaluable(mission_id)

    @mission_bp.route('/<mission_id>/ipe/remarques', methods=['POST'])
    def ajouter_remarque_ipe(mission_id):
        """POST /api/v1/missions/<id>/ipe/remarques - Ajoute une remarque (générale ou sur un écart précis)"""
        return IpeResource.ajouter_remarque(mission_id)

    @mission_bp.route('/<mission_id>/ipe/remarques/<remarque_id>/reponse', methods=['PUT'])
    def repondre_remarque_ipe(mission_id, remarque_id):
        """PUT /api/v1/missions/<id>/ipe/remarques/<remarque_id>/reponse - Réponse de l'auditeur à une remarque"""
        return IpeResource.repondre_remarque(mission_id, remarque_id)

    @mission_bp.route('/<mission_id>/ipe/remarques/<remarque_id>/traitee', methods=['PUT'])
    def marquer_remarque_traitee_ipe(mission_id, remarque_id):
        """PUT /api/v1/missions/<id>/ipe/remarques/<remarque_id>/traitee - Marque (ou démarque) une remarque comme traitée"""
        return IpeResource.marquer_remarque_traitee(mission_id, remarque_id)

    # --- Journal d'audit (page B) : lecture seule, aucune route d'écriture ---

    @mission_bp.route('/<mission_id>/journal', methods=['GET'])
    def journal_audit(mission_id):
        """GET /api/v1/missions/<id>/journal - Journal d'audit filtré et paginé"""
        return JournalResource.lister(mission_id)

    @mission_bp.route('/<mission_id>/journal/export', methods=['GET'])
    def exporter_journal_audit(mission_id):
        """GET /api/v1/missions/<id>/journal/export - Export Excel du journal filtré"""
        return JournalResource.exporter(mission_id)

    # --- Circularisation, sous-lot a (docs/PLAN_circularisation.md) ---

    @mission_bp.route('/<mission_id>/circularisation', methods=['GET'])
    def lire_circularisation(mission_id):
        """GET /api/v1/missions/<id>/circularisation - État de la sélection des tiers (5 types), seuils de l'étape 5, état IPE"""
        return CircularisationResource.lire(mission_id)

    @mission_bp.route('/<mission_id>/circularisation/<type_tiers>/population', methods=['POST'])
    def constituer_population_cir(mission_id, type_tiers):
        """POST /api/v1/missions/<id>/circularisation/<type_tiers>/population - Photographie la population depuis le fichier actif"""
        return CircularisationResource.constituer_population(mission_id, type_tiers)

    @mission_bp.route('/<mission_id>/circularisation/<type_tiers>/tiers', methods=['PUT'])
    def decider_tiers_cir(mission_id, type_tiers):
        """PUT /api/v1/missions/<id>/circularisation/<type_tiers>/tiers - Retenir ou exclure un tiers (motif obligatoire)"""
        return CircularisationResource.decider_tiers(mission_id, type_tiers)

    @mission_bp.route('/<mission_id>/circularisation/<type_tiers>/mode', methods=['PUT'])
    def definir_mode_cir(mission_id, type_tiers):
        """PUT /api/v1/missions/<id>/circularisation/<type_tiers>/mode - Mode de confirmation (positif uniquement, CAC-116 : négatif refusé)"""
        return CircularisationResource.definir_mode(mission_id, type_tiers)

    @mission_bp.route('/<mission_id>/circularisation/<type_tiers>/memo', methods=['GET'])
    def lire_memo_cir(mission_id, type_tiers):
        """GET /api/v1/missions/<id>/circularisation/<type_tiers>/memo - Aperçu du mémo de sélection"""
        return CircularisationResource.lire_memo(mission_id, type_tiers)

    @mission_bp.route('/<mission_id>/circularisation/<type_tiers>/memo/soumettre', methods=['POST'])
    def soumettre_memo_cir(mission_id, type_tiers):
        """POST /api/v1/missions/<id>/circularisation/<type_tiers>/memo/soumettre - Fige et soumet le mémo pour revue"""
        return CircularisationResource.soumettre_memo(mission_id, type_tiers)

    @mission_bp.route('/<mission_id>/circularisation/<type_tiers>/memo/validation', methods=['POST'])
    def valider_memo_cir(mission_id, type_tiers):
        """POST /api/v1/missions/<id>/circularisation/<type_tiers>/memo/validation - Valide le mémo soumis"""
        return CircularisationResource.valider_memo(mission_id, type_tiers)

    @mission_bp.route('/<mission_id>/circularisation/<type_tiers>/memo/demander-correction', methods=['POST'])
    def demander_correction_memo_cir(mission_id, type_tiers):
        """POST /api/v1/missions/<id>/circularisation/<type_tiers>/memo/demander-correction - Demande une correction du mémo"""
        return CircularisationResource.demander_correction_memo(mission_id, type_tiers)

    # --- Circularisation, sous-lot b : courriers (docs/PLAN_circularisation.md) ---

    @mission_bp.route('/<mission_id>/courriers', methods=['GET'])
    def lire_courriers_cir(mission_id):
        """GET /api/v1/missions/<id>/courriers - Modèles, tiers retenus, état et valeurs de fusion"""
        return CourriersResource.lire(mission_id)

    @mission_bp.route('/<mission_id>/courriers/apercu', methods=['GET'])
    def apercu_courrier_cir(mission_id):
        """GET /api/v1/missions/<id>/courriers/apercu?type_tiers=&numero= - Aperçu rendu par docxtpl (même moteur que la génération)"""
        return CourriersResource.apercu(mission_id)

    @mission_bp.route('/<mission_id>/courriers/coordonnees', methods=['PUT'])
    def coordonnees_tiers_cir(mission_id):
        """PUT /api/v1/missions/<id>/courriers/coordonnees - Coordonnées d'un tiers (annuaire du client)"""
        return CourriersResource.enregistrer_coordonnees(mission_id)

    @mission_bp.route('/<mission_id>/courriers/modeles', methods=['POST'])
    def importer_modele_cir(mission_id):
        """POST /api/v1/missions/<id>/courriers/modeles - Nouvelle version d'un modèle Word"""
        return CourriersResource.importer_modele(mission_id)

    @mission_bp.route('/<mission_id>/courriers/modeles/<modele_id>/validation', methods=['POST'])
    def valider_modele_cir(mission_id, modele_id):
        """POST /api/v1/missions/<id>/courriers/modeles/<modele_id>/validation - Valide la version active d'un modèle (sans contrôle de rôle)"""
        return CourriersResource.valider_modele(mission_id, modele_id)

    @mission_bp.route('/<mission_id>/courriers/modeles/<modele_id>/fichier', methods=['GET'])
    def telecharger_modele_cir(mission_id, modele_id):
        """GET /api/v1/missions/<id>/courriers/modeles/<modele_id>/fichier - Fichier Word d'une version de modèle"""
        return CourriersResource.telecharger_modele(mission_id, modele_id)

    # --- Circularisation, sous-lot c : suivi des réponses (docs/PLAN_circularisation.md) ---

    @mission_bp.route('/<mission_id>/suivi', methods=['GET'])
    def lire_suivi_cir(mission_id):
        """GET /api/v1/missions/<id>/suivi - Demandes, statuts du jour, indicateurs, tiers à envoyer"""
        return SuiviReponsesResource.lire(mission_id)

    @mission_bp.route('/<mission_id>/suivi/envois', methods=['POST'])
    def envoi_cir(mission_id):
        """POST /api/v1/missions/<id>/suivi/envois - Enregistre l'envoi d'une demande (aucun envoi réel)"""
        return SuiviReponsesResource.enregistrer_envoi(mission_id)

    @mission_bp.route('/<mission_id>/suivi/<envoi_id>/relances', methods=['POST'])
    def relance_cir(mission_id, envoi_id):
        """POST /api/v1/missions/<id>/suivi/<envoi_id>/relances - Enregistre une relance faite par l'auditeur"""
        return SuiviReponsesResource.enregistrer_relance(mission_id, envoi_id)

    @mission_bp.route('/<mission_id>/suivi/<envoi_id>/reponse', methods=['POST'])
    def reponse_cir(mission_id, envoi_id):
        """POST /api/v1/missions/<id>/suivi/<envoi_id>/reponse - Réponse du tiers (écart calculé)"""
        return SuiviReponsesResource.enregistrer_reponse(mission_id, envoi_id)

    @mission_bp.route('/<mission_id>/suivi/<envoi_id>/analyse-ecart', methods=['POST'])
    def analyse_ecart_cir(mission_id, envoi_id):
        """POST /api/v1/missions/<id>/suivi/<envoi_id>/analyse-ecart - Analyse d'un écart constaté"""
        return SuiviReponsesResource.analyser_ecart(mission_id, envoi_id)

    @mission_bp.route('/<mission_id>/suivi/<envoi_id>/procedure-alternative', methods=['POST'])
    def procedure_alternative_cir(mission_id, envoi_id):
        """POST /api/v1/missions/<id>/suivi/<envoi_id>/procedure-alternative - Procédure alternative (sans réponse)"""
        return SuiviReponsesResource.documenter_procedure_alternative(mission_id, envoi_id)

    @mission_bp.route('/<mission_id>/suivi/pieces/<fichier_id>', methods=['GET'])
    def piece_suivi_cir(mission_id, fichier_id):
        """GET /api/v1/missions/<id>/suivi/pieces/<fichier_id> - Pièce jointe d'une demande"""
        return SuiviReponsesResource.telecharger_piece(mission_id, fichier_id)

    # Enregistrer le blueprint mission
    app.register_blueprint(mission_bp)

    # --- Paramètres communs (page C) : consultation seule, aucune route d'écriture ---
    parametres_bp = Blueprint('parametres_api', __name__, url_prefix='/api/v1/parametres')

    @parametres_bp.route('', methods=['GET'])
    def lire_parametres():
        """GET /api/v1/parametres - Réglages communs à toutes les missions (lecture seule)"""
        return ParametresResource.lire()

    app.register_blueprint(parametres_bp)
    
    
    # ========================================
    # Routes Utilisateurs (API REST moderne)
    # ========================================
    
    # Blueprint pour les utilisateurs avec préfixe
    user_bp = Blueprint('user_api', __name__, url_prefix='/api/v1/users')
    
    # Routes d'authentification
    @user_bp.route('/register', methods=['POST'])
    def register_user():
        """POST /api/v1/users/register - Inscription"""
        return UserRegistrationResource().post()
    
    @user_bp.route('/login', methods=['POST'])
    def login_user():
        """POST /api/v1/users/login - Connexion"""
        return UserLoginResource().post()
    
    @user_bp.route('/logout', methods=['POST'])
    def logout_user():
        """POST /api/v1/users/logout - Déconnexion"""
        return UserLogoutResource().post()
    
    # Routes de profil
    @user_bp.route('/profile', methods=['GET'])
    def get_current_profile():
        """GET /api/v1/users/profile - Profil utilisateur connecté"""
        return UserProfileResource().get()
    
    @user_bp.route('/profile', methods=['PUT'])
    def update_current_profile():
        """PUT /api/v1/users/profile - Mise à jour profil connecté"""
        return UserProfileResource().put()
    
    @user_bp.route('/<user_id>/profile', methods=['GET'])
    def get_user_profile(user_id):
        """GET /api/v1/users/<id>/profile - Profil utilisateur spécifique"""
        return UserProfileResource().get(user_id)
    
    @user_bp.route('/<user_id>/profile', methods=['PUT'])
    def update_user_profile(user_id):
        """PUT /api/v1/users/<id>/profile - Mise à jour profil spécifique"""
        return UserProfileResource().put(user_id)
    
    # Routes de gestion des mots de passe
    @user_bp.route('/password', methods=['PUT'])
    def change_current_password():
        """PUT /api/v1/users/password - Changer mot de passe connecté"""
        return UserPasswordResource().put()
    
    @user_bp.route('/<user_id>/password', methods=['PUT'])
    def change_user_password(user_id):
        """PUT /api/v1/users/<id>/password - Changer mot de passe spécifique"""
        return UserPasswordResource().put(user_id)
    
    # Routes d'administration
    @user_bp.route('/', methods=['GET'])
    def list_users():
        """GET /api/v1/users/ - Liste des utilisateurs (admin)"""
        return UserListResource().get()
    
    @user_bp.route('/<user_id>/manage', methods=['PATCH'])
    def manage_user(user_id):
        """PATCH /api/v1/users/<id>/manage - Activer/désactiver utilisateur"""
        return UserManagementResource().patch(user_id)
    
    @user_bp.route('/stats', methods=['GET'])
    def get_user_stats():
        """GET /api/v1/users/stats - Statistiques utilisateurs"""
        return UserStatsResource().get()
    
    @user_bp.route('/metadata', methods=['GET'])
    def get_user_metadata():
        """GET /api/v1/users/metadata - Métadonnées (rôles, grades, etc.)"""
        return UserMetadataResource().get()

    @user_bp.route('/directory', methods=['GET'])
    def get_user_directory():
        """GET /api/v1/users/directory - Répertoire public minimal des utilisateurs autorisés"""
        return UserDirectoryResource().get()
    
    # Enregistrer le blueprint utilisateurs
    app.register_blueprint(user_bp)
    
    
    # ========================================
    # Routes de compatibilité (anciennes URLs)
    # ========================================
    
    # Blueprint pour la compatibilité avec l'ancien système
    compat_bp = Blueprint('client_compat', __name__, url_prefix='/cors/client')
    
    @compat_bp.route('/afficher_clients/', methods=['GET'])
    def show_clients_compat():
        """Compatibilité: GET /cors/client/afficher_clients/"""
        return show_cust()
    
    @compat_bp.route('/info_client/<client_id>', methods=['GET'])
    def show_client_info_compat(client_id):
        """Compatibilité: GET /cors/client/info_client/<id>"""
        return show_info(client_id)
    
    @compat_bp.route('/nouveau_client/', methods=['POST'])
    def create_client_compat():
        """Compatibilité: POST /cors/client/nouveau_client/"""
        return new_cust()
    
    @compat_bp.route('/modifier_client/', methods=['PUT'])
    def update_client_compat():
        """Compatibilité: PUT /cors/client/modifier_client/"""
        return update_cust()
    
    @compat_bp.route('/supprimer_client/<client_id>', methods=['DELETE'])
    def delete_client_compat(client_id):
        """Compatibilité: DELETE /cors/client/supprimer_client/<id>"""
        return delete_cust(client_id)
    
    # Enregistrer le blueprint de compatibilité
    app.register_blueprint(compat_bp)
    
    
    # ========================================
    # Routes de compatibilité sans préfixe /cors/ (pour le frontend)
    # ========================================
    
    # Blueprint pour les routes client sans préfixe /cors/
    client_direct_bp = Blueprint('client_direct', __name__, url_prefix='/client')
    
    @client_direct_bp.route('/afficher_clients/', methods=['GET'])
    def show_clients_direct():
        """Compatibilité: GET /client/afficher_clients/"""
        return show_cust()
    
    @client_direct_bp.route('/info_client/<client_id>', methods=['GET'])
    def show_client_info_direct(client_id):
        """Compatibilité: GET /client/info_client/<id>"""
        return show_info(client_id)
    
    @client_direct_bp.route('/nouveau_client/', methods=['POST'])
    def create_client_direct():
        """Compatibilité: POST /client/nouveau_client/"""
        return new_cust()
    
    @client_direct_bp.route('/modifier_client/', methods=['PUT'])
    def update_client_direct():
        """Compatibilité: PUT /client/modifier_client/"""
        return update_cust()
    
    @client_direct_bp.route('/supprimer_client/<client_id>', methods=['DELETE'])
    def delete_client_direct(client_id):
        """Compatibilité: DELETE /client/supprimer_client/<id>"""
        return delete_cust(client_id)
    
    # Enregistrer le blueprint direct (sans /cors/)
    app.register_blueprint(client_direct_bp)
    
    
    # ========================================
    # Routes Mission
    # ========================================

    # Verrou IPE (Module 1, CAC-IPE-01) : avant_requête/après_requête
    # enregistrés depuis CE module (jamais depuis api/src/mission/), avant
    # l'enregistrement du blueprint sur l'app — docs/PLAN_verrou_IPE.md §3 et
    # §2 bis. No-op tant que IPE_VERROU_ACTIF est désactivé (défaut).
    mission.before_request(verifier_verrou_ipe)
    mission.after_request(capturer_verrou_apres_creation_mission)

    # Enregistrer le blueprint mission existant
    app.register_blueprint(mission)
    
    
    # ========================================
    # Routes de compatibilité utilisateurs
    # ========================================
    
    # Blueprint pour la compatibilité avec l'ancien système d'auth
    auth_compat_bp = Blueprint('auth_compat', __name__, url_prefix='/cors/manager')
    
    @auth_compat_bp.route('/connexion/', methods=['POST'])
    def legacy_login():
        """Compatibilité: POST /cors/manager/connexion/"""
        return LegacyLoginResource().post()
    
    # Enregistrer le blueprint de compatibilité auth
    app.register_blueprint(auth_compat_bp)


    # ========================================
    # Refonte de l'import (V2) — docs/PLAN_import_refonte.md
    # ========================================

    imports_bp = Blueprint('imports_api', __name__, url_prefix='/api/v1/imports')

    @imports_bp.route('/apercu', methods=['POST'])
    def apercu_mapping():
        """POST /api/v1/imports/apercu - Aperçu du mapping proposé pour un fichier"""
        return ImportResource.apercu_mapping()

    @imports_bp.route('/mapping', methods=['POST'])
    def enregistrer_mapping():
        """POST /api/v1/imports/mapping - Mémorise un mapping (client + logiciel comptable)"""
        return ImportResource.enregistrer_mapping()

    @imports_bp.route('/mapping', methods=['GET'])
    def recuperer_mapping():
        """GET /api/v1/imports/mapping - Relit le dernier mapping mémorisé"""
        return ImportResource.recuperer_mapping()

    @imports_bp.route('/controles-preliminaires', methods=['POST'])
    def controles_preliminaires():
        """POST /api/v1/imports/controles-preliminaires - Contrôles préliminaires sur un fichier"""
        return ImportResource.controles_preliminaires()

    # Enregistrer le blueprint imports
    app.register_blueprint(imports_bp)


    # ========================================
    # Routes système et monitoring
    # ========================================
    
    @app.route('/health', methods=['GET'])
    def health_check():
        """Endpoint de vérification de santé"""
        from flask import jsonify
        from src.utils.database import check_connection, get_database_stats
        
        try:
            db_connected = check_connection()
            db_stats = get_database_stats() if db_connected else None
            
            return jsonify({
                "status": "healthy" if db_connected else "degraded",
                "database": {
                    "connected": db_connected,
                    "stats": db_stats
                },
                "version": "1.0.0",
                "environment": app.config.get('ENV', 'unknown')
            }), 200 if db_connected else 503
            
        except Exception as e:
            return jsonify({
                "status": "unhealthy",
                "error": str(e)
            }), 500
    
    
    @app.route('/api/info', methods=['GET'])
    def api_info():
        """Informations sur l'API"""
        from flask import jsonify
        
        return jsonify({
            "name": "CAC Perform API",
            "version": "1.0.0",
            "description": "API pour la gestion des missions d'audit CAC",
            "endpoints": {
                "clients": {
                    "modern": "/api/v1/clients/",
                    "legacy": "/cors/client/"
                },
                "health": "/health",
                "info": "/api/info"
            }
        })
    
    
    # ========================================
    # Logging des routes enregistrées
    # ========================================
    
    print("✅ Routes enregistrées:")
    print("   📁 Clients modernes: /api/v1/clients/")
    print("   📋 Missions modernes: /api/v1/missions/")
    print("   👤 Utilisateurs modernes: /api/v1/users/")
    print("   📁 Clients compatibilité: /cors/client/")
    print("   📁 Clients frontend: /client/")
    print("   📋 Missions compatibilité: /cors/mission/")
    print("   🔐 Auth compatibilité: /cors/manager/")
    print("   📥 Import V2: /api/v1/imports/")
    print("   🏥 Santé: /health")
    print("   ℹ️  Info: /api/info")
