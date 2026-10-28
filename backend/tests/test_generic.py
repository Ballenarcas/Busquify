"""El ETL debe funcionar con datasets homólogos, no solo con los tres de ejemplo."""

import json

import pytest

from app.cli import main
from app.etl.detect import detect_fuente
from app.etl.extractors import get_extractor
from app.etl.transform import build_entidad

CATALUNYA_XML = """<?xml version="1.0" encoding="UTF-8"?>
<registre_ongd>
  <entitats>
    <entitat>
      <n_mero_registre>306</n_mero_registre>
      <nom_de_l_entitat>Fundacio Exemple</nom_de_l_entitat>
      <adre_a>Carrer Major 10</adre_a>
      <codi_postal>08001</codi_postal>
      <municipi>Barcelona</municipi>
    </entitat>
  </entitats>
</registre_ongd>
"""

VALENCIANA_CSV = (
    "id,ni_centro,nombre,domici,cod_ine_mun,provincia,municipio,sector,email,telefono,x_25830,y_25830\n"
    '1,29,Centre Civic,"Carrer Major 1",46001,Valencia,Valencia,Personas mayores,'
    "centre@example.org,960000000,722000,4375000\n"
)


def test_detecta_canarias_por_cabecera(tmp_path) -> None:
    path = tmp_path / "cualquier.json"
    path.write_text(
        json.dumps(
            [
                {
                    "nif": "G12345678",
                    "denominacion": "ONG",
                    "numero_registro": "1",
                    "direccion_tipo_via": "C/",
                    "direccion_nombre_via": "Mayor",
                    "direccion_municipio_nombre": "Las Palmas",
                    "area_nombre": "Discapacidad",
                    "telefono_1": "900000000",
                }
            ]
        ),
        encoding="utf-8",
    )

    assert detect_fuente(path) == "canarias"


def test_detecta_catalunya_por_cabecera(tmp_path) -> None:
    path = tmp_path / "cualquier.xml"
    path.write_text(CATALUNYA_XML, encoding="utf-8")

    assert detect_fuente(path) == "catalunya"


def test_detecta_valenciana_por_cabecera(tmp_path) -> None:
    path = tmp_path / "cualquier.csv"
    path.write_text(VALENCIANA_CSV, encoding="utf-8")

    assert detect_fuente(path) == "valenciana"


def test_detecta_ambiguedad_y_pide_fuente(tmp_path) -> None:
    path = tmp_path / "generico.csv"
    path.write_text("nombre,municipio,provincia\nEntidad,Valencia,Valencia\n", encoding="utf-8")

    with pytest.raises(ValueError, match="--fuente"):
        detect_fuente(path)


def test_csv_con_bom_y_coma(tmp_path) -> None:
    path = tmp_path / "datos.csv"
    path.write_text(
        "denominacion,ni_centro,municipio\nCentro Exemple,29,Valencia\n",
        encoding="utf-8-sig",
    )

    filas = list(get_extractor("valenciana").extract(path))

    assert filas == [
        {"denominacion": "Centro Exemple", "ni_centro": "29", "municipio": "Valencia"}
    ]


def test_xml_con_namespace(tmp_path) -> None:
    path = tmp_path / "namespaced.xml"
    path.write_text(
        """<ns:registre_ongd xmlns:ns="urn:exemple">
             <ns:entitats>
               <ns:entitat>
                 <ns:nom_de_l_entitat>Fundacio</ns:nom_de_l_entitat>
                 <ns:codi_postal>08001</ns:codi_postal>
               </ns:entitat>
             </ns:entitats>
           </ns:registre_ongd>""",
        encoding="utf-8",
    )

    filas = list(get_extractor("catalunya").extract(path))

    assert filas == [{"nom_de_l_entitat": "Fundacio", "codi_postal": "08001"}]


def test_json_con_envoltorio_y_json_lines(tmp_path) -> None:
    envuelto = tmp_path / "envuelto.json"
    envuelto.write_text(
        json.dumps({"resultado": {"data": [{"denominacion": "ONG"}]}}), encoding="utf-8"
    )
    lineas = tmp_path / "lineas.jsonl"
    lineas.write_text('{"denominacion": "A"}\n{"denominacion": "B"}\n', encoding="utf-8")

    assert list(get_extractor("canarias").extract(envuelto)) == [{"denominacion": "ONG"}]
    assert [fila["denominacion"] for fila in get_extractor("canarias").extract(lineas)] == [
        "A",
        "B",
    ]


def test_cp_y_provincia_genericos() -> None:
    row = {
        "Nombre": "Entidad Genérica",
        "C.P.": "8001",
        "Dirección": "C/ Major 10",
        "Provincia": "Barcelona",
    }

    entidad, incidencias = build_entidad("catalunya", row, 1)

    assert entidad is not None
    assert entidad["nombre"] == "Entidad Genérica"
    assert entidad["direccion"] == "C/ Major 10"
    assert entidad["codigo_postal"] == "08001"
    assert entidad["provincia_codigo"] == "08"
    assert any(item.campo == "codigo_postal" and item.severidad == "reparado" for item in incidencias)


def test_coordenadas_utm_genericas() -> None:
    row = {"id": "1", "nombre": "Centre", "x_25830": "722000", "y_25830": "4375000"}

    entidad, incidencias = build_entidad("valenciana", row, 1)

    assert entidad is not None
    assert 39 < entidad["latitud"] < 40
    assert -1 < entidad["longitud"] < 0
    assert any(item.campo == "coordenadas" and item.severidad == "reparado" for item in incidencias)


def test_cli_carga_un_dataset_detectando_la_fuente(tmp_path) -> None:
    path = tmp_path / "valenciana.csv"
    path.write_text(VALENCIANA_CSV, encoding="utf-8")

    assert main(["--fichero", str(path), "--reiniciar"]) == 0
