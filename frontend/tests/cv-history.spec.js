import {test,expect} from '@playwright/test'
const admin={id:1,name:'Administrador',role:'admin',workshop_id:1}
test('avisa duplicados antes del alta y permite cancelar o continuar',async({page})=>{
  await page.route('**/api/auth/refresh',r=>r.fulfill({json:{access_token:'test',user:admin}}))
  const match={id:1,name:'Juan Perez',phone:'5551234',email:'juan@example.com',status:'activo',reasons:['nombre','teléfono','email']}
  let creates=0
  await page.route('**/api/clients**',async r=>{
    const p=new URL(r.request().url()).pathname
    if(p==='/api/clients/duplicates')return r.fulfill({json:{matches:[match],can_continue:true}})
    if(p==='/api/clients'&&r.request().method()==='POST'){expect(r.request().postDataJSON().confirm_duplicates).toBeTruthy();creates++;return r.fulfill({status:201,json:{...match,id:2}})}
    return r.fulfill({json:{...match,id:2,vehicles:[]}})
  })
  await page.goto('/clientes/nuevo')
  await page.getByLabel('Nombre completo del cliente').fill('Juan Perez')
  await page.getByLabel('Email del cliente').fill('juan@example.com')
  await page.getByLabel('Teléfono del cliente').fill('5551234')
  await page.getByRole('button',{name:'Guardar cliente'}).click();await expect(page.getByRole('heading',{name:'Cliente potencialmente duplicado'})).toBeVisible()
  await page.getByRole('button',{name:'Cancelar',exact:true}).click();expect(creates).toBe(0)
  await page.getByRole('button',{name:'Guardar cliente'}).click();await page.getByRole('button',{name:'Continuar y registrar'}).click();await expect(page).toHaveURL(/clientes\/2\/editar$/);expect(creates).toBe(1)
})
test('recepción no ve desactivar clientes ni puede seleccionar inactivo',async({page})=>{
  await page.route('**/api/auth/refresh',r=>r.fulfill({json:{access_token:'test',user:{...admin,role:'receptionist'}}}))
  const c={id:1,name:'Juan Perez',status:'activo',email:'juan@example.com',phone:'5551234',vehicles:[]}
  await page.route('**/api/clients**',r=>r.fulfill({json:new URL(r.request().url()).pathname==='/api/clients'?{items:[c],total:1}:c}))
  await page.goto('/clientes');await expect(page.getByRole('link',{name:'Actualizar datos del cliente'})).toBeVisible();await expect(page.getByRole('button',{name:'Desactivar Juan Perez'})).toHaveCount(0)
  await page.goto('/clientes/1/editar');await page.getByLabel('Nuevo status').press('ArrowDown');await expect(page.getByRole('option',{name:'inactivo',exact:true})).toHaveCount(0)
})
test('ficha actualiza vehículo, cambia propietario, conserva historial y desactiva',async({page})=>{
  await page.route('**/api/auth/refresh',r=>r.fulfill({json:{access_token:'test',user:admin}}))
  let vehicle={id:1,vin:'1HGCM82633A004352',system_vin:'TM-ABCDEF1234567890',plate:'ABC123',brand:'Honda',model:'Accord',version:'EX',year:2003,color:'Plata',mileage:0,status:'activo'}
  let owner={id:1,name:'Juan Perez',status:'activo'}
  let history=[{id:1,client_name:'Juan Perez',client_id:1,vehicle_id:1,started_at:'2026-10-01T00:00:00',ended_at:null}]
  await page.route('**/api/clients?**',r=>r.fulfill({json:{items:[{id:2,name:'Maria Lopez',status:'activo'}],total:1}}))
  await page.route('**/api/vehicles/1**',async r=>{
    const p=new URL(r.request().url()).pathname
    if(p.endsWith('/summary'))return r.fulfill({json:{vehicle,current_client:owner,current_relationship:history[0],available_for_new_operations:vehicle.status==='activo'}})
    if(p.endsWith('/ownership-history'))return r.fulfill({json:{items:history}})
    if(p.endsWith('/owner')){expect(r.request().postDataJSON()).toEqual({client_id:2});history[0].ended_at='2026-10-28T12:00:00';history.unshift({id:2,client_name:'Maria Lopez',client_id:2,vehicle_id:1,started_at:'2026-10-28T12:00:00',ended_at:null});owner={id:2,name:'Maria Lopez',status:'activo'};return r.fulfill({json:history[0]})}
    if(p.endsWith('/desactivar')){vehicle.status='inactivo';return r.fulfill({json:vehicle})}
    if(r.request().method()==='PUT'){vehicle={...vehicle,...r.request().postDataJSON()};return r.fulfill({json:vehicle})}
    return r.fulfill({json:vehicle})
  })
  await page.goto('/vehiculos/1');await expect(page.getByRole('heading',{name:'Resumen del vehículo'})).toBeVisible()
  await page.getByLabel('Modelo').fill('Accord EX');await page.getByRole('button',{name:'Actualizar vehículo',exact:true}).click();await expect(page.getByText('Vehículo actualizado.',{exact:true})).toBeVisible()
  await page.getByLabel('Nuevo propietario').press('ArrowDown');await page.getByRole('option',{name:'2 · Maria Lopez'}).click();await page.getByRole('button',{name:'Cambiar propietario',exact:true}).click()
  await expect(page.getByText('Propietario vigente: Maria Lopez',{exact:true})).toBeVisible();await expect(page.getByRole('cell',{name:'Juan Perez',exact:true})).toBeVisible()
  await page.getByRole('button',{name:'Desactivar vehículo',exact:true}).click()
  await page.getByRole('dialog').getByRole('button',{name:'Desactivar vehículo',exact:true}).click()
  await expect(page.getByRole('button',{name:'Actualizar vehículo',exact:true})).toBeDisabled()
  await page.evaluate(()=>window.scrollTo(0,0));await page.screenshot({path:'test-results/cv-history-desktop.png',fullPage:true})
  await page.setViewportSize({width:390,height:844});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy()
  await page.screenshot({path:'test-results/cv-history-mobile.png',fullPage:true})
})

