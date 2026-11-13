"""Mappings semánticos de cada fuente al esquema global.

Las listas de alias se comparan después de normalizar el nombre del campo con
:func:`app.etl.keys.normalize_key`, de modo que ``Código Postal``, ``codigo_postal``
y ``CODI_POSTAL`` resuelven al mismo atributo. Cada fuente declara sus alias
específicos y hereda además los genéricos, lo que permite cargar datasets con
cabeceras ligeramente distintas sin tocar el código.
"""

from typing import Final

from .keys import normalize_key

# Alias válidos para cualquier fuente. Se añaden al final de cada lista, por lo
# que los específicos de la fuente tienen prioridad si hay varias coincidencias.
# Solo se incluyen nombres realmente transversales: los rasgos propios de cada
# administración (n_mero_registre, ni_centro, cod_ine_mun...) viven en su fuente
# para que la detección automática siga siendo fiable.
_GENERICOS: Final[dict[str, list[str]]] = {
    "source_id": ["id", "source_id", "registro"],
    "cod_entidad": ["cod_entidad", "codigo_entidad", "codigo_centro"],
    "nombre": [
        "nombre", "denominacion", "nombre_entidad", "denominacion_social", "razon_social",
    ],
    "ambito": ["ambito", "sector", "area", "categoria", "tipo_entidad"],
    "calle": ["direccion", "domicilio", "domicilio_social", "direccion_social", "calle"],
    "codigo_postal": ["codigo_postal", "cod_postal", "cp", "postal_code", "zip"],
    "localidad_codigo": [
        "localidad_codigo", "codigo_localidad", "codigo_municipio", "cod_municipio",
        "codigo_ine",
    ],
    "localidad_nombre": [
        "localidad_nombre", "localidad", "municipio", "poblacion", "ciudad",
    ],
    "provincia_codigo": ["provincia_codigo", "codigo_provincia", "cod_provincia"],
    "provincia_nombre": ["provincia_nombre", "provincia"],
    "contacto": [
        "telefono", "telefono_1", "telefono_2", "movil",
        "email", "correo", "correo_electronico",
    ],
    "url": ["url", "web", "pagina_web", "sitio_web"],
    "descripcion": [
        "descripcion", "objeto_social", "fines", "actividad", "actividades",
    ],
    "latitud": ["latitud", "lat", "latitude"],
    "longitud": ["longitud", "lon", "lng", "long", "longitude"],
    "utm_x": ["x_25830", "utm_x", "x_utm", "coord_x"],
    "utm_y": ["y_25830", "utm_y", "y_utm", "coord_y"],
    "utm_huso": ["huso", "huso_utm", "zona_utm", "utm_zone", "zone"],
}

_ESPECIFICOS: Final[dict[str, dict[str, list[str]]]] = {
    "canarias": {
        "source_id": ["numero_registro"],
        "cod_entidad": ["numero_registro"],
        "nombre": ["denominacion"],
        "ambito": ["area_nombre"],
        "calle": [
            "direccion_tipo_via", "direccion_nombre_via",
            "direccion_numero", "direccion_complemento",
        ],
        "localidad_codigo": ["direccion_municipio_id"],
        "localidad_nombre": ["direccion_municipio_nombre"],
        "provincia_codigo": ["direccion_provincia_id"],
        "provincia_nombre": ["direccion_provincia_nombre"],
        "contacto": ["telefono_1", "telefono_2", "email", "correo_electronico"],
        "url": ["pagina_web"],
        "codigo_postal": [],
        "descripcion": [],
        "latitud": [],
        "longitud": [],
    },
    "catalunya": {
        "source_id": ["n_mero_registre", "numero_registre"],
        "cod_entidad": [],
        "nombre": ["nom_de_l_entitat", "nom_entitat"],
        "ambito": [],
        "calle": ["adre_a", "adreca"],
        "codigo_postal": ["codi_postal"],
        # Sin código de municipio ni provincia: se derivan del CP ya reparado.
        "localidad_codigo": [],
        "localidad_nombre": ["municipi"],
        "provincia_codigo": [],
        "provincia_nombre": [],
        "contacto": [
            "tel_fon", "tel_fon_m_bil", "telefon_mobil",
            "correu_electr_nic", "correu_electronic", "email",
        ],
        "url": ["web"],
        "descripcion": [],
        "latitud": [],
        "longitud": [],
    },
    "valenciana": {
        # ni_centro identifica el centro; "id" es el número de fila de la exportación.
        "source_id": ["ni_centro"],
        "cod_entidad": ["ni_centro"],
        "nombre": ["nombre"],
        "ambito": ["sector"],
        "calle": ["domici", "domicilio"],
        "codigo_postal": [],
        "localidad_codigo": ["cod_ine_mun"],
        "localidad_nombre": ["municipio"],
        "provincia_codigo": [],
        "provincia_nombre": ["provincia"],
        "contacto": ["telefono", "email"],
        "url": [],
        "descripcion": [],
        "latitud": [],
        "longitud": [],
        "utm_x": ["x_25830"],
        "utm_y": ["y_25830"],
    },
}


def _fusionar(especificos: dict[str, list[str]]) -> dict[str, list[str]]:
    """Mezcla los alias de la fuente con los genéricos sin duplicar claves."""

    resultado: dict[str, list[str]] = {}
    for campo in _GENERICOS:
        vistos: set[str] = set()
        alias: list[str] = []
        for candidato in especificos.get(campo, []) + _GENERICOS[campo]:
            clave = normalize_key(candidato)
            if clave and clave not in vistos:
                vistos.add(clave)
                alias.append(candidato)
        resultado[campo] = alias
    return resultado


