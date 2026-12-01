import csv
import io

from fastapi.testclient import TestClient

from app.config import Settings
from app.evals import run
from app.main import create_app
from tests.conftest import sample


def upload(client, *names):
    files = [("files", (n, c, "application/pdf")) for n, c in (sample(x) for x in names)]
    r = client.post("/documents", files=files)
    assert r.status_code == 201, r.text
    return r.json()


def test_upload_list_and_detail(client):
    docs = upload(client, "01", "03")
    assert [d["status"] for d in docs] == ["approved", "needs_review"]
    assert docs[1]["errors"] == 1

    queue = client.get("/documents", params={"status": "needs_review"}).json()
    assert [d["id"] for d in queue] == [docs[1]["id"]]

    detail = client.get(f"/documents/{docs[1]['id']}").json()
    assert "Total Due" in detail["text"]
    assert "file_path" not in detail
    assert client.get(f"/documents/{docs[1]['id']}/file").headers["content-type"] == (
        "application/pdf"
    )


def test_review_flow_over_http(client):
    (doc,) = upload(client, "04")
    fields = client.get(f"/documents/{doc['id']}").json()["fields"]
    fields["invoice_number"] = "OOS-1187"

    r = client.put(f"/documents/{doc['id']}/fields", json=fields, headers={"X-Reviewer": "amina"})
    assert r.status_code == 200
    r = client.post(f"/documents/{doc['id']}/approve", json={}, headers={"X-Reviewer": "amina"})
    assert r.json()["status"] == "approved"
    assert client.post(f"/documents/{doc['id']}/approve", json={}).status_code == 409

    rows = list(csv.DictReader(io.StringIO(client.get("/exports.csv").text)))
    assert rows[0]["invoice_number"] == "OOS-1187"
    assert rows[0]["approved_by"] == "amina"

    stats = client.get("/stats").json()
    assert stats["corrected_by_people"] == 1


def test_approve_with_errors_is_409_without_a_reason(client):
    (doc,) = upload(client, "03")
    assert client.post(f"/documents/{doc['id']}/approve", json={}).status_code == 409
    r = client.post(f"/documents/{doc['id']}/approve", json={"override_reason": "fee agreed"})
    assert r.status_code == 200


def test_reject_needs_a_reason(client):
    (doc,) = upload(client, "05")
    assert client.post(f"/documents/{doc['id']}/reject", json={"reason": ""}).status_code == 422
    assert (
        client.post(f"/documents/{doc['id']}/reject", json={"reason": "ask for reissue"}).json()[
            "status"
        ]
        == "rejected"
    )


def test_duplicate_upload_is_marked(client):
    upload(client, "01")
    (again,) = upload(client, "01")
    assert again["duplicate_upload"] is True


def test_api_token(settings, pipeline):
    settings.api_token = "s3cret"
    c = TestClient(create_app(settings, pipeline))
    assert c.get("/documents").status_code == 401
    assert c.get("/documents", headers={"X-API-Token": "s3cret"}).status_code == 200
    assert c.get("/health").status_code == 200


def test_unknown_document_is_404(client):
    assert client.get("/documents/doc_nope").status_code == 404


def test_eval_harness_catches_every_bad_invoice(tmp_path):
    report = run(Settings(database_path=str(tmp_path / "x.db"), llm_provider="fake"))
    assert report["cases"] == 5
    assert report["bad_invoices_caught"] == report["bad_invoices_total"] == 3
    assert report["routing_correct"] == 5


def test_demo_samples_endpoint(settings, pipeline):
    from tests.conftest import SAMPLES

    settings.samples_dir = str(SAMPLES)
    c = TestClient(create_app(settings, pipeline))
    docs = c.post("/demo/samples").json()
    assert [d["status"] for d in docs] == [
        "approved",
        "approved",
        "needs_review",
        "needs_review",
        "needs_review",
    ]
    assert all(d["duplicate_upload"] for d in c.post("/demo/samples").json())
