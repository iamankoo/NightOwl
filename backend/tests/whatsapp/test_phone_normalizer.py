import pytest

from app.whatsapp.exceptions import WhatsAppConfigurationError
from app.whatsapp.phone_normalizer import mask_number, normalize_number


def test_plus_prefixed_number_is_used_as_is():
    assert normalize_number("+919876543210", "91") == "919876543210"


def test_country_code_prefixed_number_without_plus():
    assert normalize_number("919876543210", "91") == "919876543210"


def test_bare_local_number_assumes_default_country_code():
    assert normalize_number("9876543210", "91") == "919876543210"


def test_whitespace_and_punctuation_are_stripped():
    assert normalize_number("+91 98765-43210", "91") == "919876543210"


def test_empty_number_is_a_configuration_error():
    with pytest.raises(WhatsAppConfigurationError):
        normalize_number("", "91")


def test_ambiguous_number_is_a_configuration_error_never_guessed():
    # 11 digits, not matching country-code+10 nor a bare 10-digit number.
    with pytest.raises(WhatsAppConfigurationError):
        normalize_number("12345678901", "91")


def test_too_short_plus_number_is_a_configuration_error():
    with pytest.raises(WhatsAppConfigurationError):
        normalize_number("+123", "91")


def test_mask_number_hides_the_middle_digits():
    assert mask_number("919876543210") == "+91******3210"


def test_mask_number_handles_short_numbers_safely():
    assert mask_number("12345") == "+*****"


def test_mask_number_empty_is_empty():
    assert mask_number("") == ""
