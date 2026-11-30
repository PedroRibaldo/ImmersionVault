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


from immersionvault.languages import (  # noqa: E402
    NATIVES, TARGETS, native, native_name, resolve_region, target, target_name, valid_pair,
)


def test_targets_and_natives_registered():
    assert list(TARGETS) == ["es", "en", "it"]
    assert list(NATIVES) == ["pt-BR", "en", "es", "it", "fr", "de"]


def test_every_region_defines_both_genders_with_matching_prefix():
    for code, lang in TARGETS.items():
        assert lang.voices, code
        for region, voice in lang.voices.items():
            assert region.split("-")[0] == code
            assert voice.female.startswith(region) and voice.male.startswith(region)
            assert voice.female.endswith("Neural") and voice.male.endswith("Neural")


def test_every_target_has_prompt_hints():
    for lang in TARGETS.values():
        assert lang.grammar_hint and lang.region_examples


def test_english_and_italian_voices():
    assert voice_for("en", "en-GB", "male") == "en-GB-RyanNeural"
    assert voice_for("en", None, "female") == "en-US-JennyNeural"
    assert voice_for("it", "it-IT", "female") == "it-IT-ElsaNeural"


def test_region_aliases_per_language():
    assert region_from_label("en", "United Kingdom") == "en-GB"
    assert region_from_label("en", "USA") == "en-US"
    assert region_from_label("es", "USA") == "es-US"
    assert region_from_label("it", "Italia") == "it-IT"


def test_names_and_lookups():
    assert target("it").name == "Italian"
    assert target_name("en") == "English" and target_name("xx") == "xx"
    assert native("pt-BR").name == "Brazilian Portuguese"
    assert native_name("de") == "German" and native_name("xx") == "xx"
    assert native("pt-BR").base == "pt"


def test_valid_pair_blocks_same_language_and_unknowns():
    assert valid_pair("pt-BR", "es")
    assert valid_pair("en", "it")
    assert not valid_pair("en", "en")
    assert not valid_pair("es", "es")
    assert not valid_pair("xx", "es")
    assert not valid_pair("en", "fr")  # French is native-only in Release 1


def test_resolve_region_falls_back_to_first():
    assert resolve_region("es", "es-AR") == "es-AR"
    assert resolve_region("es", None) == "es-MX"
    assert resolve_region("it", "es-AR") == "it-IT"
