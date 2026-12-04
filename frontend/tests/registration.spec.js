import { test, expect } from '@playwright/test'

test('registro muestra errores por campo, vuelve al login y permite consultar Mis vehículos', async ({ page }) => {
  const account = { id: 4, name: 'Juan Pérez', email: 'juan@example.com', role: 'client', workshop_id: 2 }
  await page.route('**/api/auth/refresh', route => route.fulfill({ status: 401 }))
  await page.route('**/api/auth/register/csrf', route => route.fulfill({ json: { csrf_token: 'test-token' } }))
  await page.route('**/api/auth/register', route => {
    expect(route.request().headers()['x-csrf-token']).toBe('test-token')
    expect(route.request().postDataJSON()).toEqual({
      name: 'Juan Pérez', email: 'juan@example.com', password: 'Clave123',
      password_confirmation: 'Clave123', workshop_rfc: 'ASL010101AB1'
    })
    return route.fulfill({ status: 201, json: { message: 'Revisa tu correo para confirmar tu cuenta y establecer tu contraseña.' } })
  })
  await page.route('**/api/auth/confirm-client-email', route => {
    expect(route.request().postDataJSON()).toEqual({
      token: 'token-sintetico-de-verificacion', password: 'Clave123', password_confirmation: 'Clave123'
    })
    return route.fulfill({ json: {
      email: 'juan@example.com', workshop_rfc: 'ASL010101AB1', message: 'Correo confirmado. Solicita a un operador la vinculación de tu autenticador.'
    } })
  })
  await page.route('**/api/auth/login', route => {
    expect(route.request().postDataJSON()).toEqual({
      email: 'juan@example.com', password: 'Clave123'
    })
    return route.fulfill({ json: { challenge: 'desafio-sintetico', workshops: [] } })
  })
  await page.route('**/api/auth/login/verify', route => {
    expect(route.request().postDataJSON()).toEqual({ challenge: 'desafio-sintetico', code: '012345' })
    return route.fulfill({ json: { access_token: 'test', user: account } })
  })
  await page.route('**/api/me/sessions', route => route.fulfill({ json: [] }))
  await page.route('**/api/me/vehicles?**', route => route.fulfill({ json: {
    items: [{ id: 7, vin: '1HGCM82633A004352', plate: 'ABC123' }], total: 1, page: 1, size: 20
  } }))

  await page.goto('/login')
  await page.getByRole('link', { name: '¿No tienes cuenta? Regístrate aquí' }).click()
  await expect(page).toHaveURL(/registro$/)
  await page.getByRole('radio', { name: 'Registrar mi taller' }).check()
  await page.getByRole('radio', { name: 'Soy cliente' }).check()
  const name = page.getByLabel('Nombre completo')
  await name.fill('J')
  await name.press('Tab')
  await expect(page.getByText('Escribe al menos dos caracteres')).toBeVisible()
  await page.getByRole('button', { name: 'Crear cuenta' }).click()
  await expect(page.getByText('Correo electrónico inválido')).toBeVisible()
  await name.fill('Juan Pérez')
  await page.getByLabel('Correo electrónico').fill('juan@example.com')
  await page.getByLabel('Contraseña', { exact: true }).fill('Clave123')
  await page.getByLabel('Confirmar contraseña').fill('Clave123')
  await page.getByLabel('RFC del taller').fill('ASL010101AB1')
  await page.getByRole('button', { name: 'Crear cuenta' }).click()
  await expect(page).toHaveURL(/login$/)
  await expect(page.getByText('Revisa tu correo para confirmar tu cuenta y establecer tu contraseña.')).toBeVisible()
  await page.goto('/confirmar-correo#token=token-sintetico-de-verificacion')
  await expect(page).toHaveURL(/confirmar-correo$/)
  await page.getByLabel('Nueva contraseña', { exact: true }).fill('Clave123')
  await page.getByLabel('Confirmar contraseña').fill('Clave123')
  await page.getByRole('button', { name: 'Confirmar correo' }).click()
  await expect(page).toHaveURL(/login$/)
  await expect(page.getByText('Correo confirmado. Solicita a un operador la vinculación de tu autenticador.')).toBeVisible()
  await expect(page.getByLabel('Correo electrónico')).toHaveValue('juan@example.com')
  await expect(page.getByLabel(/RFC del taller/)).toHaveCount(0)
  await page.getByLabel('Contraseña', { exact: true }).fill('Clave123')
  await page.getByRole('button', { name: 'Iniciar sesión' }).click()
  await expect(page).toHaveURL(/login\/verificacion$/)
  await page.getByLabel('Código de Google Authenticator').fill('012345')
  await page.getByRole('button', { name: 'Verificar código' }).click()
  await page.getByRole('button', { name: 'Abrir navegación' }).click()
  await page.getByRole('link', { name: 'Mis vehículos' }).click()
  await expect(page.getByRole('cell', { name: 'ABC123' })).toBeVisible()
})

