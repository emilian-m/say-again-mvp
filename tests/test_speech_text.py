from sayagain.speech_text import normalize_speech, number


def test_normalization_preserves_date_and_minute_values():
    assert (
        normalize_speech("22. Februar 2027 um 13:30 Uhr")
        == "zweiundzwanzigsten Februar zweitausendsiebenundzwanzig um dreizehn Uhr dreißig"
    )
    assert (
        normalize_speech("15. Januar 2027 um 09:30 Uhr auf 15:00 Uhr")
        == "fünfzehnten Januar zweitausendsiebenundzwanzig um neun Uhr dreißig auf fünfzehn Uhr"
    )
    assert (
        normalize_speech("2027-02-22 um 10 Uhr")
        == "zweiundzwanzigsten februar zweitausendsiebenundzwanzig um zehn Uhr"
    )


def test_text_without_explicit_date_is_not_rewritten():
    assert (
        normalize_speech("Bitte wiederholen Sie Ihre Anfrage.")
        == "Bitte wiederholen Sie Ihre Anfrage."
    )
    assert number(2027) == "zweitausendsiebenundzwanzig"
