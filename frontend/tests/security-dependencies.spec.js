import { readFileSync } from 'node:fs'
import { test, expect } from '@playwright/test'

test('Vite está fijado a la versión corregida en el manifiesto y el lockfile', () => {
  const manifest = JSON.parse(readFileSync(new URL('../package.json', import.meta.url), 'utf8'))
  const lock = JSON.parse(readFileSync(new URL('../package-lock.json', import.meta.url), 'utf8'))
  expect(manifest.devDependencies.vite).toBe('6.4.5')
  expect(lock.packages['node_modules/vite'].version).toBe(manifest.devDependencies.vite)
})
