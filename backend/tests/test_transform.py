from app.etl.transform import build_entidad


def test_catalunya_aliases_con_acentos() -> None:
    row = {
        "número registre": "306",
        "nom de l'entitat": "Fundació Exemple",
        "adreça": "Carrer Major 10",
        "municipi": "Barcelona",
        "codi postal": "08001",
        "correu electrònic": "info@example.org",
    }

    entidad, incidencias = build_entidad("catalunya", row, 1)

    assert entidad is not None
    assert entidad["source_id"] == "306"
    assert entidad["nombre"] == "Fundació Exemple"
    assert entidad["direccion"] == "Carrer Major 10"
    assert entidad["codigo_postal"] == "08001"
    assert entidad["provincia_codigo"] == "08"
    assert entidad["provincia_nombre"] == "Barcelona"
    assert entidad["contacto"] == "info@example.org"
    assert incidencias == []


def test_catalunya_aliases_del_exportador_sin_acentos() -> None:
    row = {
        "n_mero_registre": "306",
        "nom_de_l_entitat": "Fundació Exemple",
        "adre_a": "Carrer Major 10",
        "codi_postal": "08001",
        "municipi": "Barcelona",
    }

    entidad, incidencias = build_entidad("catalunya", row, 1)

    assert entidad is not None
    assert entidad["nombre"] == "Fundació Exemple"
    assert entidad["codigo_postal"] == "08001"
    assert incidencias == []


def test_sin_nombre_se_descarta() -> None:
    entidad, incidencias = build_entidad("canarias", {"numero_registro": "1"}, 7)

    assert entidad is None
    assert incidencias[0].severidad == "error"
    assert incidencias[0].source_id == "1"
