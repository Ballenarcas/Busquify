from app.etl.extractors import get_extractor


def test_catalunya_xml_extractor(tmp_path) -> None:
    path = tmp_path / "catalunya.xml"
    path.write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
        <arrel>
          <entitats>
            <entitat>
              <nom>Fundacio Exemple</nom>
              <nif>G12345678</nif>
              <codi_postal>08001</codi_postal>
              <municipi>Barcelona</municipi>
            </entitat>
          </entitats>
        </arrel>""",
        encoding="utf-8",
    )
    rows = list(get_extractor("catalunya").extract(path))
    assert len(rows) == 1
    assert rows[0]["nom"] == "Fundacio Exemple"
    assert rows[0]["codi_postal"] == "08001"


def test_valenciana_csv_extractor(tmp_path) -> None:
    path = tmp_path / "valenciana.csv"
    path.write_text(
        "denominacion;cif;direccion;municipio;codigo_postal\n"
        "Centre Exemple;G12345678;Carrer Major 1;Valencia;46001\n",
        encoding="utf-8",
    )
    rows = list(get_extractor("valenciana").extract(path))
    assert len(rows) == 1
    assert rows[0]["denominacion"] == "Centre Exemple"
    assert rows[0]["codigo_postal"] == "46001"
