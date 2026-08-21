from __future__ import annotations

from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"


def seed(client) -> None:
    for name in (
        "santander_2026_06.pdf",
        "santander_2026_07.pdf",
        "amex_2026_06.pdf",
        "amex_2026_07.pdf",
    ):
        with open(FIXTURES / name, "rb") as f:
            response = client.post(
                "/api/import", files={"file": (name, f, "application/pdf")}
            )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "imported", response.text


def test_import_and_summary_flow(client) -> None:
    seed(client)

    summary = client.get("/api/summary", params={"month": "2026-06"}).json()
    assert summary["month"] == "2026-06"
    # June spend: Santander 25,123.23 - 8,000 transfer + AMEX June-dated charges
    # 10,408.82 + July-statement June-dated charges 4,117.72 = 31,649.77.
    assert summary["total_spend_cents"] == 3164977
    assert summary["total_income_cents"] == 1850000 + 235000
    assert len(summary["daily_spend"]) == 30
    assert sum(d["spend_cents"] for d in summary["daily_spend"]) == 3164977
    assert 1 <= len(summary["top_categories"]) <= 5
    top_names = [c["name"] for c in summary["top_categories"]]
    assert "Transferencia interna" not in top_names
    assert "Ingresos" not in top_names
    assert len(summary["recent"]) == 20
    assert summary["uncategorized_count"] > 0


def test_summary_defaults_to_latest_data_month(client) -> None:
    seed(client)
    summary = client.get("/api/summary").json()
    # "Today" (Aug 2026) has no rows, so the dashboard shows July.
    assert summary["month"] == "2026-07"
    assert summary["total_spend_cents"] > 0


def test_import_duplicate_is_noop(client) -> None:
    seed(client)
    before = client.get("/api/transactions", params={"limit": 1}).json()["total"]
    with open(FIXTURES / "amex_2026_06.pdf", "rb") as f:
        response = client.post(
            "/api/import", files={"file": ("otra_vez.pdf", f, "application/pdf")}
        )
    assert response.json()["status"] == "duplicate"
    after = client.get("/api/transactions", params={"limit": 1}).json()["total"]
    assert after == before


def test_import_rejects_non_pdf(client) -> None:
    response = client.post(
        "/api/import", files={"file": ("nota.txt", b"hola", "text/plain")}
    )
    assert response.status_code == 422
    response = client.post(
        "/api/import", files={"file": ("falso.pdf", b"no soy pdf", "application/pdf")}
    )
    assert response.status_code == 422


def test_transactions_filters(client) -> None:
    seed(client)
    all_txns = client.get("/api/transactions", params={"limit": 500}).json()
    assert all_txns["total"] == 83

    oxxo = client.get("/api/transactions", params={"q": "oxxo"}).json()
    assert oxxo["total"] == 4  # 2x Santander OXXO, OXXO GAS, AMEX OXXO PLAZA
    assert all("OXXO" in t["description_clean"] for t in oxxo["items"])

    amex_account = next(
        a for a in client.get("/api/accounts").json() if a["bank"] == "amex"
    )
    amex_only = client.get(
        "/api/transactions", params={"account_id": amex_account["id"], "limit": 500}
    ).json()
    assert amex_only["total"] == 43  # 30 + 13

    june = client.get(
        "/api/transactions",
        params={"date_from": "2026-06-01", "date_to": "2026-06-30", "limit": 500},
    ).json()
    assert all("2026-06-01" <= t["date"] <= "2026-06-30" for t in june["items"])

    paged = client.get("/api/transactions", params={"limit": 10, "offset": 80}).json()
    assert len(paged["items"]) == 3


def test_patch_category_and_rule_from_transaction(client) -> None:
    seed(client)
    uncategorized = client.get("/api/transactions", params={"q": "RETIRO CAJERO"}).json()
    txn = uncategorized["items"][0]
    assert txn["category"]["name"] == "Sin categoría"

    categories = client.get("/api/categories").json()
    comisiones = next(c for c in categories if c["name"] == "Comisiones bancarias")

    patched = client.patch(
        f"/api/transactions/{txn['id']}", json={"category_id": comisiones["id"]}
    ).json()
    assert patched["category"]["name"] == "Comisiones bancarias"

    # Rule-from-merchant over the SPEI rent transfer.
    rent = client.get("/api/transactions", params={"q": "RENTA DEPTO"}).json()["items"][0]
    assert rent["category"]["name"] == "Sin categoría"
    servicios = next(c for c in categories if c["name"] == "Servicios")
    created = client.post(
        "/api/rules/from-transaction",
        json={
            "transaction_id": rent["id"],
            "category_id": servicios["id"],
            "pattern": "SPEI ENVIADO BANORTE JUAN PEREZ",
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["applied_to"] >= 1

    rent_after = client.get("/api/transactions", params={"q": "RENTA DEPTO"}).json()["items"][0]
    assert rent_after["category"]["name"] == "Servicios"


def test_rules_crud(client) -> None:
    seed(client)
    categories = client.get("/api/categories").json()
    viajes = next(c for c in categories if c["name"] == "Viajes")

    created = client.post(
        "/api/rules",
        json={"pattern": "DESPEGAR", "category_id": viajes["id"], "priority": 65},
    )
    assert created.status_code == 201
    rule_id = created.json()["id"]

    bad = client.post(
        "/api/rules",
        json={"pattern": "[unclosed", "category_id": viajes["id"], "match_kind": "regex"},
    )
    assert bad.status_code == 422

    updated = client.put(
        f"/api/rules/{rule_id}",
        json={"pattern": "DESPEGAR COM", "category_id": viajes["id"], "priority": 60},
    )
    assert updated.status_code == 200
    assert updated.json()["pattern"] == "DESPEGAR COM"

    deleted = client.delete(f"/api/rules/{rule_id}")
    assert deleted.status_code == 204
    assert all(r["id"] != rule_id for r in client.get("/api/rules").json())


def test_statements_and_gaps(client) -> None:
    seed(client)
    body = client.get("/api/statements").json()
    assert len(body["statements"]) == 4
    # Consecutive June+July coverage for both accounts -> no gaps.
    assert body["gaps"] == []


def test_gap_detection_when_month_missing(client) -> None:
    # Only June and... a fabricated September gap needs a non-contiguous pair;
    # importing June and July leaves no hole, so check the machinery directly.
    from api.queries import statements_and_gaps
    from api.db import open_db
    import os

    seed(client)
    con = open_db(os.environ["GASTOS_DB"])
    try:
        con.execute(
            "UPDATE statements SET period_start='2026-09-01', period_end='2026-09-30'"
            " WHERE period_start='2026-07-01'"
        )
        con.commit()
        gaps = statements_and_gaps(con)["gaps"]
    finally:
        con.close()
    assert any(g["month"] == "2026-08" and g["label"] == "falta agosto 2026" for g in gaps)


def test_sync_status_shape(client) -> None:
    seed(client)
    body = client.get("/api/sync/status").json()
    assert body["email"]["configured"] is False
    assert body["email"]["cursors"] == []
    assert "data_version" in body
    assert body["uncategorized_count"] >= 1

    version_before = body["data_version"]
    txn = client.get("/api/transactions", params={"limit": 1}).json()["items"][0]
    other_category = client.get("/api/categories").json()[0]
    client.patch(f"/api/transactions/{txn['id']}", json={"category_id": other_category["id"]})
    version_after = client.get("/api/sync/status").json()["data_version"]
    assert version_after != version_before
