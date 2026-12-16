"""
Photos libres (Pexels) : la recherche ne débite rien mais demande de pouvoir
payer une photo ; l'import débite « cover_photo », n'accepte qu'un id des
derniers résultats de la personne et ne télécharge que depuis images.pexels.com.
Aucune requête réseau : Pexels est simulé.
"""
from __future__ import annotations

import io

import pytest
from PIL import Image

from apps.ai_assist import photos
from apps.ai_assist.models import AICreditBatch, AIUsage, AIUsageStatus
from tests.ia_support import API, ai_on, client_for, give_credits, people, roles, simulation  # noqa: F401


def _jpeg() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (40, 30), (200, 120, 60)).save(buffer, "JPEG")
    return buffer.getvalue()


def _pexels_photo(photo_id: int, host: str = "images.pexels.com") -> dict:
    base = f"https://{host}/photos/{photo_id}/pexels-photo-{photo_id}.jpeg"
    return {
        "id": photo_id, "width": 4000, "height": 2667, "url": f"https://www.pexels.com/photo/{photo_id}/",
        "photographer": "Kwame Asante", "photographer_url": "https://www.pexels.com/@kwame",
        "alt": "Bible ouverte sur une table",
        "src": {"original": base, "large2x": base + "?w=1880", "large": base + "?h=650", "medium": base + "?h=350"},
    }


@pytest.fixture
def pexels(monkeypatch):
    state = {"queries": [], "pages": {}, "error": None}

    def fake_get(query, page):
        if state["error"]:
            raise photos.PhotoError(state["error"])
        state["queries"].append((query, page))
        return state["pages"].get(page, {"photos": [], "next_page": None})

    monkeypatch.setattr(photos, "_pexels_get", fake_get)
    state["pages"][1] = {"photos": [_pexels_photo(101), _pexels_photo(102), _pexels_photo(103, host="evil.example")],
                         "next_page": "https://api.pexels.com/v1/search?page=2"}
    return state


@pytest.fixture
def prof(people):
    return people["professor"]


