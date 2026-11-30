from immersionvault.languages import (
    region_from_label, region_label, regions, voice_for,
)


def test_regions_lists_spanish_codes_with_labels():
    codes = [code for code, _ in regions("es")]
    assert codes[0] == "es-MX"
    assert {"es-ES", "es-AR", "es-CO", "es-CL", "es-US"} <= set(codes)


def test_region_label():
    assert region_label("es", "es-AR") == "Argentina"
    assert region_label("es", "xx-YY") == "xx-YY"


def test_voice_for_region_and_gender():
    assert voice_for("es", "es-AR", "male") == "es-AR-TomasNeural"
    assert voice_for("es", "es-MX", "female") == "es-MX-DaliaNeural"


def test_voice_for_unknown_region_falls_back_to_first_region():
    assert voice_for("es", "es-ZZ", "female") == "es-MX-DaliaNeural"
    assert voice_for("es", None, "female") == "es-MX-DaliaNeural"


def test_region_from_label_handles_names_and_accents():
    assert region_from_label("es", "Spain") == "es-ES"
    assert region_from_label("es", "España") == "es-ES"
    assert region_from_label("es", "méxico") == "es-MX"
    assert region_from_label("es", "es-AR") == "es-AR"


def test_region_from_label_unknown_or_empty():
    assert region_from_label("es", "Latin America") is None
    assert region_from_label("es", None) is None
    assert region_from_label("es", "") is None
