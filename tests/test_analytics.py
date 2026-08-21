"""Analytics + budgets endpoints over the seeded sample statements."""
from __future__ import annotations

from tests.test_api import seed


def test_analytics_shape_and_math(client) -> None:
    seed(client)
    body = client.get("/api/analytics").json()

    assert body["month"] == "2026-07"  # latest month with data
    assert len(body["months"]) == 12
    by_month = {m["month"]: m for m in body["months"]}
    # July ground truth (transfer excluded): spend $12,843.43, income $19,700.
    assert by_month["2026-07"]["spend_cents"] == 1284343
    assert by_month["2026-07"]["income_cents"] == 1970000
    assert by_month["2026-07"]["net_cents"] == 1970000 - 1284343
    assert by_month["2026-06"]["spend_cents"] == 3164977

    # Pace: cumulative and monotonic, ends at the month totals.
    assert body["pace"]["current"][-1] == 1284343
    assert body["pace"]["previous"][-1] == 3164977
    assert all(
        a <= b for a, b in zip(body["pace"]["current"], body["pace"]["current"][1:])
    )

    # Merchants/largest ranges exclude internal transfers.
    merchants = [m["merchant"] for m in body["top_merchants"]]
    assert merchants and not any("PAGO TDC" in m or "PAGO RECIBIDO" in m for m in merchants)
    assert body["largest"][0]["amount_cents"] <= body["largest"][-1]["amount_cents"] <= 0

    assert len(body["weekday_avg"]) == 7
    assert body["avg_monthly_spend_cents"] > 0
    assert body["savings_rate_pct"] is not None


def test_budgets_flow(client) -> None:
    seed(client)
    overview = client.get("/api/budgets").json()
    assert overview["month"] == "2026-07"
    assert overview["days_elapsed"] == overview["days_in_month"] == 31
    assert overview["savings_goal_cents"] is None
    names = [i["category"]["name"] for i in overview["items"]]
    assert "Transferencia interna" not in names and "Ingresos" not in names
    assert "Efectivo" in names

    servicios = next(i for i in overview["items"] if i["category"]["name"] == "Servicios")
    assert servicios["spent_cents"] > 0
    assert servicios["monthly_cents"] is None
    # avg3m for julio = mean of abr/may/jun; fixtures only cover jun -> jun/3.
    assert servicios["avg3m_cents"] > 0

    cat_id = servicios["category"]["id"]
    assert client.put(
        f"/api/budgets/{cat_id}", json={"monthly_cents": 250000}
    ).status_code == 200
    after = client.get("/api/budgets").json()
    servicios_after = next(
        i for i in after["items"] if i["category"]["id"] == cat_id
    )
    assert servicios_after["monthly_cents"] == 250000
    assert after["totals"]["budget_cents"] == 250000
    assert after["totals"]["spent_budgeted_cents"] == servicios_after["spent_cents"]

    # Clearing removes the row.
    client.put(f"/api/budgets/{cat_id}", json={"monthly_cents": None})
    cleared = client.get("/api/budgets").json()
    assert next(
        i for i in cleared["items"] if i["category"]["id"] == cat_id
    )["monthly_cents"] is None

    assert client.put("/api/budgets/99999", json={"monthly_cents": 1}).status_code == 404


def test_savings_goal_roundtrip(client) -> None:
    seed(client)
    assert client.put(
        "/api/settings/savings-goal", json={"monthly_cents": 1000000}
    ).status_code == 200
    assert client.get("/api/budgets").json()["savings_goal_cents"] == 1000000
    client.put("/api/settings/savings-goal", json={"monthly_cents": None})
    assert client.get("/api/budgets").json()["savings_goal_cents"] is None
