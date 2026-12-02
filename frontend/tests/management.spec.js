import { test, expect } from '@playwright/test'
const user = {id:1, name:'Administrador', email:'admin@example.com', role:'admin', role_id:'admin', workshop_id:1}
test.beforeEach(async ({page}) => {
  await page.route('**/api/auth/refresh', r => r.fulfill({json:{access_token:'test', user}}))
})

test('Administración de talleres solicita confirmación para reactivar', async ({page}) => {
  const workshop = {id:2, name:'Taller Norte', status:'inactivo'}
  let requests = 0
  await page.route('**/api/talleres', r => r.fulfill({json:{items:[workshop]}}))
  await page.route('**/api/talleres/2/reactivar', r => {
    expect(r.request().method()).toBe('POST')
    requests++
    workshop.status = 'activo'
    return r.fulfill({json:workshop})
  })
  await page.goto('/talleres')
  const dialog = page.getByRole('dialog')
  const reactivate = page.getByRole('button', {name:'Reactivar Taller Norte'})
  await reactivate.click()
  await dialog.getByRole('button', {name:'Cancelar'}).click()
  expect(requests).toBe(0)
  await reactivate.click()
  await dialog.getByRole('button', {name:'Reactivar', exact:true}).click()
  await expect(page.getByRole('cell', {name:'activo', exact:true})).toBeVisible()
  expect(requests).toBe(1)
})
test('administración de roles muestra tabla y crea un rol', async ({page}) => {
  const roles = [{id:'admin', name:'Administrador', description:null, status:'activo', system_code:'admin'}]
  await page.route('**/api/roles', async route => {
    if (route.request().method() === 'POST') { const body = route.request().postDataJSON(); roles.push({id:'supervisor', ...body, status:'activo'}); await route.fulfill({status:201,json:roles.at(-1)}) }
    else await route.fulfill({json:{roles,catalog:[]}})
  })
  await page.goto('/administracion/roles')
  await expect(page.getByRole('columnheader', {name:'Status', exact:true})).toBeVisible()
  await page.getByRole('button', {name:'Crear rol', exact:true}).click()
  await page.getByLabel('Nombre del rol').fill('Supervisor')
  await page.getByLabel('Descripción (opcional)').fill('Supervisión del turno')
  await page.getByRole('button', {name:'Guardar rol'}).click()
  await expect(page.getByRole('cell', {name:'Supervisor', exact:true})).toBeVisible()
  await page.screenshot({path:'test-results/roles.png', fullPage:true})
})
test('alta de taller completa domicilio y envía foto como multipart', async ({page}) => {
  await page.route('**/api/codigos-postales/42800', route => route.fulfill({json:{estado:{id:'13',nombre:'Hidalgo'},municipio:{id:1,nombre:'Tula de Allende',estado_id:'13'},estados:[{id:'13',nombre:'Hidalgo'}],municipios:[{id:1,nombre:'Tula de Allende',estado_id:'13'}],colonias:[{id:1,nombre:'Centro',estado_id:'13',municipio_id:1}]}}))
  await page.route('**/api/talleres', async route => {
    expect(route.request().headers()['content-type']).toContain('multipart/form-data; boundary=')
    expect(route.request().postDataBuffer().toString()).toContain('ASL010101AB1')
    await route.fulfill({status:201,json:{id:2,name:'Auto Servicio Lopez',rfc:'ASL010101AB1',email:'taller@example.com',street_number:'Calle 1',colonia:'Centro',municipio:'Tula de Allende',estado:'Hidalgo',codigo_postal:'42800'}})
  })
  await page.goto('/talleres/nuevo')
  await page.getByLabel('Nombre completo del taller').fill('Auto Servicio Lopez')
  await page.getByLabel('RFC', {exact:true}).fill('asl010101ab1')
  await page.getByLabel('Email de contacto').fill('taller@example.com')
  await page.getByLabel('Calle y número').fill('Calle 1')
  await page.getByLabel('Código postal').fill('42800')
  await expect(page.getByText('Tula de Allende', {exact:true})).toBeVisible()
  await page.locator('input[type=file]').setInputFiles({name:'foto.png',mimeType:'image/png',buffer:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=','base64')})
  await page.screenshot({path:'test-results/taller.png',fullPage:true})
  await page.getByRole('button', {name:'Registrar taller'}).click()
  await expect(page.getByText('Taller registrado correctamente. ID: 2')).toBeVisible()
})
