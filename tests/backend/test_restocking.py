"""
Tests for the restocking recommendation and order endpoints.
"""
import pytest

import main


@pytest.fixture(autouse=True)
def reset_restocking_orders():
    """Restocking orders are held in memory, so clear them around each test."""
    main.restocking_orders.clear()
    yield
    main.restocking_orders.clear()


def get_recommendations(client, budget):
    response = client.get(f"/api/restocking/recommendations?budget={budget}")
    assert response.status_code == 200
    return response.json()


class TestRecommendations:
    def test_zero_budget_returns_no_items(self, client):
        data = get_recommendations(client, 0)
        assert data["items"] == []
        assert data["total_cost"] == 0
        assert data["remaining_budget"] == 0

    @pytest.mark.parametrize("budget", [1000, 5000, 20000, 100000])
    def test_total_cost_stays_within_budget(self, client, budget):
        data = get_recommendations(client, budget)
        assert data["total_cost"] <= budget
        assert data["remaining_budget"] == pytest.approx(budget - data["total_cost"])
        assert data["total_cost"] == pytest.approx(sum(i["total_cost"] for i in data["items"]))

    def test_quantity_never_exceeds_shortfall(self, client):
        for item in get_recommendations(client, 100000)["items"]:
            assert 0 < item["quantity"] <= item["shortfall"]

    def test_increasing_trend_ranked_first(self, client):
        trends = [i["trend"] for i in get_recommendations(client, 100000)["items"]]
        non_increasing_seen = False
        for trend in trends:
            if trend != "increasing":
                non_increasing_seen = True
            else:
                assert not non_increasing_seen

    def test_items_without_shortfall_are_excluded(self, client):
        skus = [i["sku"] for i in get_recommendations(client, 100000)["items"]]
        assert "MTR-304" not in skus  # decreasing demand, enough stock
        assert "PSU-501" not in skus  # stock exceeds forecast

    def test_lead_time_comes_from_category(self, client):
        for item in get_recommendations(client, 100000)["items"]:
            expected = main.CATEGORY_LEAD_TIMES.get(item["category"], main.DEFAULT_LEAD_TIME_DAYS)
            assert item["lead_time_days"] == expected

    def test_negative_budget_rejected(self, client):
        assert client.get("/api/restocking/recommendations?budget=-1").status_code == 422


class TestOrders:
    def test_create_order_returns_lead_time_and_delivery(self, client):
        recs = get_recommendations(client, 20000)
        response = client.post("/api/restocking-orders", json={"items": recs["items"], "budget": 20000})
        assert response.status_code == 201
        order = response.json()
        assert order["status"] == "Submitted"
        assert order["order_number"].startswith("RST-")
        assert order["lead_time_days"] == max(i["lead_time_days"] for i in recs["items"])
        assert order["expected_delivery"] > order["order_date"]
        assert order["total_cost"] == pytest.approx(recs["total_cost"])

    def test_empty_order_rejected(self, client):
        response = client.post("/api/restocking-orders", json={"items": [], "budget": 1000})
        assert response.status_code == 400

    def test_over_budget_order_rejected(self, client):
        recs = get_recommendations(client, 20000)
        response = client.post("/api/restocking-orders", json={"items": recs["items"], "budget": 100})
        assert response.status_code == 400

    def test_non_positive_quantity_rejected(self, client):
        item = {"sku": "X-1", "name": "X", "quantity": 0, "unit_cost": 1.0, "lead_time_days": 5}
        response = client.post("/api/restocking-orders", json={"items": [item], "budget": 100})
        assert response.status_code == 422

    def test_submitted_orders_listed_newest_first(self, client):
        item = {"sku": "X-1", "name": "X", "quantity": 1, "unit_cost": 1.0, "lead_time_days": 5}
        first = client.post("/api/restocking-orders", json={"items": [item], "budget": 10}).json()
        second = client.post("/api/restocking-orders", json={"items": [item], "budget": 10}).json()
        listed = client.get("/api/restocking-orders").json()
        assert [o["id"] for o in listed] == [second["id"], first["id"]]

    def test_no_orders_initially(self, client):
        assert client.get("/api/restocking-orders").json() == []
