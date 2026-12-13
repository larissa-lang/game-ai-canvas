def test_sse_replays_after_last_event_id(client, completed_run_id):
    response = client.get(
        f"/api/runs/{completed_run_id}/events",
        headers={"Last-Event-ID": "1"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    text = response.text
    assert "event: run_finished" in text
    assert "id: 2" in text or "id: 3" in text


def test_sse_supports_last_event_id_query(client, completed_run_id):
    response = client.get(
        f"/api/runs/{completed_run_id}/events",
        params={"lastEventId": "1"},
    )
    assert response.status_code == 200
    text = response.text
    assert "event: run_finished" in text
    assert "id: 1\r\n" not in text


def test_sse_unknown_run(client):
    response = client.get("/api/runs/missing/events")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "E_RUN_NOT_FOUND"