@pytest.fixture
def media(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    return tmp_path


def _search(client, q="bible ouverte", page=1):
    return client.get(f"{API}/ai/photos/search", {"q": q, "page": page})


def _import(client, photo_id):
    return client.post(f"{API}/ai/photos/import", {"photo_id": photo_id}, format="json")


def test_search_needs_enough_credits_but_spends_none(prof, ai_on, pexels):
    client = client_for(prof)
    resp = _search(client)
    assert resp.status_code == 402 and resp.data["code"] == "INSUFFICIENT_CREDITS"
    assert resp.data["needed"] == 1 and resp.data["balance"] == 0
    assert pexels["queries"] == []

    give_credits(prof, 3)
    resp = _search(client)
    assert resp.status_code == 200
    assert resp.data["page"] == 1 and resp.data["has_more"] is True and resp.data["cost"] == 1
    # La photo hébergée ailleurs que sur images.pexels.com n'est pas proposée.
    assert [p["id"] for p in resp.data["photos"]] == [101, 102]
    photo = resp.data["photos"][0]
    assert set(photo) == {"id", "thumb", "preview", "width", "height", "photographer", "photographer_url",
                          "pexels_url", "alt"}
    assert photo["photographer"] == "Kwame Asante" and photo["pexels_url"].startswith("https://www.pexels.com/")
    assert AICreditBatch.objects.get().credits_remaining == 3 and not AIUsage.objects.exists()


def test_search_validation_and_errors(prof, ai_on, pexels):
    give_credits(prof, 3)
    client = client_for(prof)
    assert _search(client, q="  ").status_code == 400
    assert _search(client, q="x" * 101).status_code == 400
    pexels["error"] = "PHOTOS_UNAVAILABLE"
    resp = _search(client)
    assert resp.status_code == 503 and resp.data["code"] == "PHOTOS_UNAVAILABLE"
    pexels["error"] = "PHOTOS_NOT_CONFIGURED"
    assert _search(client).data["code"] == "PHOTOS_NOT_CONFIGURED"


def test_photos_not_configured_without_pexels_key(prof, ai_on):
    ai_on.PEXELS_API_KEY = ""
    give_credits(prof, 3)
    resp = _search(client_for(prof))
    assert resp.status_code == 503
    assert resp.data == {"detail": "La recherche de photos n'est pas encore disponible.", "code": "PHOTOS_NOT_CONFIGURED"}
    assert client_for(prof).get(f"{API}/ai/account").data["photos_configured"] is False


def test_import_a_photo(prof, ai_on, pexels, media, monkeypatch):
    give_credits(prof, 3)
    client = client_for(prof)
    _search(client)
    downloaded = []

    def fake_download(url):
        downloaded.append(url)
        return _jpeg()

    monkeypatch.setattr(photos, "download", fake_download)
    resp = _import(client, 101)
    assert resp.status_code == 200, resp.data
    assert resp.data["credit"] == "Photo : Kwame Asante sur Pexels"
    assert resp.data["credits_spent"] == 1 and resp.data["balance"] == 2
    assert "/media/uploads/image/photo-pexels-101-" in resp.data["url"] and resp.data["url"].endswith(".jpg")
    assert downloaded == ["https://images.pexels.com/photos/101/pexels-photo-101.jpeg?w=1880"]
    assert list((media / "uploads" / "image").iterdir())
    usage = AIUsage.objects.get()
    assert usage.action == "cover_photo" and usage.status == AIUsageStatus.SUCCEEDED
    assert usage.target_label == "Bible ouverte sur une table"


def test_import_refuses_an_unknown_id(prof, ai_on, pexels, people):
    give_credits(prof, 3)
    client = client_for(prof)
    _search(client)
    resp = _import(client, 999)
    assert resp.status_code == 400 and resp.data["code"] == "PHOTO_UNKNOWN"
    # Les résultats d'une autre personne ne comptent pas.
    give_credits(people["admin"], 3)
    assert _import(client_for(people["admin"]), 101).data["code"] == "PHOTO_UNKNOWN"
    # Ni une photo écartée (hébergée ailleurs).
    assert _import(client, 103).data["code"] == "PHOTO_UNKNOWN"
    assert _import(client, "abc").status_code == 400
    assert not AIUsage.objects.exists()


def test_import_refuses_another_host_without_debit(prof, ai_on, media):
    batch = give_credits(prof, 3)
    photos.remember(prof.id, [{"id": 555, "photographer": "X", "_download": "https://evil.example/x.jpg"}])
    resp = _import(client_for(prof), 555)
    assert resp.status_code == 502 and resp.data["code"] == "PHOTO_FAILED"
    batch.refresh_from_db()
    assert batch.credits_remaining == 3 and not AIUsage.objects.exists()


@pytest.mark.parametrize("url", [
    "http://images.pexels.com/photos/1.jpeg",
    "https://images.pexels.com.evil.example/photos/1.jpeg",
    "https://evil.example/images.pexels.com/1.jpeg",
    "https://user@images.pexels.com/1.jpeg",
    "ftp://images.pexels.com/1.jpeg",
])
def test_only_https_images_pexels_com(url):
    assert photos.is_allowed_image_url(url) is False
    with pytest.raises(photos.PhotoError):
        photos.download(url)


def test_a_redirect_to_another_host_is_refused():
    handler = photos._SameHostRedirects()
    with pytest.raises(photos.PhotoError):
        handler.redirect_request(None, None, 302, "Found", {}, "https://evil.example/x.jpg")
    assert photos.is_allowed_image_url("https://images.pexels.com/photos/1/a.jpeg?w=940") is True


@pytest.mark.parametrize("failure", ["download", "not_an_image"])
def test_credits_come_back_when_the_import_fails(prof, ai_on, pexels, media, monkeypatch, failure):
    batch = give_credits(prof, 3)
    client = client_for(prof)
    _search(client)
    if failure == "download":
        def broken(url):
            raise photos.PhotoError("PHOTO_FAILED", "download")
    else:
        def broken(url):
            return b"<html><script>alert(1)</script></html>"
    monkeypatch.setattr(photos, "download", broken)
    resp = _import(client, 101)
    assert resp.status_code == 502
    assert resp.data == {
        "detail": "La photo n'a pas pu être importée. Aucun crédit n'a été débité. "
                  "Réessayez ou choisissez une autre photo.",
        "code": "PHOTO_FAILED",
    }
    batch.refresh_from_db()
    assert batch.credits_remaining == 3
    assert AIUsage.objects.get().status == AIUsageStatus.REFUNDED


def test_import_needs_credits(prof, ai_on, pexels):
    batch = give_credits(prof, 1)
    client = client_for(prof)
    _search(client)
    batch.credits_remaining = 0
    batch.save()
    resp = _import(client, 101)
    assert resp.status_code == 402 and resp.data["code"] == "INSUFFICIENT_CREDITS"


def test_photo_rate_limits(prof, ai_on, pexels, monkeypatch):
    from apps.ai_assist import views

    monkeypatch.setattr(views, "PHOTO_SEARCH_MAX_PER_HOUR", 1)
    give_credits(prof, 3)
    client = client_for(prof)
    assert _search(client).status_code == 200
    resp = _search(client)
    assert resp.status_code == 429 and resp.data["code"] == "TOO_MANY_REQUESTS"


def test_simulated_photos(prof, simulation, media):
    give_credits(prof, 3)
    client = client_for(prof)
    resp = _search(client, q="église")
    assert resp.status_code == 200 and len(resp.data["photos"]) == 12 and resp.data["has_more"] is True
    photo = resp.data["photos"][0]
    assert photo["photographer"] == "Photographe de démonstration"
    assert "/media/ai-simulation/" in photo["thumb"]
    resp = _import(client, photo["id"])
    assert resp.status_code == 200, resp.data
    assert resp.data["credit"] == "Photo : Photographe de démonstration sur Pexels"
    assert resp.data["balance"] == 2
    assert _search(client, q="église", page=3).data["has_more"] is False
