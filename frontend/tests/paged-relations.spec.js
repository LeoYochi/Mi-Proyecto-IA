import { test, expect } from '@playwright/test'

test('la lista de vehículos del cliente consulta la siguiente página en la API', async ({ page }) => {
  const user = { id: 1, name: 'Administrador', role: 'admin', workshop_id: 1 }
  await page.route('**/api/auth/refresh', route => route.fulfill({ json: { access_token: 'test', user } }))
  await page.route('**/api/clients/7/vehicles?**', route => {
    const query = new URL(route.request().url()).searchParams
    const number = Number(query.get('page'))
    expect(query.get('size')).toBe('20')
    return route.fulfill({ json: {
      items: [{ vehicle: { id: number, plate: number === 1 ? 'PAGE01' : 'PAGE02' }, relationship: {} }],
      page: number, size: 20, total: 21
    } })
  })
  await page.goto('/clientes/7/vehiculos')
  await expect(page.getByRole('cell', { name: 'PAGE01' })).toBeVisible()
  await page.getByRole('button', { name: 'Next page' }).click()
  await expect(page.getByRole('cell', { name: 'PAGE02' })).toBeVisible()
  await expect(page.getByRole('cell', { name: 'PAGE01' })).toHaveCount(0)
})
