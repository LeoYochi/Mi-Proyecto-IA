import {test,expect} from '@playwright/test'
let bytes
const user={id:1,name:'Administrador',role:'admin',workshop_id:1}
test.beforeEach(async({page})=>{bytes=Buffer.from(await page.evaluate(()=>{const c=document.createElement('canvas');c.width=c.height=16;c.getContext('2d').fillRect(0,0,16,16);return c.toDataURL('image/png').split(',')[1]}),'base64');await page.route('**/api/auth/refresh',r=>r.fulfill({json:{access_token:'test',user}}))})
test('registro muestra vista previa y envía foto opcional como multipart',async({page})=>{
  const customer={id:1,name:'Juan Perez',status:'activo',vehicles:[]}
  await page.route('**/api/clients/1',r=>r.fulfill({json:customer}))
  await page.route('**/api/clients/1/vehicles',r=>{
    expect(r.request().headers()['content-type']).toContain('multipart/form-data; boundary=')
    expect(r.request().postDataBuffer().toString()).toContain('vehiculo.png')
    return r.fulfill({status:201,json:{id:1,vin:'1HGCM82633A004352',plate:'ABC123',status:'activo',foto_url:'/api/vehicles/1/photo'}})
  })
  await page.goto('/clientes/1/editar');await page.getByLabel('VIN',{exact:true}).fill('1HGCM82633A004352');await page.getByLabel('Placa',{exact:true}).fill('ABC123');await page.getByLabel('Marca',{exact:true}).fill('Honda');await page.getByLabel('Modelo',{exact:true}).fill('Civic');await page.getByLabel('Año',{exact:true}).fill('2020')
  await page.getByLabel('Versión').fill('Base')
  await page.getByLabel('Color').fill('Azul')
  await page.getByLabel('Kilometraje').fill('0')
  await page.locator('input[type=file]').setInputFiles({name:'vehiculo.png',mimeType:'image/png',buffer:bytes})
  await page.getByRole('img',{name:'Vista previa de la foto del vehículo',exact:true}).first().scrollIntoViewIfNeeded();await expect(page.getByAltText('Vista previa de la foto del vehículo',{exact:true})).toBeVisible()
  await page.getByRole('button',{name:'Asociar vehículo'}).click();await expect(page.getByText('Vehículo registrado y asociado al cliente.')).toBeVisible()
})
test('resumen carga foto con autorización y permite reemplazarla',async({page})=>{
  const vehicle={id:1,vin:'1HGCM82633A004352',plate:'ABC123',brand:'Honda',model:'Civic',version:'Base',year:2020,color:'Azul',mileage:0,status:'activo',foto_url:'/api/vehicles/1/photo'}
  await page.route('**/api/clients?**',r=>r.fulfill({json:{items:[],total:0}}))
  await page.route('**/api/vehicles/1**',r=>{
    const path=new URL(r.request().url()).pathname
    if(path.endsWith('/photo')){expect(r.request().headers().authorization).toBe('Bearer test');return r.fulfill({contentType:'image/png',body:bytes})}
    if(path.endsWith('/summary'))return r.fulfill({json:{vehicle,current_client:null,current_relationship:null,available_for_new_operations:false}})
    if(path.endsWith('/ownership-history'))return r.fulfill({json:{items:[]}})
    expect(r.request().headers()['content-type']).toContain('multipart/form-data; boundary=')
    return r.fulfill({json:vehicle})
  })
  await page.goto('/vehiculos/1');await expect(page.getByAltText('Foto del vehículo',{exact:true})).toBeVisible()
  await page.locator('input[type=file]').setInputFiles({name:'reemplazo.png',mimeType:'image/png',buffer:bytes})
  await page.getByRole('img',{name:'Vista previa de la foto del vehículo',exact:true}).first().scrollIntoViewIfNeeded();await expect(page.getByAltText('Vista previa de la foto del vehículo',{exact:true})).toBeVisible()
  await page.getByRole('button',{name:'Actualizar vehículo',exact:true}).click();await expect(page.getByText('Vehículo actualizado.',{exact:true})).toBeVisible()
})

