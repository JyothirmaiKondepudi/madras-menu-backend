"""Per-organization branding (routes/branding.py)."""

import struct
import zlib

import pytest

ROOT = "http://testserver"  # logoUrl is a full path, /api/v1 included


def _png(width=1, height=1) -> bytes:
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    raw = b"".join(b"\x00" + b"\xff\x00\x00" * width for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


@pytest.fixture()
def client_auth_headers(client, test_client_login):
    resp = client.post("/auth/login", json={
        "email": "login.client@example.com",
        "password": "correct-horse-battery-staple",
    })
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _upload(client, headers, data, name="logo.png", content_type="image/png"):
    return client.put(
        "/organizations/me/branding/logo", headers=headers, files={"file": (name, data, content_type)}
    )


def test_new_org_has_defaults(client, vendor_auth_headers):
    resp = client.get("/organizations/me/branding", headers=vendor_auth_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json() == {
        "accentHex": None, "backgroundHex": None, "glow": None, "logoUrl": None, "version": 0,
    }


def test_reading_needs_sign_in(client):
    assert client.get("/organizations/me/branding").status_code == 401


def test_save_and_read_colours(client, vendor_auth_headers):
    resp = client.put("/organizations/me/branding", headers=vendor_auth_headers, json={
        "accentHex": "#FF8800", "backgroundHex": "#0a0b0c", "glow": 40,
    })
    assert resp.status_code == 200, resp.text
    body = client.get("/organizations/me/branding", headers=vendor_auth_headers).json()
    assert body["accentHex"] == "#ff8800"  # stored lower-case
    assert body["backgroundHex"] == "#0a0b0c"
    assert body["glow"] == 40
    assert body["version"] == 1


def test_left_out_is_kept_and_null_clears(client, vendor_auth_headers):
    client.put("/organizations/me/branding", headers=vendor_auth_headers, json={
        "accentHex": "#112233", "backgroundHex": "#445566", "glow": 0,
    })
    resp = client.put("/organizations/me/branding", headers=vendor_auth_headers, json={"accentHex": None})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["accentHex"] is None
    assert body["backgroundHex"] == "#445566"
    assert body["glow"] == 0
    assert body["version"] == 2


@pytest.mark.parametrize("payload", [
    {"accentHex": "ff8800"},
    {"accentHex": "#ff880"},
    {"backgroundHex": "#gggggg"},
    {"backgroundHex": "red"},
    {"glow": -1},
    {"glow": 101},
])
def test_bad_values_are_refused(client, vendor_auth_headers, payload):
    resp = client.put("/organizations/me/branding", headers=vendor_auth_headers, json=payload)
    assert resp.status_code == 422, resp.text


def test_client_can_read_but_not_change(client, vendor_auth_headers, client_auth_headers):
    client.put("/organizations/me/branding", headers=vendor_auth_headers, json={"accentHex": "#123456"})
    # a client sees their caterer's branding
    resp = client.get("/organizations/me/branding", headers=client_auth_headers)
    assert resp.status_code == 200
    assert resp.json()["accentHex"] == "#123456"

    resp = client.put("/organizations/me/branding", headers=client_auth_headers, json={"accentHex": "#000000"})
    assert resp.status_code == 403
    assert _upload(client, client_auth_headers, _png()).status_code == 403
    assert client.delete("/organizations/me/branding/logo", headers=client_auth_headers).status_code == 403


def test_another_org_cannot_change_yours(client, vendor_auth_headers, other_vendor):
    client.put("/organizations/me/branding", headers=vendor_auth_headers, json={"accentHex": "#123456"})
    _upload(client, vendor_auth_headers, _png())

    resp = client.put("/organizations/me/branding", headers=other_vendor, json={"accentHex": "#abcdef"})
    assert resp.status_code == 200
    client.delete("/organizations/me/branding/logo", headers=other_vendor)

    mine = client.get("/organizations/me/branding", headers=vendor_auth_headers).json()
    assert mine["accentHex"] == "#123456"
    assert mine["logoUrl"] is not None
    theirs = client.get("/organizations/me/branding", headers=other_vendor).json()
    assert theirs["accentHex"] == "#abcdef"
    assert theirs["logoUrl"] is None


def test_png_upload_then_fetch(client, vendor_auth_headers, test_vendor_login):
    png = _png(4, 4)
    # the declared name and type don't matter: the bytes do
    resp = _upload(client, vendor_auth_headers, png, name="whatever.bin", content_type="application/octet-stream")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    org_id = test_vendor_login["userOrg"]
    assert body["logoUrl"] == f"/api/v1/organizations/{org_id}/logo?v={body['version']}"

    # public: no Authorization header
    logo = client.get(ROOT + body["logoUrl"])
    assert logo.status_code == 200
    assert logo.content == png
    assert logo.headers["content-type"] == "image/png"
    assert logo.headers["x-content-type-options"] == "nosniff"
    assert logo.headers["cache-control"] == "public, max-age=31536000, immutable"


@pytest.mark.parametrize("data, expected", [
    (b"\xff\xd8\xff\xe0" + b"\x00" * 100, "image/jpeg"),
    (b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 100, "image/webp"),
])
def test_jpeg_and_webp_are_accepted(client, vendor_auth_headers, data, expected):
    resp = _upload(client, vendor_auth_headers, data)
    assert resp.status_code == 200, resp.text
    logo = client.get(ROOT + resp.json()["logoUrl"])
    assert logo.headers["content-type"] == expected


@pytest.mark.parametrize("data", [
    b"just some text, not an image",
    b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
    b"GIF89a" + b"\x00" * 20,
    b"",
])
def test_non_images_are_refused(client, vendor_auth_headers, data):
    resp = _upload(client, vendor_auth_headers, data, name="logo.png", content_type="image/png")
    assert resp.status_code == 422, resp.text
    assert client.get("/organizations/me/branding", headers=vendor_auth_headers).json()["logoUrl"] is None


def test_over_500_kb_is_refused(client, vendor_auth_headers):
    big = _png() + b"\x00" * (500 * 1024)
    assert _upload(client, vendor_auth_headers, big).status_code == 422
    # exactly 500 KB is fine
    exact = _png()
    exact += b"\x00" * (500 * 1024 - len(exact))
    assert _upload(client, vendor_auth_headers, exact).status_code == 200


def test_delete_logo(client, vendor_auth_headers, test_vendor_login):
    _upload(client, vendor_auth_headers, _png())
    resp = client.delete("/organizations/me/branding/logo", headers=vendor_auth_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["logoUrl"] is None
    logo = client.get(f"/organizations/{test_vendor_login['userOrg']}/logo")
    assert logo.status_code == 404


def test_logo_404_without_one(client, test_vendor_login):
    assert client.get(f"/organizations/{test_vendor_login['userOrg']}/logo").status_code == 404


def test_version_increases_on_every_change(client, vendor_auth_headers):
    versions = [
        client.put("/organizations/me/branding", headers=vendor_auth_headers, json={"glow": 10}).json()["version"],
        _upload(client, vendor_auth_headers, _png()).json()["version"],
        _upload(client, vendor_auth_headers, _png(2, 2)).json()["version"],
        client.delete("/organizations/me/branding/logo", headers=vendor_auth_headers).json()["version"],
        client.put("/organizations/me/branding", headers=vendor_auth_headers, json={}).json()["version"],
    ]
    assert versions == [1, 2, 3, 4, 5]
    assert client.get("/organizations/me/branding", headers=vendor_auth_headers).json()["version"] == 5


def test_new_logo_gets_a_new_url(client, vendor_auth_headers):
    first = _upload(client, vendor_auth_headers, _png()).json()["logoUrl"]
    second_png = _png(3, 3)
    second = _upload(client, vendor_auth_headers, second_png).json()["logoUrl"]
    assert first != second
    assert client.get(ROOT + second).content == second_png
