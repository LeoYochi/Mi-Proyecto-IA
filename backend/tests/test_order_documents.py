from hashlib import sha256
from io import BytesIO

from pypdf import PdfReader
from sqlalchemy import func, select

from app import database
from app.models import Audit, Client, User, WorkOrder, WorkOrderDocument, WorkOrderResolution, Workshop
from app.role_service import role_for
from app.security import passwords
from conftest import signin
from test_work_order_resolutions import assigned_order
from test_work_orders import reception


def complete(client, path, concepts):
    response = client.post(path + '/diagnosis', headers=signin(client, 5), json={
        'description': 'Revisión técnica: frenos y dirección. <b>Texto literal</b> & ajuste.',
        'concepts': concepts,
    })
    assert response.status_code == 200, response.text


def pdf_text(response):
    reader = PdfReader(BytesIO(response.content))
    return reader, '\n'.join(page.extract_text() for page in reader.pages)


def test_pdf_is_private_and_original_signers_are_stable(client, reception):
    path, item = assigned_order(client, reception)
    oid = item['id']
    document = path + '/document'
    with database.SessionLocal.begin() as db:
        db.get(Workshop, 1).name = 'Taller Mecánico Peñón'
        db.get(Workshop, 1).rfc = 'TME010101AB1'
        db.get(User, 1).name = 'María Álvarez'
        db.get(Client, 11).name = 'José Núñez'
        db.add(User(id=8, workshop_id=1, name='Óscar Ríos', email='u8@example.com',
                    role=role_for(db, 1, 'admin').id, password_hash=passwords.hash('Clave123')))
    complete(client, path, [
        {'description': 'Balatas', 'cost': '300.00'}, {'description': 'Discos', 'cost': '800.00'},
        {'description': 'Mano de obra', 'cost': '500.00'},
    ])
    admin = signin(client)
    assert client.get(document, headers=reception).status_code == 404
    assert client.post(document, headers=reception).status_code == 403
    assert client.post(document, headers=admin, json={'administrator_name': 'Suplantado'}).status_code == 422
    assert client.post(document, headers=admin, json={'total': '0.00'}).status_code == 422
    assert client.post(document, headers=signin(client, 3, 'dos')).status_code == 404
    issue = client.post(document, headers=admin)
    assert issue.status_code == 200, issue.text
    original = issue.json()
    assert original['administrator_name'] == 'María Álvarez'
    assert original['client_name'] == 'José Núñez'
    assert original['issued_by_id'] == 1
    assert original['version'] == 1
    assert client.get(path, headers=reception).json()['document'] == original
    assert client.get(document).status_code == 401
    assert client.get(document, headers=signin(client, 2)).status_code == 403
    assert client.get(document, headers=signin(client, 5)).status_code == 403
    assert client.get(document, headers=signin(client, 3, 'dos')).status_code == 404
    response = client.get(document, headers=reception)
    assert response.status_code == 200
    assert response.headers['content-type'] == 'application/pdf'
    assert response.headers['content-disposition'] == 'inline; filename="orden-trabajo-000001.pdf"'
    assert response.headers['cache-control'] == 'no-store'
    assert response.content.startswith(b'%PDF-')
    assert original['sha256'] == sha256(response.content).hexdigest()

    reader, content = pdf_text(response)
    assert (reader.pages[0].mediabox.width, reader.pages[0].mediabox.height) == (612, 792)
    for expected in ['Orden de trabajo', 'Taller Mecánico Peñón', 'TME010101AB1', '000001', 'Fecha de emisión',
                     'José Núñez', '5512345678', 'cliente11@example.com', 'Honda', 'Civic', '2020', 'ABC21',
                     '1HGCM82633A004321', '100 km', 'Ruido al frenar', 'Recibido con llave', 'Operador 4',
                     'Operador 5', 'Fecha del diagnóstico', '<b>Texto literal</b> & ajuste.', 'Balatas',
                     'Discos', 'Mano de obra', '$1,600.00', 'IVA (16 %)', '$256.00', '$1,856.00',
                     'Firma del administrador', 'Firma del cliente', 'María Álvarez', 'Página 1']:
        assert expected in content
    with database.SessionLocal.begin() as db:
        db.get(Client, 11).name = 'Cliente cambiado'
        db.get(User, 1).name = 'Administradora cambiada'
    assert client.post(document, headers=signin(client, 8)).json() == original
    download = client.get(document + '?download=true', headers=reception)
    assert download.headers['content-disposition'] == 'attachment; filename="orden-trabajo-000001.pdf"'
    assert download.content == response.content
    with database.SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(WorkOrderDocument).where(WorkOrderDocument.order_id == oid)) == 1
        assert db.scalar(select(func.count()).select_from(Audit).where(Audit.action == 'order.document.issued')) == 1


def test_pdf_paginates_all_concepts_and_keeps_signatures_together(client, reception):
    path, _ = assigned_order(client, reception)
    concepts = [{'description': f'Concepto {index:03d} - ajuste de dirección y revisión.',
                 'cost': '1.00'} for index in range(1, 83)]
    complete(client, path, concepts)
    assert client.post(path + '/document', headers=signin(client)).status_code == 200
    reader, content = pdf_text(client.get(path + '/document', headers=reception))
    pages = [page.extract_text() for page in reader.pages]
    assert len(pages) >= 3
    assert sum('Costo (MXN)' in page for page in pages) >= 2
    assert all(f'Concepto {index:03d}' in content for index in range(1, 83))
    assert all(f'Página {index}' in page for index, page in enumerate(pages, 1))
    assert 'Firma del administrador' in pages[-1] and 'Firma del cliente' in pages[-1]


def test_document_requires_completed_order_with_final_prices(client, reception):
    path, item = assigned_order(client, reception)
    admin = signin(client)
    assert client.post(path + '/document', headers=admin).status_code == 409
    assert client.post(path + '/cancel', headers=admin, json={}).status_code == 200
    assert client.post(path + '/document', headers=admin).status_code == 409
    legacy, old = assigned_order(client, reception)
    with database.SessionLocal.begin() as db:
        db.get(WorkOrder, old['id']).status = 'completada'
        db.add(WorkOrderResolution(order_id=old['id'], actor_id=5, status='completada', note='Diagnóstico histórico'))
    assert client.post(legacy + '/document', headers=admin).status_code == 409
    assert client.get(legacy, headers=admin).json()['document'] is None
    zero, _ = assigned_order(client, reception)
    complete(client, zero, [])
    assert client.post(zero + '/document', headers=admin).status_code == 200
    _, content = pdf_text(client.get(zero + '/document', headers=reception))
    assert 'Diagnóstico sin cargo' in content and content.count('$0.00') == 3
