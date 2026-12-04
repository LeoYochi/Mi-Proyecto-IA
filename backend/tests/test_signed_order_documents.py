from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.actions import JavaScript
from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app import database, main
from app.audit_session import AuditedSession
from app.models import Audit, WorkOrder, WorkOrderDocument, WorkOrderSignedDocument
from conftest import signin
from test_order_documents import complete
from test_work_order_resolutions import assigned_order
from test_work_orders import reception


def scanned_pdf(*, action=None, pages=1):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)
    writer.add_metadata({'/Title': 'Escaneo ficticio para prueba'})
    if action == 'js':
        writer.add_open_action(JavaScript('void(0)'))
    elif action == 'attachment':
        writer.add_attachment('prueba.txt', b'sintetico')
    elif action == 'encrypted':
        writer.encrypt('ejemplo-ficticio')
    stream = BytesIO()
    writer.write(stream)
    return stream.getvalue()


def upload(client, path, headers, content, *, confirmed='true', name='escaneo.pdf', mime='application/pdf'):
    return client.post(path, headers=headers, data={'confirmed': confirmed}, files={'file': (name, content, mime)})


@pytest.fixture
def issued_order(client, reception):
    path, order = assigned_order(client, reception)
    complete(client, path, [])
    admin = signin(client)
    original = client.post(path + '/document', headers=admin)
    assert original.status_code == 200, original.text
    return path, order, admin, original.json()


def test_archives_and_reads_both_documents_privately(client, reception, issued_order):
    path, order, admin, original = issued_order
    endpoint = path + '/document/signed'
    original_content = client.get(path + '/document', headers=reception).content
    assert client.get(path, headers=reception).json()['document_status'] == 'pending_signed'
    assert client.get(endpoint, headers=reception).status_code == 404
    payload = scanned_pdf()
    result = upload(client, endpoint, reception, payload, name='../escaneo.pdf')
    assert result.status_code == 201, result.text
    archived = result.json()
    assert archived['original_filename'] == 'escaneo.pdf'
    assert archived['original_document_id'] == original['id']
    assert archived['original_version'] == original['version']
    assert archived['order_id'] == order['id']
    assert archived['uploaded_by_id'] == 4
    assert archived['uploaded_by_name'] == 'Operador 4'
    assert archived['size_bytes'] == len(payload)
    assert archived['sha256'] == sha256(payload).hexdigest()
    assert upload(client, endpoint, admin, scanned_pdf(pages=2)).status_code == 409
    assert client.delete(endpoint, headers=admin).status_code == 405

    for headers, expected in (({}, 401), (signin(client, 3, 'dos'), 404), (signin(client, 5), 403), (signin(client, 2), 403)):
        assert client.get(endpoint, headers=headers).status_code == expected
        assert upload(client, endpoint, headers, payload).status_code == expected

    with TestClient(main.create_api(main.settings)) as restarted:
        result = restarted.get(endpoint, headers=admin)
        assert result.content == payload
        assert result.headers['content-type'] == 'application/pdf'
        assert result.headers['cache-control'] == 'no-store'
        assert result.headers['content-disposition'] == 'inline; filename="orden-trabajo-000001-firmada.pdf"'
        assert restarted.get(endpoint + '?download=true', headers=reception).headers['content-disposition'].startswith('attachment;')
        assert restarted.get(path + '/document', headers=reception).content == original_content
        detail = restarted.get(path, headers=admin).json()
        assert detail['status'] == 'completada'
        assert detail['document_status'] == 'archived'
        assert detail['signed_document'] == archived
        assert restarted.get('/api/orders', headers=reception).json()['items'][0]['document_status'] == 'archived'
    with database.SessionLocal() as db:
        assert db.get(WorkOrderDocument, original['id']).pdf == original_content
        assert db.get(WorkOrderSignedDocument, archived['id']).pdf == payload
        event = db.scalar(select(Audit).where(Audit.action == 'order.document.signed.archived'))
        assert (event.actor_id, event.workshop_id, event.target) == (4, 1, str(order['id']))


