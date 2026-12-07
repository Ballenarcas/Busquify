// Dos servicios distintos del back-end, cada uno en su puerto (como si estuvieran en servidores
// distintos). Se toma el mismo host desde el que se sirve la web, así funciona igual en local y en
// la máquina virtual. Se pueden cambiar con window.BUSQUIFY_CONFIG antes de cargar este fichero.
const HOST_API = `${window.location.protocol}//${window.location.hostname}`;
const API_BUSQUEDA = (window.BUSQUIFY_CONFIG || {}).busqueda || `${HOST_API}:8001/api`;
const API_CARGA = (window.BUSQUIFY_CONFIG || {}).carga || `${HOST_API}:8002/api`;

// Enlace «API» de la cabecera: la documentación (Swagger) de la API que usa cada página.
document.querySelectorAll("[data-api-docs]").forEach((enlace) => {
  const base = enlace.dataset.apiDocs === "carga" ? API_CARGA : API_BUSQUEDA;
  enlace.href = `${base.replace(/\/api$/, "")}/docs`;
});

// API de búsqueda: formulario de búsqueda y mashup del mapa.
function apiBusqueda(path, options = {}) {
  return apiRequest(API_BUSQUEDA, path, options);
}

// API de carga: formulario de carga.
function apiCarga(path, options = {}) {
  return apiRequest(API_CARGA, path, options);
}

async function apiRequest(base, path, options = {}) {
  let response;
  try {
    response = await fetch(`${base}${path}`, options);
  } catch (error) {
    throw new Error(`No se puede conectar con ${base} (¿está arrancada con python -m app.lanzador?)`);
  }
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
