"""The internal API the admin service calls: org lookup, disable and enable,
behind X-Internal-Api-Key."""
import uuid

import pytest

from config import get_settings

KEY = "k" * 40


@pytest.fixture()
def internal_key(monkeypatch):
    monkeypatch.setenv("INTERNAL_API_KEY", KEY)
    get_settings.cache_clear()
    yield {"X-Internal-Api-Key": KEY}
    get_settings.cache_clear()


def org_url(org_id, action=""):
    # a full URL: the test client's base URL adds /api/v1 to plain paths
    return f"http://testserver/internal/v1/organizations/{org_id}" + (f"/{action}" if action else "")


def test_get_an_organization(client, internal_key, test_vendor_login):
    resp = client.get(org_url(test_vendor_login["userOrg"]), headers=internal_key)
    assert resp.status_code == 200, resp.text
    assert resp.json() == {
        "orgId": test_vendor_login["userOrg"], "orgName": "Test Vendor Org",
        "orgEmail": "test.vendor.org@example.com", "orgDisabled": False,
    }


def test_unknown_and_malformed_org_ids(client, internal_key):
    assert client.get(org_url(uuid.uuid4()), headers=internal_key).status_code == 404
    assert client.post(org_url(uuid.uuid4(), "disable"), headers=internal_key).status_code == 404
    assert client.get(org_url("not-a-uuid"), headers=internal_key).status_code == 422


@pytest.mark.parametrize("headers", [
    {}, {"X-Internal-Api-Key": "wrong" * 10}, {"X-Internal-Api-Key": KEY[:-1]},
    {"X-Internal-Api-Key": ""},
])
def test_a_missing_or_wrong_key_is_refused(client, internal_key, test_vendor_login, headers):
    org = test_vendor_login["userOrg"]
    assert client.get(org_url(org), headers=headers).status_code == 401
    assert client.post(org_url(org, "disable"), headers=headers).status_code == 401
    # and nothing changed
    assert client.get(org_url(org), headers=internal_key).json()["orgDisabled"] is False


def test_a_user_login_does_not_open_the_internal_api(client, internal_key, test_vendor_login,
                                                     vendor_auth_headers, platform_admin_headers):
    for headers in (vendor_auth_headers, platform_admin_headers):
        assert client.get(org_url(test_vendor_login["userOrg"]), headers=headers).status_code == 401


def test_without_a_configured_key_the_internal_api_is_off(client, monkeypatch, test_vendor_login):
    monkeypatch.delenv("INTERNAL_API_KEY", raising=False)
    get_settings.cache_clear()
    resp = client.get(org_url(test_vendor_login["userOrg"]), headers={"X-Internal-Api-Key": KEY})
    assert resp.status_code == 503
    get_settings.cache_clear()


def test_disable_locks_the_org_out_and_enable_lets_it_back(client, internal_key, test_vendor_login,
                                                          vendor_auth_headers):
    org = test_vendor_login["userOrg"]
    for _ in range(2):   # calling it twice is harmless
        resp = client.post(org_url(org, "disable"), headers=internal_key)
        assert resp.status_code == 200 and resp.json()["orgDisabled"] is True
    me = client.get("/auth/me", headers=vendor_auth_headers)
    assert me.status_code == 401 and me.json()["detail"] == "Organization disabled"

    resp = client.post(org_url(org, "enable"), headers=internal_key)
    assert resp.status_code == 200 and resp.json()["orgDisabled"] is False
    assert client.get("/auth/me", headers=vendor_auth_headers).status_code == 200


def test_a_short_key_is_refused_at_startup(monkeypatch):
    from config import ConfigError, load_settings

    monkeypatch.setenv("INTERNAL_API_KEY", "too-short")
    with pytest.raises(ConfigError, match="INTERNAL_API_KEY"):
        load_settings()


def test_the_internal_api_is_not_under_api_v1(client, internal_key, test_vendor_login):
    # the client adds /api/v1 to this path
    assert client.get(f"/internal/v1/organizations/{test_vendor_login['userOrg']}",
                      headers=internal_key).status_code == 404
