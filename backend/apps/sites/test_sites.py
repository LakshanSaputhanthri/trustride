import io
import os

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.sites.models import SiteFaq, SiteSettings

pytestmark = pytest.mark.django_db


def png(name="logo.png"):
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "teal").save(buf, "PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


def test_public_site_has_defaults(api, company):
    res = api.get("/api/public/site/", HTTP_X_TENANT="abc")
    assert res.status_code == 200
    assert res.data["template"] == "classic"
    assert res.data["company"]["name"] == company.name
    assert res.data["logo_url"] is None and res.data["faqs"] == []


def test_unknown_company_is_404(api):
    assert api.get("/api/public/site/", HTTP_X_TENANT="nope").status_code == 404


def test_owner_edits_site_and_contact(owner, company, api):
    res = owner.patch(
        "/api/site/",
        {
            "template": "split",
            "brand_color": "#1d4ed8",
            "hero_title_en": "Drive Sri Lanka",
            "hero_title_si": "ශ්‍රී ලංකාව පුරා",
            "whatsapp": "0771234567",
            "company_phone": "0112223344",
            "default_language": "si",
        },
        format="json",
    )
    assert res.status_code == 200, res.data
    assert res.data["whatsapp"] == "+94771234567"
    company.refresh_from_db()
    assert company.phone == "0112223344" and company.default_language == "si"
    public = api.get("/api/public/site/", HTTP_X_TENANT="abc").data
    assert public["template"] == "split" and public["hero_title_si"] == "ශ්‍රී ලංකාව පුරා"


def test_bad_values_rejected(owner):
    res = owner.patch("/api/site/", {"brand_color": "red", "template": "neon"}, format="json")
    assert res.status_code == 400 and {"brand_color", "template"} <= set(res.data)


def test_staff_can_read_but_not_edit(staff):
    assert staff.get("/api/site/").status_code == 200
    assert staff.patch("/api/site/", {"template": "minimal"}, format="json").status_code == 403
    assert staff.post("/api/site/faqs/", {"question_en": "Q", "answer_en": "A"}, format="json").status_code == 403


def test_logo_upload_replace_and_remove(owner, company, django_capture_on_commit_callbacks):
    res = owner.patch("/api/site/", {"logo": png()}, format="multipart")
    assert res.status_code == 200, res.data
    assert res.data["logo_url"].startswith("http://testserver/media/public/")
    first = SiteSettings.for_company(company).logo.path
    assert os.path.exists(first)

    with django_capture_on_commit_callbacks(execute=True):
        owner.patch("/api/site/", {"logo": png("new.png")}, format="multipart")
    assert not os.path.exists(first)  # old file removed
    second = SiteSettings.for_company(company).logo.path

    with django_capture_on_commit_callbacks(execute=True):
        res = owner.patch("/api/site/", {"logo": ""}, format="multipart")
    assert res.data["logo_url"] is None and not os.path.exists(second)


def test_logo_must_be_an_image(owner):
    bad = SimpleUploadedFile("logo.pdf", b"%PDF-1.4", content_type="application/pdf")
    assert owner.patch("/api/site/", {"logo": bad}, format="multipart").status_code == 400


def test_faqs_and_highlights_are_per_company(owner, member_client, other_company, api):
    res = owner.post("/api/site/faqs/", {"question_en": "Is fuel included?", "answer_en": "No.", "sort_order": 2}, format="json")
    assert res.status_code == 201
    owner.post("/api/site/faqs/", {"question_en": "Deposit?", "answer_en": "Yes.", "sort_order": 1}, format="json")
    owner.post("/api/site/highlights/", {"icon": "driver", "title_en": "Experienced drivers"}, format="json")

    public = api.get("/api/public/site/", HTTP_X_TENANT="abc").data
    assert [f["question_en"] for f in public["faqs"]] == ["Deposit?", "Is fuel included?"]
    assert public["highlights"][0]["icon"] == "driver"

    outsider = member_client(other_company, "owner", phone="+94779990000")
    assert outsider.get("/api/site/faqs/", HTTP_X_TENANT="xyz").data == []
    faq = SiteFaq.objects.first()
    assert outsider.delete(f"/api/site/faqs/{faq.pk}/", HTTP_X_TENANT="xyz").status_code == 404
    assert api.get("/api/public/site/", HTTP_X_TENANT="xyz").data["faqs"] == []


def test_overlapping_saves_keep_each_others_changes(company, rf):
    """Two requests that loaded the settings before either saved must not undo each other."""
    from apps.sites.serializers import SiteSettingsSerializer

    SiteSettings.for_company(company)
    first = SiteSettings.objects.get(company=company)
    second = SiteSettings.objects.get(company=company)
    a = SiteSettingsSerializer(first, data={"hero_image": png("hero.png")}, partial=True)
    b = SiteSettingsSerializer(second, data={"logo": png()}, partial=True)
    assert a.is_valid() and b.is_valid()
    a.save()
    b.save()
    fresh = SiteSettings.objects.get(company=company)
    assert fresh.hero_image and fresh.logo
