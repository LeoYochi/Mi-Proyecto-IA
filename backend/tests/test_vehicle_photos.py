from io import BytesIO
from PIL import Image
from app import database
from app.config import settings
from app.models import Vehicle
from conftest import signin
from test_cv_history import setup_vehicle, role_user


def image_file():
    output=BytesIO();Image.new('RGB',(16,16),'blue').save(output,format='PNG')
    return ('vehiculo.png',output.getvalue(),'image/png')


def test_optional_photo_creation_and_authenticated_read(client,monkeypatch,tmp_path):
    monkeypatch.setattr(settings,'upload_dir',tmp_path/'workshops')
    headers,first,second,vehicle=setup_vehicle(client)
    assert vehicle['foto_url'] is None
    cid=first['id']
    response=client.post(f'/api/clients/{cid}/vehicles',headers=headers,data={'vin':'2HGCM82633A004352','plate':'DEF-123','brand':'Honda','model':'Civic','year':'2020','version':'Base','color':'Azul','mileage':'0'},files={'photo':image_file()})
    assert response.status_code==201,response.text
    photo=response.json();vid=photo['id']
    assert photo['foto_url']==f'/api/vehicles/{vid}/photo'
    assert client.get(photo['foto_url']).status_code==401
    assert client.get(photo['foto_url'],headers=headers).headers['content-type']=='image/png'
    assert client.get(photo['foto_url'],headers=signin(client,3,'dos')).status_code==404
    assert client.get(f'/api/vehicles/{vid}/summary',headers=headers).json()['vehicle']['foto_url']==photo['foto_url']
    with database.SessionLocal() as db:
        stored=db.get(Vehicle,vid).foto_url
        assert stored.startswith('vehicles/') and (tmp_path/stored).is_file()


def test_replace_photo_keep_without_upload_and_reject_invalid(client,monkeypatch,tmp_path):
    monkeypatch.setattr(settings,'upload_dir',tmp_path/'workshops')
    headers,first,second,vehicle=setup_vehicle(client);vid=vehicle['id']
    body={'plate':vehicle['plate'],'brand':vehicle['brand'],'model':vehicle['model'],'year':str(vehicle['year']),'version':vehicle['version'],'color':vehicle['color'],'mileage':str(vehicle['mileage'])}
    reception=role_user(client,'receptionist')
    assert client.put(f'/api/vehicles/{vid}',headers=reception,data=body,files={'photo':image_file()}).status_code==200
    with database.SessionLocal() as db: old=db.get(Vehicle,vid).foto_url
    assert client.put(f'/api/vehicles/{vid}',headers=headers,json=body).status_code==200
    with database.SessionLocal() as db: assert db.get(Vehicle,vid).foto_url==old
    assert client.put(f'/api/vehicles/{vid}',headers=headers,data=body,files={'photo':('foto.png',b'not-an-image','image/png')}).status_code==422
    assert (tmp_path/old).is_file()
    assert client.put(f'/api/vehicles/{vid}',headers=headers,data=body,files={'photo':image_file()}).status_code==200
    with database.SessionLocal() as db: new=db.get(Vehicle,vid).foto_url
    assert new!=old and not (tmp_path/old).exists() and (tmp_path/new).is_file()
    advisor=role_user(client,'advisor',5)
    assert client.put(f'/api/vehicles/{vid}',headers=advisor,data=body,files={'photo':image_file()}).status_code==403
    assert client.get(f'/api/vehicles/{vid}/photo',headers=advisor).status_code==200


def test_shared_photo_limit_and_invalid_type_do_not_create_vehicle(client,monkeypatch,tmp_path):
    monkeypatch.setattr(settings,'upload_dir',tmp_path/'workshops')
    headers,first,second,vehicle=setup_vehicle(client)
    body={'client_id':first['id'],'vin':'2HGCM82633A004352','plate':'DEF123','brand':'Honda','model':'Civic','year':'2020','version':'Base','color':'Azul','mileage':'0'}
    for photo in [('foto.jpg',image_file()[1],'image/jpeg'),('foto.gif',b'GIF89a','image/gif')]:
        assert client.post('/api/vehicles',headers=headers,data=body,files={'photo':photo}).status_code==422
    monkeypatch.setattr(settings,'photo_max_bytes',10)
    assert client.post('/api/vehicles',headers=headers,data=body,files={'photo':image_file()}).status_code==422
    assert not list(tmp_path.rglob('*.png'))
    assert client.get('/api/vehicles',headers=headers).json()['total']==1
