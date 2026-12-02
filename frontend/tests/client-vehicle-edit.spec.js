import {test, expect} from '@playwright/test'

const admin = {id:1, name:'Administradora', role:'admin', workshop_id:1}
const vehicle = {id:11, workshop_id:1, vin:'1HGCM82633A004352', plate:'ABC123', brand:'Honda', model:'Civic', version:'Base', year:2020, color:'Azul', mileage:0, status:'activo', foto_url:null}
const clientRecord = () => ({id:7, workshop_id:1, name:'Juan Pérez', email:'juan@example.com', phone:'5551234567', status:'activo', vehicles:[{...vehicle}]})

async function openClientEditor(page, user=admin) {
  let record = clientRecord()
  await page.route('**/api/auth/refresh', route => route.fulfill({json:{access_token:'test-token', user}}))
  await page.route('**/api/clients/7', route => route.fulfill({json:record}))
  await page.goto('/clientes/7/editar')
  await expect(page.getByRole('heading', {name:'Actualizar datos del cliente'})).toBeVisible()
  return {getRecord:() => record, setRecord:value => { record=value }}
}

test('recepcionista actualiza desde el cliente, conserva VIN, normaliza placa, cierra y refresca la lista', async ({page}) => {
  const receptionist = {...admin, role:'receptionist', name:'Recepcionista'}
  const state = await openClientEditor(page, receptionist)
  let submitted
  await page.route('**/api/vehicles/11', async route => {
    if (route.request().method() !== 'PUT') return route.continue()
    submitted = route.request().postDataJSON()
    const updated = {...vehicle, ...submitted}
    state.setRecord({...clientRecord(), vehicles:[updated]})
    return route.fulfill({json:updated})
  })

  await page.getByRole('button', {name:'Actualizar vehículo ABC123'}).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('heading', {name:'Actualizar vehículo'})).toBeVisible()
  await expect(dialog.getByLabel('VIN')).toHaveValue('1HGCM82633A004352')
  await expect(dialog.getByLabel('VIN')).toHaveAttribute('readonly', '')
  await expect(dialog.getByLabel('Marca')).toHaveValue('Honda')
  await expect(dialog.getByLabel('Modelo')).toHaveValue('Civic')
  await dialog.getByLabel('Placa').fill('abc-123')
  await dialog.getByLabel('Modelo').fill('Civic Touring')
  await dialog.getByRole('button', {name:'Guardar cambios'}).click()

  await expect(dialog).toBeHidden()
  await expect(page.getByText('Vehículo actualizado correctamente.')).toBeVisible()
  await expect(page.getByRole('cell', {name:'Civic Touring', exact:true})).toBeVisible()
  expect(submitted).toEqual({plate:'ABC123', brand:'Honda', model:'Civic Touring', version:'Base', year:2020, color:'Azul', mileage:0})
})

test('muestra el error 409 de placa en el campo correspondiente', async ({page}) => {
  await openClientEditor(page)
  await page.route('**/api/vehicles/11', route => route.fulfill({status:409, json:{detail:{
    code:'duplicate_plate', field:'plate', message:'La placa ya está registrada'
  }}}))
  await page.getByRole('button', {name:'Actualizar vehículo ABC123'}).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Placa').fill('XYZ789')
  await dialog.getByRole('button', {name:'Guardar cambios'}).click()
  await expect(dialog.getByText('La placa ya está registrada', {exact:true})).toBeVisible()
})

test('el asesor no puede abrir la pantalla ni ve la acción de actualizar', async ({page}) => {
  await page.route('**/api/auth/refresh', route => route.fulfill({json:{access_token:'test-token', user:{...admin, role:'advisor', name:'Asesor'}}}))
  await page.goto('/clientes/7/editar')
  await expect(page).toHaveURL(/403$/)
  await expect(page.getByRole('button', {name:/Actualizar vehículo/})).toHaveCount(0)
})
