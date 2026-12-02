export const roles = [
  { title: 'Administrador del taller', value: 'admin' }, { title: 'Recepcionista', value: 'receptionist' },
  { title: 'Asesor de servicio', value: 'advisor' }, { title: 'Técnico', value: 'technician' }, { title: 'Cliente', value: 'client' }
]
export const roleName = id => roles.find(r => r.value === id)?.title || 'Sistema'
