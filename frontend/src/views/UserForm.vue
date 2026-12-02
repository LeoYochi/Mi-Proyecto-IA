<script setup>
import {passwordPolicy,passwordMessage,passwordRule,passwordCounter} from '../passwordPolicy'
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, auth, clearAuth } from '../api'
import ConfirmActionDialog from '../components/ConfirmActionDialog.vue'
const roles = ref([])
const route = useRoute(), router = useRouter(), form = ref(), busy = ref(false), error = ref(''), confirmation = ref(false), originalActive = ref(true)
const editing = !!route.params.id
const data = ref({ name: '', email: '', role: 'technician', active: true, password: '' })
const required = v => !!v?.trim() || 'Campo obligatorio'
onMounted(async () => {
  busy.value = true
  try {
    const catalog = await api('/roles')
    roles.value = catalog.roles.filter(r => r.status === 'activo' && r.system_code !== 'system').map(r => ({title: r.name, value: r.id}))
    if (editing) { data.value = await api(`/users/${route.params.id}`); data.value.role = data.value.role_id; data.value.password = ''; originalActive.value = data.value.active }
    else data.value.role = catalog.roles.find(r => r.system_code === 'technician')?.id || ''
  } catch(e) { error.value = e.message } finally { busy.value = false }
})
async function save() {
  if (!(await form.value.validate()).valid) return
  if (editing && data.value.active !== originalActive.value) { confirmation.value = true; return }
  await persist()
}
async function persist() {
  busy.value = true; error.value = ''
  try {
    const body = { name: data.value.name, email: data.value.email, role: data.value.role, active: data.value.active }
    if (editing && data.value.password) body.password = data.value.password
    const result = await api(editing ? `/users/${route.params.id}` : '/users', editing ? 'PUT' : 'POST', editing ? body : { ...body, password: data.value.password })
    if (result.id === auth.user.id) { clearAuth(); await router.push('/login') } else await router.push('/usuarios')
  } catch(e) { error.value = e.message } finally { busy.value = false }
}
function cancelConfirmation() { data.value.active = originalActive.value; confirmation.value = false }
async function confirmStatusChange() { confirmation.value = false; await persist() }
</script>
<template>
  <v-card class="pa-6" max-width="720">
    <v-alert v-if="error" type="error" class="mb-4">{{ error }}</v-alert>
    <p class="mb-6 text-medium-emphasis">El usuario se asociará al taller de tu sesión. El correo debe ser único dentro del taller.</p>
    <v-form ref="form" @submit.prevent="save">
      <v-text-field v-model="data.name" label="Nombre completo" :rules="[required, v => v.trim().length >= 2 || 'Mínimo 2 caracteres']" maxlength="120" />
      <v-text-field v-model="data.email" label="Correo electrónico" type="email" :rules="[required]" />
      <v-select v-model="data.role" label="Rol" :items="roles" :rules="[required]" />
      <v-text-field v-model="data.password" :label="editing ? 'Nueva contraseña (opcional)' : 'Contraseña inicial'" type="password" autocomplete="new-password" :counter="passwordPolicy.maxLength" persistent-counter :counter-value="passwordCounter" :hint="passwordMessage" persistent-hint :rules="[v => (editing && !v) || passwordRule(v)]" />
      <v-switch v-model="data.active" label="Usuario activo" color="primary" />
      <v-alert v-if="editing" type="info" variant="tonal" class="mb-5">Los cambios de correo, rol o estado cerrarán las sesiones del usuario.</v-alert>
      <v-btn color="primary" type="submit" :loading="busy">Guardar usuario</v-btn><v-btn to="/usuarios" variant="text" class="ml-3">Cancelar</v-btn>
    </v-form>
  </v-card>
  <ConfirmActionDialog v-model="confirmation" :title="data.active ? 'Activar usuario' : 'Desactivar usuario'" :message="data.active ? 'El usuario podrá volver a iniciar sesión.' : 'El usuario no podrá iniciar sesión y sus sesiones activas se cerrarán.'" :confirm-text="data.active ? 'Activar' : 'Desactivar'" :confirm-color="data.active ? 'primary' : 'error'" :loading="busy" @update:model-value="cancelConfirmation" @confirm="confirmStatusChange" />
</template>

