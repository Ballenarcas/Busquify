"""Clasificación del ámbito de Catalunya con IA, con un cliente falso (no se llama a la API)."""

import json

from sqlalchemy import select

from app.etl.clasificador_ambito import ClasificadorAmbito
from app.etl.extractors import catalunya
from app.etl.extractors.comun import AMBITOS
from app.etl.pipeline import run_pipeline
from app.models import Entidad
from conftest import FIXTURES


class ClienteFalso:
    """Imita un proveedor de IA: responde según palabras del nombre."""

    modelo = "falso"

    def __init__(self, falla: bool = False) -> None:
        self.llamadas: list[dict] = []
        self.falla = falla

    def generar(self, instrucciones, contenido, esquema):
        self.llamadas.append({"instrucciones": instrucciones, "contenido": contenido, "esquema": esquema})
        if self.falla:
            raise ConnectionError("sin red")
        lote = json.loads(contenido)
        salida = [{"id": e["id"], "ambito": "EMPLEO_E_INSERCION_LABORAL" if "Microcredit" in e["nombre"]
                   else "CULTURA_Y_DESARROLLO_COMUNITARIO"} for e in lote]
        return json.dumps({"clasificaciones": salida})


def _clasificador(tmp_path, cliente):
    return ClasificadorAmbito(tmp_path / "ambitos.json", cliente, "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA")


def _cargar(sesion, monkeypatch, clasificador):
    monkeypatch.setattr(catalunya, "get_clasificador", lambda: clasificador)
    informe = run_pipeline(sesion, "catalunya", FIXTURES / "catalunya.xml")
    return informe, {e.source_id: e for e in sesion.scalars(select(Entidad))}


def test_ambito_elegido_por_la_ia(sesion, monkeypatch, tmp_path) -> None:
    cliente = ClienteFalso()
    informe, e = _cargar(sesion, monkeypatch, _clasificador(tmp_path, cliente))
    assert e["535"].ambito == "EMPLEO_E_INSERCION_LABORAL"
    assert e["306"].ambito == "CULTURA_Y_DESARROLLO_COMUNITARIO"
    assert len(cliente.llamadas) == 1  # todo el fichero en un solo lote
    esquema = cliente.llamadas[0]["esquema"]
    enum = esquema["properties"]["clasificaciones"]["items"]["properties"]["ambito"]["enum"]
    assert enum == list(AMBITOS) and len(enum) == 12
    assert (informe.correctos, informe.erroneos) == (5, 1)


def test_cache_evita_repetir_llamadas(sesion, monkeypatch, tmp_path) -> None:
    _cargar(sesion, monkeypatch, _clasificador(tmp_path, ClienteFalso()))
    cliente = ClienteFalso()
    _, e = _cargar(sesion, monkeypatch, _clasificador(tmp_path, cliente))  # relee la caché del disco
    assert cliente.llamadas == []
    assert e["535"].ambito == "EMPLEO_E_INSERCION_LABORAL"


def test_fallo_de_la_api_usa_el_por_defecto(sesion, monkeypatch, tmp_path) -> None:
    informe, e = _cargar(sesion, monkeypatch, _clasificador(tmp_path, ClienteFalso(falla=True)))
    assert {x.ambito for x in e.values()} == {"VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA"}
    assert ("aviso", "ambito") in [(i.severidad, i.campo) for i in informe.incidencias if i.source_id == "535"]
    assert informe.correctos == 5


def test_gemini_peticion_y_respuesta(monkeypatch) -> None:
    from app.etl import clasificador_ambito as ca

    enviado = {}

    def post(url, json, timeout, headers):
        enviado.update(url=url, cuerpo=json, headers=headers)
        texto = '{"clasificaciones": [{"id": 0, "ambito": "MUJER"}]}'
        return ca.httpx.Response(200, request=ca.httpx.Request("POST", url), json={
            "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": texto}]}}]})

    monkeypatch.setattr(ca.httpx, "post", post)
    cliente = ca.crear_cliente("gemini", "clave", None, None)
    texto = cliente.generar("instr", "[]", ca.ESQUEMA)
    assert json.loads(texto)["clasificaciones"][0]["ambito"] == "MUJER"
    assert enviado["url"].endswith("/models/gemini-3.5-flash:generateContent")
    assert enviado["headers"]["x-goog-api-key"] == "clave"
    assert enviado["cuerpo"]["generationConfig"]["responseJsonSchema"] is ca.ESQUEMA


def test_sin_clave_no_hay_cliente() -> None:
    from app.etl.clasificador_ambito import crear_cliente

    assert crear_cliente("gemini", None, None, None) is None
