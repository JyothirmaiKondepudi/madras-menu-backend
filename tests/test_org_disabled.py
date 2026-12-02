"""A disabled organization (org_disabled) locks out everyone in it: no new
logins, and logins already handed out stop working on the next request.
Only a platform admin (org:disable) can turn it on or off."""
from sqlalchemy import text

PASSWORD = "correct-horse-battery-staple"


def _set_disabled(engine, org_id, disabled):
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE organizations SET org_disabled = :d WHERE org_id = :org"),
            {"d": disabled, "org": org_id},
        )


def _login(client, email):
    return client.post("/auth/login", json={"email": email, "password": PASSWORD})


def test_a_disabled_org_cannot_log_in(client, engine, test_vendor_login):
    _set_disabled(engine, test_vendor_login["userOrg"], True)
    resp = _login(client, test_vendor_login["userEmail"])
    # the same answer as a wrong password, like a disabled user
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid email or password"


def test_a_login_already_handed_out_stops_working(client, engine, test_vendor_login, vendor_auth_headers):
    assert client.get("/projects", headers=vendor_auth_headers).status_code == 200
    _set_disabled(engine, test_vendor_login["userOrg"], True)
    for path in ("/projects", "/auth/me", "/menu-items"):
        resp = client.get(path, headers=vendor_auth_headers)
        assert resp.status_code == 401, path
        assert resp.json()["detail"] == "Organization disabled"


def test_clients_of_a_disabled_org_are_locked_out_too(client, engine, test_vendor_login, test_client_login):
    resp = _login(client, "login.client@example.com")
    assert resp.status_code == 200, resp.text
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}
    _set_disabled(engine, test_vendor_login["userOrg"], True)
    assert _login(client, "login.client@example.com").status_code == 401
    assert client.get("/auth/me", headers=headers).status_code == 401


def test_re_enabling_lets_them_back_in(client, engine, test_vendor_login, vendor_auth_headers):
    _set_disabled(engine, test_vendor_login["userOrg"], True)
    assert client.get("/projects", headers=vendor_auth_headers).status_code == 401
    _set_disabled(engine, test_vendor_login["userOrg"], False)
    assert client.get("/projects", headers=vendor_auth_headers).status_code == 200
    assert _login(client, test_vendor_login["userEmail"]).status_code == 200


def test_other_orgs_are_not_affected(client, engine, test_vendor_login, other_vendor, vendor_auth_headers):
    _set_disabled(engine, test_vendor_login["userOrg"], True)
    assert client.get("/projects", headers=vendor_auth_headers).status_code == 401
    assert client.get("/projects", headers=other_vendor).status_code == 200


def test_a_vendor_cannot_disable_or_enable_their_org(client, vendor_auth_headers, test_vendor_login):
    org = test_vendor_login["userOrg"]
    for value in (True, False):
        resp = client.patch(f"/organizations/{org}", json={"orgDisabled": value}, headers=vendor_auth_headers)
        assert resp.status_code == 403, resp.text
        assert "org:disable" in resp.json()["detail"]
    # and the refused request changed nothing
    assert client.get("/projects", headers=vendor_auth_headers).status_code == 200


def test_a_platform_admin_can_disable_and_enable_an_org(client, platform_admin_headers, test_vendor_login, vendor_auth_headers):
    org = test_vendor_login["userOrg"]
    resp = client.patch(f"/organizations/{org}", json={"orgDisabled": True}, headers=platform_admin_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["orgDisabled"] is True
    assert client.get("/projects", headers=vendor_auth_headers).status_code == 401

    resp = client.patch(f"/organizations/{org}", json={"orgDisabled": False}, headers=platform_admin_headers)
    assert resp.status_code == 200, resp.text
    assert client.get("/projects", headers=vendor_auth_headers).status_code == 200


def test_org_disable_is_a_platform_admin_permission_only():
    from auth.permissions import PERMISSIONS, ROLE_PERMISSIONS

    assert "org:disable" in {name for name, _ in PERMISSIONS}
    assert "org:disable" in ROLE_PERMISSIONS["platform_admin"]
    assert "org:disable" not in ROLE_PERMISSIONS["vendor"]
