from typing import Final

# Alias lists are applied after accent/case/punctuation normalization.
MAPPINGS: Final[dict[str, dict[str, list[str]]]] = {
    "canarias": {
        "source_id": ["numero_registro"], "cod_entidad": ["numero_registro"], "nombre": ["denominacion"],
        "cif": ["nif"], "ambito": ["area_nombre"],
        "calle": ["direccion_tipo_via", "direccion_nombre_via", "direccion_numero", "direccion_complemento"],
        "localidad_codigo": ["direccion_municipio_id"], "localidad_nombre": ["direccion_municipio_nombre"],
        "provincia_codigo": ["direccion_provincia_id"], "provincia_nombre": ["direccion_provincia_nombre"],
        "contacto": ["telefono_1", "telefono_2"], "url": ["pagina_web"],
        "codigo_postal": [], "longitud": [], "latitud": [], "descripcion": [],
    },
    "catalunya": {
        "source_id": ["n_mero_registre"], "cod_entidad": [], "nombre": ["nom_de_l_entitat"], "cif": ["cif_entitat"],
        "ambito": [], "calle": ["adre_a"], "codigo_postal": ["codi_postal"],
        "localidad_codigo": ["codi_postal"], "localidad_nombre": ["municipi"],
        "provincia_codigo": ["codi_postal"], "provincia_nombre": [],
        "contacto": ["tel_fon", "tel_fon_m_bil", "correu_electr_nic"], "url": ["web"],
        "longitud": [], "latitud": [], "descripcion": [],
    },
    "valenciana": {
        "source_id": ["id"], "cod_entidad": ["ni_centro"], "nombre": ["nombre"], "ambito": ["sector"],
        "calle": ["domici"], "codigo_postal": [], "localidad_codigo": ["cod_ine_mun"],
        "localidad_nombre": ["municipio"], "provincia_codigo": [], "provincia_nombre": ["provincia"],
        "contacto": ["telefono", "email"], "url": [], "longitud": [], "latitud": [], "descripcion": [],
    },
}

AMBITO_ALIASES: Final[dict[str, dict[str, str]]] = {
    "canarias": {
        "tercera edad": "MAYORES", "discapacidad": "DISCAPACIDAD", "centros ocupacionales": "DISCAPACIDAD",
        "menores y juventud": "INFANCIA_Y_JUVENTUD", "mujer": "MUJER",
        "exclusion social": "INCLUSION_SOCIAL", "drogodependencia": "SALUD_Y_ATENCION_SOCIOSANITARIA",
        "varios": "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA", "voluntariado": "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA",
    },
    "catalunya": {},
    "valenciana": {
        "personas mayores": "MAYORES", "poblacion en general y colectivos socialmente desfavorecidos": "INCLUSION_SOCIAL",
        "personas migrantes": "MIGRACION", "personas con enfermedad mental": "SALUD_MENTAL",
        "personas con discapacidad": "DISCAPACIDAD", "mujeres": "MUJER", "entitatreligiosa": "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA",
        "infancia": "INFANCIA_Y_JUVENTUD",
    },
}

AMBITOS: Final[tuple[str, ...]] = (
    "MAYORES", "DISCAPACIDAD", "SALUD_MENTAL", "INFANCIA_Y_JUVENTUD", "MUJER", "MIGRACION",
    "INCLUSION_SOCIAL", "EDUCACION_Y_FORMACION", "EMPLEO_E_INSERCION_LABORAL",
    "SALUD_Y_ATENCION_SOCIOSANITARIA", "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA",
    "CULTURA_Y_DESARROLLO_COMUNITARIO",
)

PROVINCIAS_CODIGO_NOMBRE: Final[dict[str, str]] = {
    "08": "Barcelona", "17": "Girona", "25": "Lleida", "43": "Tarragona",
    "03": "Alacant", "12": "Castelló", "46": "València", "35": "Las Palmas", "38": "Santa Cruz de Tenerife",
}
