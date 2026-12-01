const API_BASE = "/api";

async function apiRequest(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, options);
  const contentType = response.headers.get("content-type") || "";
  const body = contentType.includes("application/json")
    ? await response.json()
    : await response.text();

  if (!response.ok) {
    const detail =
      body && typeof body === "object" ? body.detail || JSON.stringify(body) : body;
    throw new Error(detail || `Error HTTP ${response.status}`);
  }
  return body;
}

// Nombres legibles para la interfaz (en la base se guardan los valores de la enumeración).
const AMBITO_NOMBRE = {
  MAYORES: "Mayores",
  DISCAPACIDAD: "Discapacidad",
  SALUD_MENTAL: "Salud mental",
  INFANCIA_Y_JUVENTUD: "Infancia y juventud",
  MUJER: "Mujer",
  MIGRACION: "Migración",
  INCLUSION_SOCIAL: "Inclusión social",
  EDUCACION_Y_FORMACION: "Educación y formación",
  EMPLEO_E_INSERCION_LABORAL: "Empleo e inserción laboral",
  SALUD_Y_ATENCION_SOCIOSANITARIA: "Salud y atención sociosanitaria",
  VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA: "Voluntariado y participación comunitaria",
  CULTURA_Y_DESARROLLO_COMUNITARIO: "Cultura y desarrollo comunitario",
};

const FUENTE_NOMBRE = {
  canarias: "Canarias",
  catalunya: "Catalunya",
  valenciana: "Comunitat Valenciana",
};
