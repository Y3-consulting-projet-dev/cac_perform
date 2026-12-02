// API des courriers de circularisation, sous-lot b (docs/PLAN_circularisation.md) :
// annuaire des coordonnées, bibliothèque de modèles Word. /api/v1 uniquement.
// L'import d'un modèle (multipart) passe par axios « brut », comme
// imports.api.js : l'en-tête JSON de l'instance partagée casserait la frontière.
import axios from 'axios'
import api from './index'

import { API_V1 } from './adresses'

const BASE_URL = API_V1

function messageErreur(error, defaut) {
  return error?.response?.data?.error || error?.message || defaut
}

const base = (missionId) => `/missions/${missionId}/courriers`

export async function lireCourriers(missionId) {
  try {
    const { data } = await api.get(base(missionId))
    if (data?.success) return data.data
    throw new Error(data?.error || 'Erreur lors de la lecture des courriers')
  } catch (error) {
    throw new Error(messageErreur(error, 'Erreur lors de la lecture des courriers'))
  }
}

// Aperçu de la lettre d'un tiers, rendu par le serveur avec le même moteur que la
// génération (docxtpl) : paragraphes découpés en { texte } / { valeur } / { manquant }.
export async function lireApercu(missionId, typeTiers, numero) {
  try {
    const { data } = await api.get(`${base(missionId)}/apercu`, { params: { type_tiers: typeTiers, numero } })
    if (data?.success) return data.data
    throw new Error(data?.error || "Erreur lors de l'aperçu du courrier")
  } catch (error) {
    throw new Error(messageErreur(error, "Erreur lors de l'aperçu du courrier"))
  }
}

export async function enregistrerCoordonnees(missionId, typeTiers, numero, coordonnees, utilisateurId) {
  try {
    const { data } = await api.put(`${base(missionId)}/coordonnees`, {
      type_tiers: typeTiers, numero, ...coordonnees, utilisateur_id: utilisateurId,
    })
    if (data?.success) return data.data
    throw new Error(data?.error || "Erreur lors de l'enregistrement des coordonnées")
  } catch (error) {
    throw new Error(messageErreur(error, "Erreur lors de l'enregistrement des coordonnées"))
  }
}

export async function importerModele(missionId, code, fichier, utilisateurId) {
  const formulaire = new FormData()
  formulaire.append('code', code)
  formulaire.append('fichier', fichier)
  if (utilisateurId) formulaire.append('utilisateur_id', utilisateurId)
  try {
    const { data } = await axios.post(`${BASE_URL}${base(missionId)}/modeles`, formulaire)
    if (data?.success) return data.data
    throw new Error(data?.error || "Erreur lors de l'import du modèle")
  } catch (error) {
    throw new Error(messageErreur(error, "Erreur lors de l'import du modèle"))
  }
}

// Validation de la version active d'un modèle : commentaire ≥ 15 caractères,
// utilisateur identifié, sans contrôle de rôle (docs/PLAN_generation_documents.md, Q1).
export async function validerModele(missionId, modeleId, commentaire, utilisateurId) {
  try {
    const { data } = await api.post(`${base(missionId)}/modeles/${modeleId}/validation`, {
      commentaire, utilisateur_id: utilisateurId,
    })
    if (data?.success) return data.data
    throw new Error(data?.error || 'Erreur lors de la validation du modèle')
  } catch (error) {
    throw new Error(messageErreur(error, 'Erreur lors de la validation du modèle'))
  }
}

export const urlFichierModele = (missionId, modeleId) => `${BASE_URL}${base(missionId)}/modeles/${modeleId}/fichier`
