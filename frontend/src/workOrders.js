const intakeFormat = new Intl.DateTimeFormat('es-MX', { dateStyle: 'short', timeStyle: 'short' })
const pesosFormat = new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' })

export const formatIntake = value => intakeFormat.format(new Date(value))
export const orderStatusColor = { activa: 'primary', completada: 'success', cancelada: 'error' }
export const documentStatusLabel = {
  pending_original: 'Original pendiente de emisión',
  pending_signed: 'Documento firmado pendiente',
  archived: 'Documento firmado archivado'
}
export const formatPesos = value => pesosFormat.format(Number(value))

export function conceptCents(value) {
  const normal = String(value ?? '').trim().replace(',', '.')
  if (!/^[0-9]{1,10}(\.[0-9]{1,2})?$/.test(normal)) return null
  const [whole, fraction = ''] = normal.split('.')
  return BigInt(whole) * 100n + BigInt(fraction.padEnd(2, '0'))
}

export function decimalPesos(cents) {
  return `${cents / 100n}.${String(cents % 100n).padStart(2, '0')}`
}

export function localIntake(value = new Date()) {
  const date = new Date(value)
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}

export function orderVehicle(order) {
  return `${order.vehicle_plate} · ${order.vehicle_brand} ${order.vehicle_model}`
}
