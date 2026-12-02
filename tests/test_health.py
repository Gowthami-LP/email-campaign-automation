import app.main as main_module


def test_health_returns_service_unavailable_when_database_is_down(
    api_client,
    monkeypatch,
):
    monkeypatch.setattr(
        main_module,
        "check_database_connection",
        lambda: False,
    )

    response = api_client.get("/health")

    assert response.status_code == 503
    assert response.json()["detail"] == "Database unavailable"
