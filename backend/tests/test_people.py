from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from threading import Barrier

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections
from django.test import override_settings
from kernel.files.models import FileAsset
from kernel.i18n.calendars import convert_date
from kernel.i18n.numbers import Money, nepali_digits, number_to_words
from kernel.people.ids import next_identifier, seed_person_format
from kernel.people.models import District, Province
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from test_kernel import add_member, authenticate, tenant_client

MEMORY_STORAGE = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "downloads": {
        "BACKEND": "django.core.files.storage.InMemoryStorage",
        "OPTIONS": {"base_url": "https://files.test/"},
    },
}


def test_bs_roundtrips_cover_2070_through_2090() -> None:
    first = convert_date("2070-01-01", "BS")
    end = convert_date("2091-01-01", "BS")
    assert first.ad == date(2013, 4, 14)
    for offset in range((end.ad - first.ad).days):
        day = first.ad + timedelta(days=offset)
        converted = convert_date(day.isoformat(), "AD")
        assert convert_date(converted.bs, "BS").ad == day


@pytest.mark.parametrize(
    ("value", "source"),
    [("2023-02-29", "AD"), ("2090-13-01", "BS"), ("2070-01-33", "BS"), ("2020-1-01", "AD")],
)
def test_invalid_calendar_dates(
    value: str,
    source: str,
) -> None:
    from typing import cast

    from django.core.exceptions import ValidationError
    from kernel.i18n.calendars import Calendar

    with pytest.raises(ValidationError):
        convert_date(value, cast(Calendar, source))


def test_npr_format_and_number_words() -> None:
    assert (Money(12345679) - Money(1)).format() == "NPR 1,23,456.78"
    assert Money(-105).format(nepali=True) == "रु -१.०५"
    assert number_to_words(102505) == "one lakh two thousand five hundred five"
    assert number_to_words(99, nepali=True) == "उनान्सय"
    assert nepali_digits("PER-2026-001") == "PER-२०२६-००१"


@pytest.mark.django_db
def test_people_contacts_duplicates_and_tenant_isolation() -> None:
    school = Tenant.objects.create(slug="people", name="School")
    add_member(school, "people@example.test", role="owner")
    client = tenant_client(school)
    authenticate(client, "people@example.test")
    payload = {"first_name": "Asha", "last_name": "Shah", "dob": "2012-02-29"}
    response = client.post("/api/v1/people/", payload, format="json")
    assert response.status_code == 201, response.content
    person_id = response.json()["id"]
    contact = client.post(
        f"/api/v1/people/{person_id}/contacts/", {"phone": "+9779800112233"}, format="json"
    )
    assert contact.status_code == 201
    response = client.post(
        "/api/v1/people/duplicates/",
        {
            **payload,
            "first_name": "Aas ha".replace(" ", ""),
            "phone": "९८००११२२३३",
        },
        format="json",
    )
    assert response.status_code == 200
    assert [person["id"] for person in response.json()] == [person_id]
    assert client.get("/api/v1/people/?q=Asha").json()["count"] == 1
    response = client.post(
        "/api/v1/utils/date-convert/",
        {
            "date": "2070-01-01",
            "source": "BS",
        },
        format="json",
    )
    assert response.json() == {"ad": "2013-04-14", "bs": "2070-01-01", "preferred_calendar": "BS"}
    other = Tenant.objects.create(slug="other-people", name="Other")
    add_member(other, "other-people@example.test", role="owner")
    other_client = tenant_client(other)
    authenticate(other_client, "other-people@example.test")
    assert other_client.get(f"/api/v1/people/{person_id}/").status_code == 404
    assert other_client.get("/api/v1/people/").json()["count"] == 0
    assert Province.objects.count() == 7
    assert District.objects.count() == 77


@pytest.mark.django_db
@override_settings(STORAGES=MEMORY_STORAGE, FILE_FAKE_SCANNER_ENABLED=True)
def test_upload_is_tenant_scoped_and_records_mime_and_checksum() -> None:
    school = Tenant.objects.create(slug="files", name="Files")
    add_member(school, "files@example.test", role="owner")
    client = tenant_client(school)
    authenticate(client, "files@example.test")
    upload = client.post(
        "/api/v1/files/",
        {
            "file": SimpleUploadedFile("example.pdf", b"%PDF-demo", content_type="text/plain"),
        },
        format="multipart",
    )
    assert upload.status_code == 201, upload.content
    body = upload.json()
    assert body["mime"] == "application/pdf"
    assert len(body["checksum"]) == 64
    assert body["scan_status"] == FileAsset.ScanStatus.CLEAN
    download = f"/api/v1/files/{body['id']}/download/"
    assert client.get(download).json()["url"].startswith("https://files.test/tenants/")
    other = Tenant.objects.create(slug="file-other", name="Other")
    add_member(other, "file-other@example.test", role="owner")
    outsider = tenant_client(other)
    authenticate(outsider, "file-other@example.test")
    assert outsider.get(download).status_code == 404


@pytest.mark.django_db(transaction=True)
def test_identifier_allocation_serializes_concurrent_creation() -> None:
    school = Tenant.objects.create(slug="ids", name="Identifiers")
    with tenant_scope(school.pk):
        seed_person_format()
    barrier = Barrier(4)

    def allocate(index: int) -> str:
        try:
            barrier.wait(timeout=10)
            with tenant_scope(school.pk):
                return next_identifier("person", year=2026)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=4) as executor:
        identifiers = list(executor.map(allocate, range(4)))
    assert sorted(identifiers) == [f"PER-2026-{number:04d}" for number in range(1, 5)]
