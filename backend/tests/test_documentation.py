"""Page /documentation : code d'accès, laissez-passer, chapitres et captures."""
import pytest
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APIClient

from apps.documentation import services

API = "/api/v1/documentation"


@pytest.fixture(autouse=True)
def contenu(tmp_path, monkeypatch):
    cache.clear()
    content, captures = tmp_path / "contenu", tmp_path / "captures"
    content.mkdir(), captures.mkdir()
    (content / "02-site-public.md").write_text("# Le site public\n\n## Accueil\n", encoding="utf-8")
    (content / "01-prise-en-main.md").write_text("# Prise en main\n\nBienvenue.\n", encoding="utf-8")
    (content / "brouillon.md").write_text("# Pas un chapitre\n", encoding="utf-8")
    (captures / "01-accueil.jpg").write_bytes(b"\xff\xd8\xff\xe0jpeg")
    from PIL import Image
    Image.new("RGB", (64, 40), "white").save(captures / "02-catalogue.jpg", "JPEG")
    monkeypatch.setattr(services, "CONTENT_DIR", content)
    monkeypatch.setattr(services, "CAPTURES_DIR", captures)


def _pass(client):
    resp = client.post(f"{API}/acces", {"code": "CODE-TEST"}, format="json")
    assert resp.status_code == 200, resp.data
    return resp.data["token"]


@override_settings(DOCUMENTATION_ACCESS_CODE="CODE-TEST")
def test_le_bon_code_ouvre_la_documentation_dans_l_ordre_des_chapitres():
    client = APIClient()
    token = _pass(client)
    resp = client.get(f"{API}/", HTTP_X_DOCUMENTATION_TOKEN=token)
    assert resp.status_code == 200
    assert [c["title"] for c in resp.data["chapters"]] == ["Prise en main", "Le site public"]
    assert resp.data["chapters"][1]["slug"] == "02-site-public"
    # Dimensions des captures lisibles ; un fichier illisible est simplement ignoré.
    assert resp.data["captures"] == {"02-catalogue.jpg": [64, 40]}


@override_settings(DOCUMENTATION_ACCESS_CODE="CODE-TEST")
def test_le_code_accepte_minuscules_et_espaces():
    resp = APIClient().post(f"{API}/acces", {"code": "  code-test "}, format="json")
    assert resp.status_code == 200


@override_settings(DOCUMENTATION_ACCESS_CODE="CODE-TEST")
def test_sans_laissez_passer_ou_avec_un_faux_rien_n_est_servi():
    client = APIClient()
    assert client.get(f"{API}/").status_code == 403
    assert client.get(f"{API}/", HTTP_X_DOCUMENTATION_TOKEN="faux").status_code == 403
    assert client.get(f"{API}/captures/01-accueil.jpg").status_code == 403
    assert client.get(f"{API}/captures/01-accueil.jpg?t=faux").status_code == 403


@override_settings(DOCUMENTATION_ACCESS_CODE="CODE-TEST")
def test_mauvais_code_puis_trop_d_essais():
    client = APIClient()
    for _ in range(services.FAILED_MAX_PER_IP):
        resp = client.post(f"{API}/acces", {"code": "ACATHECPA0000"}, format="json")
        assert resp.status_code == 400
        assert resp.data["detail"] == "Code d'accès incorrect."
    resp = client.post(f"{API}/acces", {"code": "CODE-TEST"}, format="json")
    assert resp.status_code == 429  # même le bon code attend la fin du blocage
    assert "Trop d'essais" in resp.data["detail"]


@override_settings(DOCUMENTATION_ACCESS_CODE="")
def test_sans_code_regle_la_documentation_reste_fermee():
    client = APIClient()
    assert client.post(f"{API}/acces", {"code": ""}, format="json").status_code == 503
    assert client.get(f"{API}/").status_code == 503


def test_changer_le_code_annule_les_laissez_passer():
    client = APIClient()
    with override_settings(DOCUMENTATION_ACCESS_CODE="CODE-TEST"):
        token = _pass(client)
    with override_settings(DOCUMENTATION_ACCESS_CODE="NOUVEAU-CODE"):
        assert client.get(f"{API}/", HTTP_X_DOCUMENTATION_TOKEN=token).status_code == 403


@override_settings(DOCUMENTATION_ACCESS_CODE="CODE-TEST")
def test_captures_servies_avec_le_laissez_passer_et_noms_controles():
    client = APIClient()
    token = _pass(client)
    resp = client.get(f"{API}/captures/01-accueil.jpg?t={token}")
    assert resp.status_code == 200
    assert resp["Content-Type"] == "image/jpeg"
    assert b"".join(resp.streaming_content) == b"\xff\xd8\xff\xe0jpeg"
    assert client.get(f"{API}/captures/01-absente.jpg?t={token}").status_code == 404
    for name in ("..%2Fservices.py", "services.py", "01-accueil.svg"):
        assert client.get(f"{API}/captures/{name}?t={token}").status_code == 404


@override_settings(DOCUMENTATION_ACCESS_CODE="CODE-TEST")
def test_une_session_expiree_du_site_ne_gene_pas_la_lecture():
    client = APIClient()
    token = _pass(client)
    client.credentials(HTTP_AUTHORIZATION="Bearer jeton-expire")
    assert client.get(f"{API}/", HTTP_X_DOCUMENTATION_TOKEN=token).status_code == 200


@override_settings(DOCUMENTATION_ACCESS_CODE="CODE-TEST")
def test_sans_dossiers_de_contenu_la_page_repond_vide(tmp_path, monkeypatch):
    # Le texte et les captures sont hors du dépôt : un poste sans eux ne plante pas.
    monkeypatch.setattr(services, "CONTENT_DIR", tmp_path / "absent-contenu")
    monkeypatch.setattr(services, "CAPTURES_DIR", tmp_path / "absent-captures")
    client = APIClient()
    resp = client.get(f"{API}/", HTTP_X_DOCUMENTATION_TOKEN=_pass(client))
    assert resp.status_code == 200
    assert resp.data["chapters"] == [] and resp.data["captures"] == {}