def test_archive_checks_status_and_original(client, reception):
    path, order = assigned_order(client, reception)
    endpoint = path + '/document/signed'
    payload = scanned_pdf()
    assert upload(client, endpoint, reception, payload).status_code == 409
    with database.SessionLocal.begin() as db:
        db.get(WorkOrder, order['id']).status = 'cancelada'
    assert upload(client, endpoint, reception, payload).status_code == 409
    with database.SessionLocal.begin() as db:
        db.get(WorkOrder, order['id']).status = 'activa'
    complete(client, path, [])
    result = upload(client, endpoint, reception, payload)
    assert result.status_code == 409 and 'original' in result.json()['detail']
    assert client.get(path, headers=reception).json()['document_status'] == 'pending_original'
    assert client.post(path + '/document', headers=signin(client)).status_code == 200
    assert upload(client, endpoint, reception, payload, confirmed='false').status_code == 422


def test_rejects_invalid_active_encrypted_and_oversized_pdfs(client, reception, issued_order, monkeypatch):
    path, _, _, _ = issued_order
    endpoint = path + '/document/signed'
    for invalid in (b'', b'fake', b'%PDF-1.7\n%%EOF', scanned_pdf()[:-10], scanned_pdf(pages=0),
                    scanned_pdf(action='js'), scanned_pdf(action='attachment'), scanned_pdf(action='encrypted')):
        result = upload(client, endpoint, reception, invalid)
        assert result.status_code == 422, result.text
    assert upload(client, endpoint, reception, scanned_pdf(), name='scan.jpg').status_code == 422
    limit = 100
    monkeypatch.setattr(main.settings, 'signed_pdf_max_bytes', limit)
    assert upload(client, endpoint, reception, scanned_pdf()).status_code == 413
    assert upload(client, endpoint, reception, b'x' * (limit + 300_000)).status_code == 413
    assert client.get(endpoint, headers=reception).status_code == 404


def test_concurrency_allows_a_single_archive(client, reception, issued_order, tmp_path, monkeypatch):
    path, _, admin, _ = issued_order
    endpoint = path + '/document/signed'
    engine = create_engine(f'sqlite:///{tmp_path / "signed.sqlite"}', connect_args={'timeout': 15})
    with database.SessionLocal() as db, engine.connect() as target:
        db.connection().connection.driver_connection.backup(target.connection.driver_connection)
    monkeypatch.setattr(database, 'SessionLocal', sessionmaker(bind=engine, class_=AuditedSession, expire_on_commit=False))
    barrier = Barrier(2)

    def archive(headers):
        with TestClient(main.app) as browser:
            barrier.wait(timeout=10)
            return upload(browser, endpoint, headers, scanned_pdf())

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(response.status_code for response in pool.map(archive, [reception, admin])) == [201, 409]
    with database.SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(WorkOrderSignedDocument)) == 1
        assert db.scalar(select(func.count()).select_from(Audit).where(Audit.action == 'order.document.signed.archived')) == 1
    engine.dispose()


def test_archive_rolls_back_if_commit_fails(client, reception, issued_order, monkeypatch):
    path, _, _, _ = issued_order
    endpoint = path + '/document/signed'
    original = client.get(path + '/document', headers=reception).content
    commit = AuditedSession.commit

    def fail_archive(db):
        if any(isinstance(row, Audit) and row.action == 'order.document.signed.archived' for row in db.new):
            raise SQLAlchemyError('simulated commit failure')
        return commit(db)

    monkeypatch.setattr(AuditedSession, 'commit', fail_archive)
    assert upload(client, endpoint, reception, scanned_pdf()).status_code == 503
    assert client.get(endpoint, headers=reception).status_code == 404
    assert client.get(path + '/document', headers=reception).content == original
