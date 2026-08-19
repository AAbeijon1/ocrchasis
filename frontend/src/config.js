// VITE_API_URL (APK) o base relativa: en prod subpath usa import.meta.env.BASE_URL (/ocrchasis/),
// en dev queda '' (raíz del mismo origen, la proxea Vite).
const API_BASE = import.meta.env.VITE_API_URL || import.meta.env.BASE_URL.replace(/\/$/, '')
export default API_BASE
