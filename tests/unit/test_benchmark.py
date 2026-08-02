from windows_audio_transcriber.benchmark import normalize_words, word_error_details


def test_english_wer_normalizes_case_and_punctuation() -> None:
    result = word_error_details("Hello, WORLD!", "hello world", "en")
    assert result["wer"] == 0


def test_turkish_normalization_preserves_dotted_and_dotless_i() -> None:
    assert normalize_words("IŞIK, İYİ!", "tr") == ["ışık", "iyi"]


def test_known_wer_counts() -> None:
    result = word_error_details("bir iki üç", "bir dört üç beş", "tr")
    assert result["reference_words"] == 3
    assert result["errors"] == 2
    assert result["substitutions"] == 1
    assert result["insertions"] == 1
    assert result["wer"] == 2 / 3


def test_empty_reference_behavior_is_defined() -> None:
    assert word_error_details("", "", "en")["wer"] == 0
    assert word_error_details("", "word", "en")["wer"] == 1