MAPPINGS: Final[dict[str, dict[str, list[str]]]] = {
    fuente: _fusionar(campos) for fuente, campos in _ESPECIFICOS.items()
}


def campo_propio(fuente: str, campo: str) -> bool:
    """¿Publica la fuente este atributo? (alias específicos, no solo genéricos)."""

    return bool(_ESPECIFICOS.get(fuente, {}).get(campo))

# Huso UTM por defecto cuando el dataset no lo indica.
UTM_HUSO_POR_FUENTE: Final[dict[str, int]] = {
    "canarias": 28,
    "catalunya": 31,
    "valenciana": 30,
}

AMBITO_ALIASES: Final[dict[str, dict[str, str]]] = {
    "canarias": {
        "tercera edad": "MAYORES",
        "discapacidad": "DISCAPACIDAD",
        "centros ocupacionales": "DISCAPACIDAD",
        "menores y juventud": "INFANCIA_Y_JUVENTUD",
        "mujer": "MUJER",
        "exclusion social": "INCLUSION_SOCIAL",
        "drogodependencia": "SALUD_Y_ATENCION_SOCIOSANITARIA",
        "varios": "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA",
        "voluntariado": "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA",
    },
    "catalunya": {},
    "valenciana": {
        "personas mayores": "MAYORES",
        "poblacion en general y colectivos socialmente desfavorecidos": "INCLUSION_SOCIAL",
        "personas migrantes": "MIGRACION",
        "personas con enfermedad mental": "SALUD_MENTAL",
        "personas con discapacidad": "DISCAPACIDAD",
        "mujeres": "MUJER",
        "entitatreligiosa": "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA",
        "infancia": "INFANCIA_Y_JUVENTUD",
    },
}

# Se aplican cuando la fuente no define el valor. Permiten reutilizar el mapping
# con datasets de otras comunidades que usan la misma terminología.
AMBITO_ALIASES_GLOBALES: Final[dict[str, str]] = {
    "tercera edad": "MAYORES",
    "personas mayores": "MAYORES",
    "mayores": "MAYORES",
    "discapacidad": "DISCAPACIDAD",
    "personas con discapacidad": "DISCAPACIDAD",
    "salud mental": "SALUD_MENTAL",
    "personas con enfermedad mental": "SALUD_MENTAL",
    "infancia": "INFANCIA_Y_JUVENTUD",
    "infancia y juventud": "INFANCIA_Y_JUVENTUD",
    "menores": "INFANCIA_Y_JUVENTUD",
    "mujer": "MUJER",
    "mujeres": "MUJER",
    "migracion": "MIGRACION",
    "personas migrantes": "MIGRACION",
    "exclusion social": "INCLUSION_SOCIAL",
    "inclusion social": "INCLUSION_SOCIAL",
    "formacion": "EDUCACION_Y_FORMACION",
    "educacion": "EDUCACION_Y_FORMACION",
    "empleo": "EMPLEO_E_INSERCION_LABORAL",
    "insercion laboral": "EMPLEO_E_INSERCION_LABORAL",
    "drogodependencia": "SALUD_Y_ATENCION_SOCIOSANITARIA",
    "salud": "SALUD_Y_ATENCION_SOCIOSANITARIA",
    "voluntariado": "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA",
    "participacion comunitaria": "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA",
    "cultura": "CULTURA_Y_DESARROLLO_COMUNITARIO",
    "desarrollo comunitario": "CULTURA_Y_DESARROLLO_COMUNITARIO",
}

AMBITOS: Final[tuple[str, ...]] = (
    "MAYORES",
    "DISCAPACIDAD",
    "SALUD_MENTAL",
    "INFANCIA_Y_JUVENTUD",
    "MUJER",
    "MIGRACION",
    "INCLUSION_SOCIAL",
    "EDUCACION_Y_FORMACION",
    "EMPLEO_E_INSERCION_LABORAL",
    "SALUD_Y_ATENCION_SOCIOSANITARIA",
    "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA",
    "CULTURA_Y_DESARROLLO_COMUNITARIO",
)

# Códigos INE de provincia: se usan para derivar la provincia del CP o del
# código municipal cuando la fuente no la proporciona directamente.
PROVINCIAS_CODIGO_NOMBRE: Final[dict[str, str]] = {
    "01": "Araba/Álava",
    "02": "Albacete",
    "03": "Alacant",
    "04": "Almería",
    "05": "Ávila",
    "06": "Badajoz",
    "07": "Illes Balears",
    "08": "Barcelona",
    "09": "Burgos",
    "10": "Cáceres",
    "11": "Cádiz",
    "12": "Castelló",
    "13": "Ciudad Real",
    "14": "Córdoba",
    "15": "A Coruña",
    "16": "Cuenca",
    "17": "Girona",
    "18": "Granada",
    "19": "Guadalajara",
    "20": "Gipuzkoa",
    "21": "Huelva",
    "22": "Huesca",
    "23": "Jaén",
    "24": "León",
    "25": "Lleida",
    "26": "La Rioja",
    "27": "Lugo",
    "28": "Madrid",
    "29": "Málaga",
    "30": "Murcia",
    "31": "Navarra",
    "32": "Ourense",
    "33": "Asturias",
    "34": "Palencia",
    "35": "Las Palmas",
    "36": "Pontevedra",
    "37": "Salamanca",
    "38": "Santa Cruz de Tenerife",
    "39": "Cantabria",
    "40": "Segovia",
    "41": "Sevilla",
    "42": "Soria",
    "43": "Tarragona",
    "44": "Teruel",
    "45": "Toledo",
    "46": "València",
    "47": "Valladolid",
    "48": "Bizkaia",
    "49": "Zamora",
    "50": "Zaragoza",
    "51": "Ceuta",
    "52": "Melilla",
}
