import { expect, test } from '@playwright/test'

const client = { id: 11, name: 'Ana Pérez', status: 'activo' }
const order = {
  id: 1, folio: '000001', client_id: 11, client_name: client.name, vehicle_id: 21,
  vehicle_plate: 'ABC123', vehicle_brand: 'Honda', vehicle_model: 'Civic',
  intake_at: '2026-12-03T12:00:00Z', status: 'activa', mechanic_name: null,
  received_by_name: 'Recepción', intake_mileage: 115, reason: 'Ruido al frenar', observations: ''
}

function authenticate(page, role, workOrders, id = 1) {
  return page.route('**/api/auth/refresh', route => route.fulfill({ json: {
    access_token: 'test', user: { id, name: 'Usuario de prueba', role, workshop_status: 'activo', work_orders: workOrders }
  } }))
}

test('recepción registra una orden y consulta el folio generado', async ({ page }) => {
  await authenticate(page, 'receptionist', true)
  await page.route('**/api/clients?*', route => route.fulfill({ json: { items: [client], total: 1 } }))
  await page.route('**/api/clients/11?*', route => route.fulfill({ json: {
    ...client, vehicles: [{ id: 21, plate: 'ABC123', brand: 'Honda', model: 'Civic', status: 'activo' }], vehicle_total: 1
  } }))
  await page.route('**/api/orders?*', route => route.fulfill({ json: { items: [order], total: 1 } }))
  await page.route('**/api/orders', route => {
    const data = route.request().postDataJSON()
    expect(data).toMatchObject({ client_id: 11, vehicle_id: 21, intake_mileage: 115, reason: 'Ruido al frenar' })
    expect(data).not.toHaveProperty('folio')
    expect(data).not.toHaveProperty('status')
    return route.fulfill({ status: 201, json: order })
  })
  await page.route('**/api/orders/1', route => route.fulfill({ json: order }))
  await page.route('**/api/orders/1/evidence?*', route => route.fulfill({ json: { items: [], total: 0 } }))

  await page.goto('/ordenes')
  await expect(page.getByRole('cell', { name: '000001' })).toBeVisible()
  await page.getByRole('link', { name: 'Registrar orden' }).click()
  await page.getByLabel('Buscar cliente por nombre, correo o teléfono').fill('Ana')
  await Promise.all([
    page.waitForResponse(response => new URL(response.url()).pathname === '/api/clients' && response.ok()),
    page.getByRole('button', { name: 'Buscar cliente' }).click()
  ])
  await page.getByLabel('Cliente', { exact: true }).press('ArrowDown')
  await page.getByRole('option', { name: 'Ana Pérez' }).click()
  await page.getByLabel('Vehículo asociado').press('ArrowDown')
  await page.getByRole('option', { name: /ABC123/ }).click()
  await page.getByLabel('Kilometraje de ingreso').fill('115')
  await page.getByLabel('Motivo de ingreso').fill('Ruido al frenar')
  await page.getByRole('button', { name: 'Registrar orden' }).click()
  await expect(page.getByRole('heading', { name: 'Folio 000001' })).toBeVisible()
  await expect(page.getByText('Ruido al frenar')).toBeVisible()
})

