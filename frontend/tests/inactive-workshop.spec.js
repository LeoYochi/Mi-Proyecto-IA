import { test, expect } from '@playwright/test'

test('el administrador reactiva su taller desde la sesión restringida con confirmación', async ({ page }) => {
  const user = { id: 1, name: 'Ana Reyes', email: 'ana@example.com', role: 'admin', workshop_id: 2, workshop_status: 'inactivo' }
  await page.route('**/api/auth/refresh', route => route.fulfill({ status: 401 }))
  await page.route('**/api/auth/login', route => route.fulfill({ json: { challenge: 'desafio-sintetico', workshops: [] } }))
  await page.route('**/api/auth/login/verify', route => route.fulfill({ json: { access_token: 'test', user } }))
  await page.route('**/api/me/sessions', route => route.fulfill({ json: [] }))
  let requests = 0
  await page.route('**/api/talleres/2/reactivar', route => {
    requests++
    expect(route.request().method()).toBe('POST')
    return route.fulfill({ json: { id: 2, status: 'activo' } })
  })
  await page.goto('/login')
  await page.getByLabel('Correo electrónico').fill(user.email)
  await page.getByLabel('Contraseña', { exact: true }).fill('Clave123')
  await page.getByRole('button', { name: 'Iniciar sesión' }).click()
  await page.getByLabel('Código de Google Authenticator').fill('012345')
  await page.getByRole('button', { name: 'Verificar código' }).click()
  await expect(page).toHaveURL(/perfil$/)
  await expect(page.getByRole('button', { name: 'Actualizar contraseña' })).toHaveCount(0)
  await page.getByRole('button', { name: 'Reactivar mi taller' }).click()
  expect(requests).toBe(0)
  await page.getByRole('dialog').getByRole('button', { name: 'Reactivar', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Actualizar contraseña' })).toBeVisible()
  expect(requests).toBe(1)
})
