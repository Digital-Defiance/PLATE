from scripts.build_unicode_font_corpus import TEXTS, family_key, family_split


def test_family_split_is_stable_across_unicode_spellings():
    assert family_key("Cafe\u0301") == family_key("Café")
    assert family_split("Cafe\u0301", 714) == family_split("Café", 714)
    assert family_key("日本語") != family_key("한국어")
    assert family_split("日本語", 714) in {"train", "validation", "test"}


def test_corpus_includes_scripts_and_punctuation():
    assert {"ascii_punctuation", "latin_accents", "greek", "cyrillic", "arabic",
            "hebrew", "devanagari", "japanese", "korean", "chinese"} <= TEXTS.keys()
    assert all(len(texts) >= 2 for texts in TEXTS.values())


def test_evaluation_texts_cover_all_groups_without_reusing_training_lines():
    from scripts.build_unicode_font_corpus import EVAL_TEXTS

    assert set(EVAL_TEXTS) == set(TEXTS) | {"ascii_words"}
    for group, texts in TEXTS.items():
        assert not set(texts) & set(EVAL_TEXTS[group])
