"""Validaciones y reparaciones compartidas (app/etl/extractors/comun.py)."""

import pytest

from app.dominio import normalizacion as comun


@pytest.fixture
def inc(informe):
    return comun.Incidencias(informe, "X")


def severidades(informe):
    return [i.severidad for i in informe.incidencias]


@pytest.mark.parametrize("valor", [None, "", "  ", "_U", "N/A", "null"])
def test_texto_valores_nulos(valor) -> None:
    assert comun.texto(valor) is None


def test_texto_colapsa_espacios() -> None:
    assert comun.texto("  Calle   Mayor \n 1 ") == "Calle Mayor 1"


def test_telefonos_prefijo_y_varios_numeros(inc, informe) -> None:
    assert comun.telefonos(["(34)928414484", "650399867\n629401111"], inc) == ["928414484", "650399867", "629401111"]
    assert informe.incidencias == []


def test_telefonos_pegados_y_no_validos(inc, informe) -> None:
    assert comun.telefonos(["963000000963000001", "5", "_U"], inc) == ["963000000", "963000001"]
    assert severidades(informe) == ["aviso"]  # solo el '5'


@pytest.mark.parametrize("entrada, esperado", [
    ("laia@1x1microcreditorg", "laia@1x1microcredit.org"),
    ("buendiaresidencia@hotmail,com", "buendiaresidencia@hotmail.com"),
    ("ESPURNA@ESPURNA.ORG", "espurna@espurna.org"),
    ("registro@aigües.es", "registro@aigües.es"),
])
def test_email_reparado_o_valido(inc, entrada, esperado) -> None:
    assert comun.email(entrada, inc) == esperado


def test_email_de_relleno_y_no_valido(inc, informe) -> None:
    assert comun.email("zero@gva.es", inc, relleno=("zero@gva.es",)) is None
    assert comun.email("recepcion.muchamiel.grupocasaverde.com", inc) is None
    assert severidades(informe) == ["aviso", "aviso"]


@pytest.mark.parametrize("entrada, esperado, reparado", [
    ("wwwadepsi.org", "https://www.adepsi.org", True),
    ("http://wwwigmancat", "http://www.igman.cat", True),
    ("http://ca180gradosinfo/", "http://ca180grados.info", True),
    ("www.anar.org", "https://www.anar.org", False),  # añadir el esquema es normalizar, no reparar
])
def test_url(inc, informe, entrada, esperado, reparado) -> None:
    assert comun.url(entrada, inc) == esperado
    assert ("reparado" in severidades(informe)) is reparado


def test_url_irrecuperable(inc, informe) -> None:
    assert comun.url("blogapostoladodelmar", inc) is None
    assert severidades(informe) == ["aviso"]


def test_codigo_postal(inc, informe) -> None:
    assert comun.codigo_postal("8001", inc) == "08001"
    assert comun.codigo_postal("08A01", inc) is None
    assert severidades(informe) == ["reparado", "aviso"]


def test_separar_palabras() -> None:
    assert comun.separar_palabras("AccióSolidàriaIgman") == "Acció Solidària Igman"
    assert comun.separar_palabras("PladelVinyet,9BlocDbaixos", numeros=True) == "Pladel Vinyet, 9 Bloc Dbaixos"
    assert comun.esta_aplastado("SantCugatdelVallès")
    assert not comun.esta_aplastado("Barcelona")


def test_reordenar_articulo() -> None:
    assert comun.reordenar_articulo("Palmas de Gran Canaria (Las)") == "Las Palmas de Gran Canaria"
    assert comun.reordenar_articulo("Hospitalet de Llobregat, L'") == "L'Hospitalet de Llobregat"
    assert comun.reordenar_articulo("Barcelona") == "Barcelona"


def test_municipios_tabla_ine() -> None:
    assert comun.municipio_por_nombre("SantCugatdelVallès", ("08",)) == ("08205", "Sant Cugat del Vallès")
    assert comun.municipio_por_nombre("PratdeLlobregat(El)", ("08",))[1] == "El Prat de Llobregat"
    assert comun.municipio_por_codigo("35003") == "Antigua"


