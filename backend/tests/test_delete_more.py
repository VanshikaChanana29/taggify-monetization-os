"""Deleting content owners, shows, teams and FX rates added by mistake; history must stay."""

from datetime import timedelta

from tests.test_channels_people import channel, employee, founder, post, slot_id, team  # noqa: F401
from tests.test_deals import TODAY, deal_body, owner
from tests.test_finance import LAST, MONTH, upload


def make_show(c, owner_id, **overrides):
    r = c.post("/api/deals", json=deal_body(owner_id, **overrides))
    assert r.status_code == 201, r.text
    return r.json()


def actions(c) -> set[str]:
    return {x["action"] for x in c.get("/api/audit-logs").json()["items"]}


# ---- Content owners -------------------------------------------------------------------------


def test_unused_owner_is_deleted(founder):  # noqa: F811
    oid = owner(founder, "Added by mistake")
    assert founder.delete(f"/api/content-owners/{oid}").status_code == 204
    assert all(o["id"] != oid for o in founder.get("/api/content-owners").json())
    assert "owner.deleted" in actions(founder)


def test_owner_with_deals_stays(founder):  # noqa: F811
    oid = owner(founder)
    make_show(founder, oid)
    r = founder.delete(f"/api/content-owners/{oid}")
    assert r.status_code == 409 and "1 deal(s) with 1 show(s)" in r.json()["detail"]


def test_owner_with_an_empty_parent_deal_stays(founder):  # noqa: F811
    oid = owner(founder)
    r = founder.post(
        "/api/parent-deals",
        json={
            "owner_id": oid,
            "name": "Empty package",
            "deal_type": "fixed_fee",
            "amount": "100000",
            "currency": "INR",
            "term_start": str(TODAY - timedelta(days=1)),
            "term_end": str(TODAY + timedelta(days=365)),
        },
    )
    assert r.status_code == 201, r.text
    assert founder.delete(f"/api/content-owners/{oid}").status_code == 409


# ---- Shows ----------------------------------------------------------------------------------


def test_unused_show_is_deleted_with_its_episodes(founder):  # noqa: F811
    d = make_show(founder, owner(founder))
    r = founder.post(
        f"/api/deals/{d['id']}/episodes", json={"episode_number": 101, "title": "Pilot"}
    )
    assert r.status_code == 201, r.text

    assert founder.delete(f"/api/deals/{d['id']}").status_code == 204
    assert founder.get(f"/api/deals/{d['id']}").status_code == 404
    assert "deal.deleted" in actions(founder)
    # The parent deal is left empty and can now be deleted too.
    assert founder.delete(f"/api/parent-deals/{d['parent_id']}").status_code == 204


def test_show_whose_slot_had_a_channel_stays(founder):  # noqa: F811
    d = make_show(founder, owner(founder))
    ch = channel(founder)
    url = f"/api/deals/{d['id']}/slots/{slot_id(d, 'YT-01')}"
    assert post(founder, f"{url}/assign", channel_id=ch).status_code == 200
    assert post(founder, f"{url}/unassign").status_code == 200

    r = founder.delete(f"/api/deals/{d['id']}")
    assert r.status_code == 409 and "1 channel assignment" in r.json()["detail"]


def test_show_with_expenses_stays(founder):  # noqa: F811
    d = make_show(founder, owner(founder))
    r = founder.post(
        f"/api/deals/{d['id']}/expenses",
        json={"spent_on": str(TODAY), "amount": "100", "description": "Editing"},
    )
    assert r.status_code == 201, r.text
    r = founder.delete(f"/api/deals/{d['id']}")
    assert r.status_code == 409 and "1 expense" in r.json()["detail"]


def test_show_delete_is_per_company(make_founder, login, founder):  # noqa: F811
    d = make_show(founder, owner(founder))
    make_founder("s@sociodoor.in", org_slug="sociodoor")
    assert login("s@sociodoor.in").delete(f"/api/deals/{d['id']}").status_code == 404


# ---- Teams ----------------------------------------------------------------------------------


def test_empty_team_is_deleted(founder):  # noqa: F811
    t = team(founder, "Created by mistake")
    assert founder.delete(f"/api/teams/{t}").status_code == 204
    assert founder.get(f"/api/teams/{t}").status_code == 404
    assert "team.deleted" in actions(founder)


def test_team_with_member_history_stays(founder):  # noqa: F811
    t = team(founder, "Comedy")
    employee(founder, "Ananya", team_id=t)
    r = founder.delete(f"/api/teams/{t}")
    assert r.status_code == 409 and "1 membership(s)" in r.json()["detail"]


# ---- FX rates -------------------------------------------------------------------------------


def fx(c, currency="USD", rate="84"):
    r = c.put("/api/fx-rates", json={"month": MONTH, "currency": currency, "rate": rate})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_fx_rate_set_by_mistake_is_deleted(founder):  # noqa: F811
    rid = fx(founder, "AED", "23")
    assert founder.delete(f"/api/fx-rates/{rid}").status_code == 204
    assert all(r["id"] != rid for r in founder.get("/api/fx-rates").json())
    assert "fx.deleted" in actions(founder)


def test_fx_rate_that_prices_revenue_stays(founder):  # noqa: F811
    channel(founder, "Earning", external_id="UCEARN")
    r = upload(founder, f"date,channel_id,gross_revenue,currency\n{LAST},UCEARN,10,USD")
    assert r.status_code == 201, r.text
    rid = fx(founder)
    r = founder.delete(f"/api/fx-rates/{rid}")
    assert r.status_code == 409 and "Use Change" in r.json()["detail"]
