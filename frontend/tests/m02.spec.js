import {test, expect} from '@playwright/test'
const user={id:1,name:'Administrador',role:'admin',workshop_id:1}
test('M02 crea cliente, actualiza contacto, asocia vehículo y bloquea clientes suspendidos',async({page})=>{
  let customer={id:1,workshop_id:1,name:'Juan Perez',email:'juan@example.com',phone:'5551234567',status:'activo',vehicles:[]}
  await page.route('**/api/auth/refresh',r=>r.fulfill({json:{access_token:'test',user}}))
  await page.route('**/api/clients**',async route=>{
    const request=route.request(), path=new URL(request.url()).pathname
    if(path==='/api/clients'&&request.method()==='GET') return route.fulfill({json:{items:[customer],total:1,page:1,size:20}})
    if(path==='/api/clients'&&request.method()==='POST') {customer={...customer,...request.postDataJSON(),status:'activo'};return route.fulfill({status:201,json:customer})}
    if(path==='/api/clients/1/status') {customer.status=request.postDataJSON().status;return route.fulfill({json:customer})}
    if(path==='/api/clients/1/vehicles') {
      const body=request.postDataJSON(); expect(body).toEqual({vin:'1HGCM82633A004352',plate:'ABC123',brand:'Honda',model:'Civic',version:'Base',year:2020,color:'Azul',mileage:0})
      const vehicle={id:1,workshop_id:1,client_id:1,...body,status:'activo'}; customer.vehicles.push(vehicle)
      return route.fulfill({status:201,json:vehicle})
    }
    if(path==='/api/clients/1'&&request.method()==='PUT') {
      const body=request.postDataJSON(); expect(Object.keys(body).sort()).toEqual(['email','name','phone'])
      customer={...customer,...body};return route.fulfill({json:customer})
    }
    if(path==='/api/clients/1/desactivar'&&request.method()==='POST') {customer.status='inactivo';return route.fulfill({json:customer})}
    return route.fulfill({json:customer})
  })
  await page.goto('/clientes')
  await expect(page.getByRole('heading',{name:'Administración de clientes'})).toBeVisible()
  await page.getByRole('link',{name:'Crear cliente'}).click()
  await page.getByLabel('Nombre completo del cliente').fill('Juan Perez')
  await page.getByLabel('Email del cliente').fill('juan@example.com')
  await page.getByLabel('Teléfono del cliente').fill('5551234567')
  await page.getByRole('button',{name:'Guardar cliente'}).click()
  await expect(page).toHaveURL(/clientes\/1\/editar$/)
  await page.getByLabel('Teléfono del cliente').fill('5559876543')
  await page.getByRole('button',{name:'Actualizar datos del cliente',exact:true}).click()
  await expect(page.getByText('Datos del cliente actualizados.')).toBeVisible()
  await page.getByLabel('VIN',{exact:true}).fill('1hgcm82633a004352')
  await page.getByLabel('Placa',{exact:true}).fill('abc-123')
  await page.getByLabel('Marca',{exact:true}).fill('Honda')
  await page.getByLabel('Modelo',{exact:true}).fill('Civic')
  await page.getByLabel('Versión',{exact:true}).fill('Base')
  await page.getByLabel('Color',{exact:true}).fill('Azul')
  await page.getByLabel('Kilometraje',{exact:true}).fill('0')
  await page.getByLabel('Año',{exact:true}).fill('2020')
  await page.getByRole('button',{name:'Asociar vehículo'}).click()
  await expect(page.getByRole('cell',{name:'ABC123',exact:true})).toBeVisible()
  await page.getByLabel('Nuevo status').press('ArrowDown')
  await page.getByRole('option',{name:'suspendido',exact:true}).click()
  await page.getByRole('button',{name:'Cambiar status'}).click()
  await page.getByRole('dialog').getByRole('button',{name:'Confirmar',exact:true}).click()
  await expect(page.getByRole('button',{name:'Asociar vehículo'})).toBeDisabled()
  await expect(page.getByText('El cliente debe estar activo.',{exact:false})).toBeVisible()
  await page.screenshot({path:'test-results/m02-cliente-desktop.png',fullPage:true})
  await page.setViewportSize({width:390,height:844})
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBeTruthy()
  await page.screenshot({path:'test-results/m02-cliente-mobile.png',fullPage:true})
  await page.goto('/clientes')
  await page.getByRole('button',{name:'Desactivar Juan Perez'}).click()
  await page.getByRole('button',{name:'Desactivar cliente',exact:true}).click()
  await expect(page.getByRole('cell',{name:'inactivo',exact:true})).toBeVisible()
})

test('M02 bloquea navegación del rol Cliente',async({page})=>{
  await page.route('**/api/auth/refresh',r=>r.fulfill({json:{access_token:'test',user:{...user,role:'client'}}}))
  await page.goto('/clientes')
  await expect(page).toHaveURL(/403$/)
})

test('Cliente consulta sus vehículos desde la navegación en modo lectura', async ({page}) => {
  await page.route('**/api/auth/refresh', r => r.fulfill({json:{access_token:'test', user:{...user, role:'client'}}}))
  await page.route('**/api/me/vehicles?**', r => r.fulfill({json:{
    items:[{id:1, vin:'1HGCM82633A004352', plate:'ABC123', mileage:0}],
    total:1, page:1, size:20
  }}))
  await page.goto('/mis-vehiculos')
  await expect(page.getByRole('heading', {name:'Mis vehículos'})).toBeVisible()
  await expect(page.getByRole('cell', {name:'ABC123'})).toBeVisible()
  await expect(page.getByRole('link', {name:'1HGCM82633A004352'})).toHaveCount(0)
  await page.getByRole('button', {name:'Abrir navegación'}).click()
  await expect(page.getByRole('link', {name:'Mis vehículos'})).toBeVisible()
})