test('el técnico asignado confirma el diagnóstico y el listado muestra la orden completada', async ({ page }) => {
  await authenticate(page, 'technician', true, 5)
  let current = { ...order, mechanic_id: 5, mechanic_name: 'Técnico Pérez' }
  await page.route('**/api/orders/1', route => route.fulfill({ json: current }))
  await page.route('**/api/orders/1/evidence?*', route => route.fulfill({ json: { items: [], total: 0 } }))
  await page.route('**/api/orders?*', route => route.fulfill({ json: { items: [current], total: 1 } }))
  await page.route('**/api/orders/1/diagnosis', route => {
    expect(route.request().postDataJSON()).toEqual({ description: 'Pastillas desgastadas',
      concepts: [{ description: 'Balatas', cost: '300.00' }, { description: 'Discos', cost: '800.00' },
        { description: 'Mano de obra', cost: '500.00' }]
    })
    current = { ...current, status: 'completada', diagnosis: {
      description: 'Pastillas desgastadas', mechanic_id: 5, diagnosed_at: order.intake_at
    }, pricing: {
      subtotal: '1600.00', tax_rate: '0.1600', tax: '256.00', total: '1856.00',
      concepts: [{ id: 1, description: 'Balatas', cost: '300.00' }, { id: 2, description: 'Discos', cost: '800.00' },
        { id: 3, description: 'Mano de obra', cost: '500.00' }]
    } }
    return route.fulfill({ json: current })
  })
  await page.goto('/ordenes/1')
  await expect(page.getByRole('button', { name: 'Corregir recepción' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Cancelar orden' })).toHaveCount(0)
  await page.getByRole('button', { name: 'Registrar diagnóstico' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('button', { name: 'Revisar cierre' })).toBeDisabled()
  await dialog.getByLabel('Diagnóstico', { exact: true }).fill('Pastillas desgastadas')
  for (const [index, name, cost] of [[1, 'Balatas', '300'], [2, 'Discos', '800'], [3, 'Mano de obra', '500'], [4, 'Temporal', '30']]) {
    await dialog.getByRole('button', { name: 'Agregar concepto' }).click()
    await dialog.getByLabel(`Concepto ${index}`, { exact: true }).fill(name)
    await dialog.getByLabel(`Costo ${index}`, { exact: true }).fill(cost)
  }
  await dialog.getByRole('button', { name: 'Quitar concepto 4' }).click()
  await expect(dialog.getByText(/Total.*1,856\.00/)).toBeVisible()
  await dialog.getByRole('button', { name: 'Revisar cierre' }).click()
  await expect(dialog.getByText(/quedará Completada/)).toBeVisible()
  await dialog.getByRole('button', { name: 'Confirmar diagnóstico' }).click()
  await expect(page.getByText('Pastillas desgastadas', { exact: true })).toBeVisible()
  await expect(page.getByRole('cell', { name: 'Balatas' })).toBeVisible()
  await expect(page.getByText(/Total.*1,856\.00/)).toBeVisible()
  await expect(page.getByRole('button', { name: 'Registrar diagnóstico' })).toHaveCount(0)
  await page.getByRole('link', { name: 'Volver a órdenes' }).click()
  await expect(page.getByRole('cell', { name: 'completada' })).toBeVisible()
})

test('administración confirma la cancelación y ve el motivo registrado', async ({ page }) => {
  await authenticate(page, 'admin', true)
  await page.route('**/api/orders/1', route => route.fulfill({ json: order }))
  await page.route('**/api/orders/1/evidence?*', route => route.fulfill({ json: { items: [], total: 0 } }))
  await page.route('**/api/orders/1/cancel', route => {
    expect(route.request().postDataJSON()).toEqual({ reason: 'Vehículo retirado' })
    return route.fulfill({ json: { ...order, status: 'cancelada', cancellation: {
      reason: 'Vehículo retirado', administrator_id: 1, cancelled_at: order.intake_at
    } } })
  })
  await page.goto('/ordenes/1')
  await expect(page.getByRole('button', { name: 'Registrar diagnóstico' })).toHaveCount(0)
  await page.getByRole('button', { name: 'Cancelar orden' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Motivo de cancelación (opcional)').fill('Vehículo retirado')
  await dialog.getByRole('button', { name: 'Confirmar cancelación' }).click()
  await expect(page.getByRole('heading', { name: 'Folio 000001' })).toBeVisible()
  await expect(page.getByText('Vehículo retirado', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Cancelar orden' })).toHaveCount(0)
})

test('administración consulta órdenes y el cliente no entra al módulo', async ({ page }) => {
  await authenticate(page, 'admin', true)
  await page.route('**/api/orders?*', route => route.fulfill({ json: { items: [order], total: 1 } }))
  await page.goto('/ordenes')
  await expect(page.getByRole('cell', { name: '000001' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Registrar orden' })).toHaveCount(0)
  await page.goto('/ordenes/nueva')
  await expect(page).toHaveURL(/\/403$/)
  await authenticate(page, 'client', false)
  await page.goto('/ordenes')
  await expect(page).toHaveURL(/\/403$/)
})

test('recepción corrige, asigna y gestiona evidencias desde el detalle', async ({ page }) => {
  await authenticate(page, 'receptionist', true)
  let current = { ...order }
  let evidence = []
  const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+KvWQAAAAASUVORK5CYII=', 'base64')
  await page.route('**/api/orders/1', route => route.fulfill({ json: current }))
  await page.route('**/api/orders/1/intake', route => {
    const update = route.request().postDataJSON()
    expect(update).not.toHaveProperty('client_id')
    current = { ...current, ...update }
    return route.fulfill({ json: current })
  })
  await page.route('**/api/orders/mechanics', route => route.fulfill({ json: { items: [{ id: 5, name: 'Técnico Pérez' }] } }))
  await page.route('**/api/orders/1/mechanic', route => {
    expect(route.request().postDataJSON()).toEqual({ mechanic_id: 5 })
    current = { ...current, mechanic_id: 5, mechanic_name: 'Técnico Pérez' }
    return route.fulfill({ json: current })
  })
  await page.route('**/api/orders/1/evidence?*', route => route.fulfill({ json: { items: evidence, total: evidence.length } }))
  await page.route('**/api/orders/1/evidence', route => {
    expect(route.request().postData()).toContain('filename="entrada.png"')
    expect(route.request().postData()).toContain('filename="lateral.png"')
    evidence = [1, 2].map(id => ({ id, media_type: 'image/png', uploaded_at: order.intake_at }))
    return route.fulfill({ status: 201, json: { items: evidence } })
  })
  await page.route(/\/api\/orders\/1\/evidence\/[12]$/, route => {
    if (route.request().method() === 'DELETE') {
      evidence = evidence.filter(photo => !route.request().url().endsWith(`/${photo.id}`))
      return route.fulfill({ status: 204 })
    }
    return route.fulfill({ body: png, contentType: 'image/png' })
  })

  await page.goto('/ordenes/1')
  await page.getByRole('button', { name: 'Corregir recepción' }).click()
  await page.getByRole('dialog').getByLabel('Motivo de ingreso').fill('Ruido confirmado')
  await page.getByRole('button', { name: 'Confirmar corrección' }).click()
  await expect(page.getByText('Ruido confirmado', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Asignar mecánico', exact: true }).click()
  await page.getByLabel('Técnico disponible').press('ArrowDown')
  await page.getByRole('option', { name: 'Técnico Pérez' }).click()
  await page.getByRole('button', { name: 'Confirmar asignación' }).click()
  await expect(page.getByRole('main').getByText('Técnico Pérez', { exact: true })).toBeVisible()
  await page.getByLabel('Seleccionar fotografías', { exact: true }).setInputFiles(['entrada.png', 'lateral.png'].map(name => ({
    name, mimeType: 'image/png', buffer: png
  })))
  await page.getByRole('button', { name: 'Cargar fotografías' }).click()
  await expect(page.getByRole('button', { name: 'Ver fotografía' })).toHaveCount(2)
  await page.getByRole('button', { name: 'Ver fotografía' }).first().click()
  await expect(page.getByRole('dialog').getByRole('link', { name: 'Descargar' })).toBeVisible()
  await page.getByRole('dialog').getByRole('button', { name: 'Cerrar' }).click()
  await page.getByRole('button', { name: 'Eliminar', exact: true }).first().click()
  await page.getByRole('button', { name: 'Eliminar fotografía' }).click()
  await expect(page.getByRole('button', { name: 'Ver fotografía' })).toHaveCount(1)
})

test('Administración emite y Recepción descarga el original con la sesión autenticada', async ({ page }) => {
  await authenticate(page, 'admin', true)
  await page.addInitScript(() => {
    window.open = () => ({ opener: window, close() {}, location: {
      replace(url) { window.testPdfViewerUrl = url }
    } })
  })
  let issued = null
  const original = { id: 91, order_id: 1, issued_by_id: 1, filename: 'orden-trabajo-000001.pdf',
    issued_at: order.intake_at, administrator_name: 'María Álvarez', client_name: order.client_name, version: 1 }
  await page.route('**/api/orders/1', route => route.fulfill({ json: {
    ...order, status: 'completada', document: issued,
    pricing: { concepts: [], subtotal: '0.00', tax_rate: '0.1600', tax: '0.00', total: '0.00' }
  } }))
  await page.route('**/api/orders/1/evidence?*', route => route.fulfill({ json: { items: [], total: 0 } }))
  await page.route(/\/api\/orders\/1\/document(?:\?download=true)?$/, route => {
    expect(route.request().headers().authorization).toBe('Bearer test')
    if (route.request().method() === 'POST') {
      expect(route.request().postData()).toBeNull()
      issued = original
      return route.fulfill({ json: original })
    }
    return route.fulfill({ contentType: 'application/pdf', body: '%PDF-1.4\n%%EOF' })
  })
  await page.goto('/ordenes/1')
  await page.getByRole('button', { name: 'Generar orden en PDF' }).click()
  await expect(page.getByText(/Firma María Álvarez/)).toBeVisible()
  await page.getByRole('button', { name: 'Visualizar PDF' }).click()
  await expect.poll(() => page.evaluate(() => window.testPdfViewerUrl)).toMatch(/^blob:.*#toolbar=1$/)
  await page.getByRole('button', { name: 'Imprimir orden' }).click()
  await expect(page.getByText(/En el visor PDF, selecciona Imprimir/)).toBeVisible()
  await authenticate(page, 'receptionist', true)
  await page.goto('/ordenes/1')
  await expect(page.getByRole('button', { name: 'Generar orden en PDF' })).toHaveCount(0)
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Descargar PDF' }).click()
  expect((await download).suggestedFilename()).toBe('orden-trabajo-000001.pdf')
})

test('Recepción confirma las firmas, archiva el escaneo y descarga ambos PDF', async ({ page }) => {
  await authenticate(page, 'receptionist', true)
  await page.addInitScript(() => {
    window.open = () => ({ opener: window, close() {}, location: {
      replace(url) { window.signedViewer = url }
    } })
  })
  let signed = null
  const original = { id: 91, order_id: 1, filename: 'orden-trabajo-000001.pdf',
    issued_at: order.intake_at, administrator_name: 'María Álvarez' }
  await page.route('**/api/orders/1', route => route.fulfill({ json: {
    ...order, status: 'completada', document: original, signed_document: signed,
    signed_pdf_max_bytes: 20971520, pricing: { concepts: [], subtotal: '0.00', tax_rate: '0.1600', tax: '0.00', total: '0.00' }
  } }))
  await page.route('**/api/orders?*', route => route.fulfill({ json: {
    items: [{ ...order, status: 'completada', document_status: signed ? 'archived' : 'pending_signed' }], total: 1
  } }))
  await page.route('**/api/orders/1/evidence?*', route => route.fulfill({ json: { items: [], total: 0 } }))
  await page.route(/\/api\/orders\/1\/document(?:\/signed)?(?:\?download=true)?$/, route => {
    expect(route.request().headers().authorization).toBe('Bearer test')
    if (route.request().method() === 'POST') {
      expect(route.request().url()).toMatch(/\/signed$/)
      expect(route.request().postData()).toContain('filename="escaneo.pdf"')
      expect(route.request().postData()).toMatch(/name="confirmed"\r?\n\r?\ntrue/)
      signed = { original_filename: 'escaneo.pdf', filename: 'orden-trabajo-000001-firmada.pdf',
        uploaded_at: order.intake_at, uploaded_by_name: 'Recepción', size_bytes: 13 }
      return route.fulfill({ status: 201, json: signed })
    }
    return route.fulfill({ contentType: 'application/pdf', body: '%PDF-1.4\n%%EOF' })
  })
  await page.goto('/ordenes/1')
  await expect(page.getByText('Documento firmado pendiente', { exact: true })).toBeVisible()
  const archive = page.getByRole('button', { name: 'Archivar PDF firmado' })
  await page.getByLabel('Seleccionar PDF firmado', { exact: true }).setInputFiles({
    name: 'escaneo.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4\n%%EOF')
  })
  await expect(archive).toBeDisabled()
  await page.getByRole('checkbox', { name: /contiene las firmas físicas/ }).check()
  await archive.click()
  await expect(page.getByText('El PDF firmado quedó archivado.')).toBeVisible()
  await expect(page.getByText(/Archivado el .* por Recepción/)).toBeVisible()
  await expect(archive).toHaveCount(0)
  await page.getByRole('button', { name: 'Visualizar firmado' }).click()
  await expect.poll(() => page.evaluate(() => window.signedViewer)).toMatch(/^blob:.*#toolbar=1$/)
  for (const [label, expected] of [['Descargar PDF', 'orden-trabajo-000001.pdf'],
    ['Descargar firmado', 'orden-trabajo-000001-firmada.pdf']]) {
    const download = page.waitForEvent('download')
    await page.getByRole('button', { name: label, exact: true }).click()
    expect((await download).suggestedFilename()).toBe(expected)
  }
  await page.getByRole('link', { name: 'Volver a órdenes' }).click()
  await expect(page.getByRole('cell', { name: 'Documento firmado archivado' })).toBeVisible()
})
