from app.etl.transform import build_entidad


def test_catalunya_catalan_aliases() -> None:
    row = {
        "nom": "Fundació Exemple",
        "nif": "G-12345678",
        "adreca": "Carrer Major 10",
        "municipi": "Barcelona",
        "codi_postal": "08001",
        "correu_electronic": "info@example.org",
    }
    entidad, incidencias = build_entidad("catalunya", row, 1)
    assert entidad is not None
    assert entidad["nombre"] == "Fundació Exemple"
    assert entidad["cif"] == "G12345678"
    assert entidad["cp"] == "08001"
    assert entidad["comunidad"] == "Catalunya"
    assert entidad["email"] == "info@example.org"
    assert incidencias == []
