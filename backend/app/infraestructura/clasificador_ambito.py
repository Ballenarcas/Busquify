"""Clasificación del ámbito de una entidad con IA (Gemini de Google por defecto, o Claude de Anthropic).

La fuente de Catalunya no trae el ámbito de cada entidad. En vez de asignar a todas el mismo,
se le pide a un modelo de IA que elija, a partir del nombre, la naturaleza jurídica y la web,
el más apropiado de los 12 ámbitos del sistema (comun.AMBITOS).

- La respuesta está restringida a esos 12 valores (salida JSON con un esquema que tiene un enum),
  así que el modelo no puede inventar otro. Además se comprueba al leerla.
- Se clasifica por lotes (muchas entidades por petición) para hacer pocas llamadas.
- Cada resultado se guarda en data/cache/ambitos.json: una segunda carga del mismo fichero
  no hace ninguna llamada y el resultado es siempre el mismo.
- Si no hay clave (GEMINI_API_KEY o ANTHROPIC_API_KEY), la IA está desactivada o la API falla,
  se usa el ámbito por defecto (AMBITO_POR_DEFECTO_CAT) y la carga continúa.
"""

import json
import logging
import threading
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

import httpx

from ..config import get_settings
from ..dominio.normalizacion import AMBITOS, clave

log = logging.getLogger(__name__)

TAMANO_LOTE = 40

INSTRUCCIONES = f"""Eres un clasificador de ONG y entidades sociales españolas (registro de ONGD de Catalunya).
Para cada entidad recibes su nombre (puede venir en catalán o castellano y con los espacios mal
separados), su naturaleza jurídica y, a veces, su web. Elige el ámbito de actuación MÁS apropiado
de esta lista cerrada:

{chr(10).join(f"- {a}" for a in AMBITOS)}

Criterios:
- Decide por la actividad principal que sugiere el nombre (y el dominio de la web si ayuda).
- Las ONGD de cooperación internacional, desarrollo, microcréditos o solidaridad con otros
  países sin un colectivo concreto van a CULTURA_Y_DESARROLLO_COMUNITARIO.
- Si el nombre se refiere a un colectivo concreto (infancia, mujeres, personas con discapacidad,
  migrantes, mayores...), elige ese colectivo.
- Si no hay ninguna pista clara, usa VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA.
Devuelve exactamente una clasificación por cada id recibido."""

ESQUEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "clasificaciones": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "ambito": {"type": "string", "enum": list(AMBITOS)},
                },
                "required": ["id", "ambito"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["clasificaciones"],
    "additionalProperties": False,
}


class ErrorPermanente(Exception):
    """Error que no se arregla reintentando (clave mala, modelo inexistente...): se deja de llamar."""


class ClienteIA(Protocol):
    modelo: str

    def generar(self, instrucciones: str, contenido: str, esquema: dict[str, Any]) -> str:
        """Devuelve el texto JSON de la respuesta, que cumple el esquema."""
        ...


# ---------------------------------------------------------------------------
# Proveedores
# ---------------------------------------------------------------------------
class ClienteGemini:
    """API de Gemini (Google AI Studio). La clave se crea en https://aistudio.google.com/apikey."""

    URL = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"

    def __init__(self, api_key: str, modelo: str) -> None:
        self.api_key = api_key
        self.modelo = modelo

    def generar(self, instrucciones: str, contenido: str, esquema: dict[str, Any]) -> str:
        cuerpo = {
            "systemInstruction": {"parts": [{"text": instrucciones}]},
            "contents": [{"role": "user", "parts": [{"text": contenido}]}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
                "responseJsonSchema": esquema,
            },
        }
        try:
            r = httpx.post(self.URL.format(modelo=self.modelo), json=cuerpo, timeout=120.0,
                           headers={"x-goog-api-key": self.api_key})
        except httpx.HTTPError as exc:
            raise RuntimeError(f"Gemini no responde: {exc}") from exc
        if r.status_code in (400, 401, 403, 404):
            raise ErrorPermanente(f"Gemini {r.status_code}: {r.text[:300]}")
        r.raise_for_status()
        candidatos = r.json().get("candidates") or []
        if not candidatos:
            raise RuntimeError(f"Gemini sin respuesta: {r.text[:300]}")
        c = candidatos[0]
        if c.get("finishReason") not in (None, "STOP"):
            raise RuntimeError(f"Respuesta incompleta de Gemini (finishReason={c.get('finishReason')})")
        partes = (c.get("content") or {}).get("parts") or []
        return "".join(p.get("text", "") for p in partes if not p.get("thought"))

