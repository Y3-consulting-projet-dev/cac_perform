// Adresse de l'API /api/v1 : un seul endroit.
// En développement (npm run dev) : http://localhost:5000/api/v1, comme avant.
// Mode test sur le réseau local (scripts/lancer_mode_test.ps1) : compilé avec
// VITE_API_V1=/api/v1, adresse relative servie par le même serveur que l'API.
export const API_V1 = import.meta.env.VITE_API_V1 || 'http://localhost:5000/api/v1'
