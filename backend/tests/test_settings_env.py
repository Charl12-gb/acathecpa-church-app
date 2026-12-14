"""Reading environment variables: an empty value counts as unset.

The deployment script adds new variables to the production .env with an empty
value; until they are filled in, the defaults must keep applying.
"""
import pytest

from config.settings import env, env_bool, env_list


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_value_falls_back_to_default(monkeypatch, value):
    monkeypatch.setenv("ACA_TEST_VAR", value)
    assert env("ACA_TEST_VAR", "https://sandbox-api.feexpay.me") == "https://sandbox-api.feexpay.me"
    assert env_bool("ACA_TEST_VAR", True) is True
    assert env_list("ACA_TEST_VAR", "mtn,moov") == ["mtn", "moov"]


def test_missing_variable_uses_default(monkeypatch):
    monkeypatch.delenv("ACA_TEST_VAR", raising=False)
    assert env("ACA_TEST_VAR", "feexpay") == "feexpay"
    assert env("ACA_TEST_VAR") == ""


def test_filled_value_wins_over_default(monkeypatch):
    monkeypatch.setenv("ACA_TEST_VAR", "False")
    assert env("ACA_TEST_VAR", "x") == "False"
    assert env_bool("ACA_TEST_VAR", True) is False
    monkeypatch.setenv("ACA_TEST_VAR", " mtn , wave_ci ,")
    assert env_list("ACA_TEST_VAR", "moov") == ["mtn", "wave_ci"]