# ---------------------------------------------------------------------------
# Clasificador con caché
# ---------------------------------------------------------------------------
def clave_entidad(nombre: str, naturalesa: str | None) -> str:
    """Clave de la caché: el mismo nombre y naturaleza se clasifican una sola vez."""
    return f"{clave(nombre)}|{clave(naturalesa or '')}"


class ClasificadorAmbito:
    def __init__(self, cache_path: Path, cliente: ClienteIA | None, por_defecto: str) -> None:
        self.cache_path = cache_path
        self.cliente = cliente
        self.por_defecto = por_defecto
        self._lock = threading.Lock()
        self._cache: dict[str, str] = {}
        if cache_path.is_file():
            self._cache = json.loads(cache_path.read_text(encoding="utf-8"))

    @property
    def disponible(self) -> bool:
        """True si se puede llamar a la IA (hay clave y está activada)."""
        return self.cliente is not None

    @property
    def modelo(self) -> str | None:
        return self.cliente.modelo if self.cliente else None

    # ------------------------------------------------------------------ API
    def ambito(self, nombre: str, naturalesa: str | None) -> str | None:
        """Ámbito ya clasificado (de la caché), o None si no se ha podido clasificar."""
        return self._cache.get(clave_entidad(nombre, naturalesa))

    def clasificar(self, entidades: list[dict[str, str | None]]) -> int:
        """Clasifica con la IA las entidades que no estén en la caché.

        Cada entidad es {'nombre', 'naturalesa', 'web'}. Devuelve cuántas se han clasificado ahora.
        """
        pendientes: dict[str, dict[str, str | None]] = {}
        for e in entidades:
            if e.get("nombre"):
                k = clave_entidad(e["nombre"], e.get("naturalesa"))
                if k not in self._cache:
                    pendientes.setdefault(k, e)
        if not pendientes or not self.disponible:
            return 0

        nuevas = 0
        items = list(pendientes.items())
        with self._lock:
            for i in range(0, len(items), TAMANO_LOTE):
                lote = items[i:i + TAMANO_LOTE]
                try:
                    resultado = self._llamar([e for _, e in lote])
                except ErrorPermanente as exc:
                    log.warning("Clasificación de ámbito con IA desactivada en esta carga: %s", exc)
                    break
                except Exception as exc:  # Red, límite de uso, respuesta rara...: se sigue con el siguiente lote.
                    log.warning("Clasificación de ámbito con IA fallida en un lote: %s", exc)
                    continue
                for n, (k, _) in enumerate(lote):
                    ambito = resultado.get(n)
                    if ambito in AMBITOS:
                        self._cache[k] = ambito
                        nuevas += 1
                self.guardar()
        return nuevas

    def guardar(self) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.cache_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._cache, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
        tmp.replace(self.cache_path)

    # ------------------------------------------------------------ interno
    def _llamar(self, lote: list[dict[str, str | None]]) -> dict[int, str]:
        """Una petición a la IA para un lote. Devuelve {posición en el lote: ámbito}."""
        datos = [
            {"id": n, "nombre": e["nombre"], "naturalesa": e.get("naturalesa"), "web": e.get("web")}
            for n, e in enumerate(lote)
        ]
        texto = self.cliente.generar(INSTRUCCIONES, json.dumps(datos, ensure_ascii=False), ESQUEMA)
        return {c["id"]: c["ambito"] for c in json.loads(texto)["clasificaciones"]}


def crear_cliente(proveedor: str, gemini_api_key: str | None, anthropic_api_key: str | None,
                  modelo: str | None) -> ClienteIA | None:
    """Cliente del proveedor elegido, o None si no hay clave."""
    proveedor = proveedor.lower()
    if proveedor == "gemini":
        return ClienteGemini(gemini_api_key, modelo or "gemini-3.5-flash") if gemini_api_key else None
    if proveedor == "claude":
        return ClienteClaude(anthropic_api_key, modelo or "claude-opus-5-5") if anthropic_api_key else None
    raise ValueError(f"CLASIFICACION_IA_PROVEEDOR desconocido: {proveedor} (usa 'gemini' o 'claude')")


@lru_cache
def get_clasificador() -> ClasificadorAmbito:
    s = get_settings()
    cliente = None
    if s.clasificacion_ia_activa:
        cliente = crear_cliente(s.clasificacion_ia_proveedor, s.gemini_api_key, s.anthropic_api_key,
                                s.clasificacion_ia_modelo)
    return ClasificadorAmbito(s.ambitos_cache_path, cliente, s.ambito_por_defecto_cat)