def test_calle_para_geocodificar() -> None:
    assert comun.calle_para_geocodificar("Calle Lomo La Plana, 28, 2º B") == "Calle Lomo La Plana 28"
    assert comun.calle_para_geocodificar("Calle Doctor Verneau, s/n") == "Calle Doctor Verneau"
    assert comun.calle_para_geocodificar("Travessera de Gràcia, 84baixos") == "Travessera de Gràcia 84"
    assert comun.calle_para_geocodificar("Carrer Centre 10àtic 1a") == "Carrer Centre 10"
    assert comun.calle_para_geocodificar("Pelai 44, 5e 3ª") == "Pelai 44"
    assert comun.calle_para_geocodificar("Calle 18 de Julio, 5") == "Calle 18 de Julio 5"


def test_separar_preposiciones_en_direcciones() -> None:
    sep = lambda t: comun.separar_palabras(t, numeros=True, preposiciones=True)
    assert sep("TravesseradeGràcia,84baixos") == "Travessera de Gràcia, 84baixos"
    assert sep("GranViadelesCortsCatalanes,1000") == "Gran Via de les Corts Catalanes, 1000"
    assert sep("PlaçadelaVila,1") == "Plaça de la Vila, 1"
    assert sep("AlcaldeRovira,3") == "Alcalde Rovira, 3"
    # Sin preposiciones=True (nombres) no cambia lo de siempre.
    assert comun.separar_palabras("SolidàriadelVallès") == "Solidàriadel Vallès"


def test_email_con_nota_entre_parentesis(inc, informe) -> None:
    assert comun.email("juliamargarita@yahooes(personal)", inc) == "juliamargarita@yahoo.es"
    assert severidades(informe) == ["reparado", "reparado"]  # nota quitada + punto del dominio


def test_url_con_esquema_repetido(inc, informe) -> None:
    assert comun.url("http://https://wwwisilcat", inc) == "https://www.isil.cat"
    assert severidades(informe) == ["reparado"]


@pytest.mark.parametrize("entrada, esperado", [
    ("alicia@oliva.esmp@oliva.es", "alicia@oliva.es / mp@oliva.es"),
    ("administracion@avapace.org/contabilidad@avapace.org", "administracion@avapace.org / contabilidad@avapace.org"),
    ("info@cicracoop", "info@cicra.coop"),
    ("hola@ocularisong", "hola@ocularis.ong"),
])
def test_varios_emails_y_nuevos_dominios(inc, entrada, esperado) -> None:
    assert comun.email(entrada, inc) == esperado


def test_telefono_con_extension_y_prefijo_repetido(inc) -> None:
    assert comun.telefonos(["932065910 Ext187", "933570212(230)", "(34)+34650393946"], inc) == [
        "932065910", "933570212", "650393946"]


def test_url_perfil_de_instagram(inc) -> None:
    assert comun.url("http://@teixpetaniloyant(Instagram)", inc) == "https://www.instagram.com/teixpetaniloyant"


def test_comprobar_codigo_postal() -> None:
    from app.dominio.informe import PipelineReport

    inc = comun.Incidencias(PipelineReport("catalunya", "x"), "1")
    assert comun.comprobar_codigo_postal(inc, "08031", "08016") == "08016"  # CP del origen erróneo
    assert comun.comprobar_codigo_postal(inc, "08006", "08006") == "08006"
    assert comun.comprobar_codigo_postal(inc, "08901", "08801") == "08801"  # otra zona: CartoCiudad manda
    assert comun.comprobar_codigo_postal(inc, "08006", None) == "08006"  # sin dirección exacta: se mantiene
    assert comun.comprobar_codigo_postal(inc, None, "17003") == "17003"


def test_cp_de_valencia_por_geocodificacion_inversa() -> None:
    from app.aplicacion.extractores import get_extractor
    from app.dominio.informe import PipelineReport

    cps = ["46002", "12001", None]

    class Falso:
        def codigo_postal(self, lat, lon):
            return cps.pop(0)

    extractor = get_extractor("valenciana", Falso())
    inc = comun.Incidencias(PipelineReport("valenciana", "x"), "1")
    assert extractor.codigo_postal_por_coordenadas(inc, 39.47, -0.37, "46") == "46002"
    assert extractor.codigo_postal_por_coordenadas(inc, 39.47, -0.37, "46") is None  # otra provincia
    assert extractor.codigo_postal_por_coordenadas(inc, 39.47, -0.37, "46") is None  # no encontrado
    assert extractor.codigo_postal_por_coordenadas(inc, None, None, "46") is None