test('Registro de taller completa el domicilio y confirma por correo antes de iniciar sesión', async ({ page }) => {
  await page.route('**/api/auth/refresh', route => route.fulfill({ status: 401 }))
  await page.route('**/api/auth/register/csrf', route => route.fulfill({ json: { csrf_token: 'test-token' } }))
  const estado = { id: '13', nombre: 'Hidalgo' }
  const municipio = { id: 1, nombre: 'Tula', estado_id: '13' }
  await page.route('**/api/auth/register/postal/42800', route => route.fulfill({ json: {
    estado, municipio, estados: [estado], municipios: [municipio],
    colonias: [{ id: 1, nombre: 'Centro', municipio_id: 1, estado_id: '13' }]
  } }))
  await page.route('**/api/auth/register/workshop', route => {
    const request = route.request()
    expect(request.headers()['x-csrf-token']).toBe('test-token')
    expect(request.headers()['content-type']).toContain('multipart/form-data')
    const body = request.postData()
    expect(body).toContain('name="rfc"\r\n\r\nASN010101AB1')
    expect(body).toContain('name="colony_id"\r\n\r\n1')
    expect(body).not.toContain('name="photo"')
    return route.fulfill({ status: 201, json: { message: 'Revisa tu correo para confirmar tu cuenta y activar tu taller.' } })
  })
  await page.route('**/api/auth/confirm-workshop-email', route => {
    expect(route.request().postDataJSON()).toEqual({
      token: 'token-sintetico-de-verificacion', password: 'Nueva123', password_confirmation: 'Nueva123'
    })
    return route.fulfill({ json: {
      email: 'ana@example.com', workshop_rfc: 'ASN010101AB1', message: 'Correo confirmado. Solicita a un operador la vinculación de tu autenticador.'
    } })
  })

  await page.goto('/registro')
  await page.getByRole('radio', { name: 'Registrar mi taller' }).check()
  await page.getByLabel('Nombre completo', { exact: true }).fill('Ana Reyes')
  await page.getByLabel('Correo electrónico').fill('ana@example.com')
  await page.getByLabel('Contraseña', { exact: true }).fill('Clave123')
  await page.getByLabel('Confirmar contraseña').fill('Clave123')
  await page.getByLabel('Nombre completo del taller').fill('Servicio Norte')
  await page.getByLabel('RFC', { exact: true }).fill('asn010101ab1')
  await page.getByLabel('Email de contacto').fill('taller@example.com')
  await page.getByLabel('Calle y número').fill('Calle 4')
  await page.getByLabel('Código postal').fill('42800')
  await expect(page.getByText('Hidalgo', { exact: true })).toBeVisible()
  await expect(page.getByText('Tula', { exact: true })).toBeVisible()
  await expect(page.getByText('Centro', { exact: true })).toBeVisible()
  await expect(page.getByLabel('RFC', { exact: true })).toHaveValue('ASN010101AB1')
  await page.getByRole('button', { name: 'Crear cuenta' }).click()
  await expect(page).toHaveURL(/login$/)
  await expect(page.getByText('Revisa tu correo para confirmar tu cuenta y activar tu taller.')).toBeVisible()
  await page.goto('/confirmar-correo-taller#token=token-sintetico-de-verificacion')
  await expect(page).toHaveURL(/confirmar-correo-taller$/)
  await page.getByLabel('Nueva contraseña', { exact: true }).fill('Nueva123')
  await page.getByLabel('Confirmar contraseña').fill('Nueva123')
  await page.getByRole('button', { name: 'Confirmar correo' }).click()
  await expect(page).toHaveURL(/login$/)
  await expect(page.getByText('Correo confirmado. Solicita a un operador la vinculación de tu autenticador.')).toBeVisible()
  await expect(page.getByLabel('Correo electrónico')).toHaveValue('ana@example.com')
  await expect(page.getByLabel(/RFC del taller/)).toHaveCount(0)
})
