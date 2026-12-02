<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api'
import ConfirmActionDialog from '../components/ConfirmActionDialog.vue'
const roles = ref([]), loading = ref(false), busy = ref(false), dialog = ref(false), confirmation = ref(null), editing = ref(null), form = ref(), error = ref(''), message = ref('')
const data = ref({ name: '', description: '', status: 'activo' })
const headers = [{ title: 'ID', key: 'id' }, { title: 'Nombre', key: 'name' }, { title: 'Descripción', key: 'description' }, { title: 'Status', key: 'status' }, { title: 'Acciones', key: 'actions', sortable: false }]
async function load() { loading.value = true; try { roles.value = (await api('/roles')).roles } catch(e) { error.value = e.message } finally { loading.value = false } }
onMounted(load)
function open(role = null) { editing.value = role; data.value = role ? { name: role.name, description: role.description || '', status: role.status } : { name: '', description: '', status: 'activo' }; error.value = ''; dialog.value = true }
async function save() {
  if (!(await form.value.validate()).valid) return
  if (editing.value && data.value.status !== editing.value.status) {
    confirmation.value = { type: 'status', role: editing.value, targetStatus: data.value.status }
    return
  }
  await persist()
}
async function persist() {
  busy.value = true; error.value = ''; message.value = ''
  try {
    await api(editing.value ? `/roles/${editing.value.id}` : '/roles', editing.value ? 'PUT' : 'POST', editing.value ? data.value : { name: data.value.name, description: data.value.description || null })
    dialog.value = false; message.value = 'Rol guardado correctamente'; await load()
  } catch(e) { error.value = e.message } finally { busy.value = false }
}
async function deactivate() {
  busy.value = true; error.value = ''
  try { await api(`/roles/${confirmation.value.role.id}`, 'DELETE'); confirmation.value = null; message.value = 'Rol marcado como inactivo'; await load() }
  catch(e) { error.value = e.message; confirmation.value = null } finally { busy.value = false }
}
async function confirmAction() {
  if (confirmation.value?.type === 'deactivate') await deactivate()
  else {
    confirmation.value = null
    await persist()
  }
}
function cancelConfirmation() {
  if (confirmation.value?.type === 'status') data.value.status = editing.value.status
  confirmation.value = null
}
</script>
<template>
  <v-alert v-if="error && !dialog" type="error" class="mb-4">{{ error }}</v-alert>
  <v-alert v-if="message" type="success" class="mb-4">{{ message }}</v-alert>
  <v-card class="pa-5">
    <v-row align="center"><v-col><p>Roles de tu taller. Los roles inactivos conservan sus datos y no permiten iniciar sesión.</p></v-col><v-col cols="auto"><v-btn color="primary" prepend-icon="mdi-plus" @click="open()">Crear rol</v-btn></v-col></v-row>
    <v-data-table :headers="headers" :items="roles" :loading="loading" :items-per-page="10" no-data-text="No hay roles registrados" class="mt-4">
      <template #item.description="{ item }">{{ item.description || '—' }}</template>
      <template #item.status="{ item }"><v-chip :color="item.status === 'activo' ? 'primary' : 'grey'" size="small">{{ item.status }}</v-chip></template>
      <template #item.actions="{ item }">
        <v-btn variant="text" icon="mdi-pencil-outline" :aria-label="`Editar ${item.name}`" @click="open(item)" />
        <v-btn variant="text" icon="mdi-delete-outline" color="error" :aria-label="`Desactivar ${item.name}`" :disabled="item.status === 'inactivo' || item.system_code === 'admin'" @click="confirmation = { type: 'deactivate', role: item }" />
      </template>
    </v-data-table>
  </v-card>
  <v-dialog v-model="dialog" max-width="620" :persistent="busy">
    <v-card class="pa-6">
      <h2 class="text-h6 mb-5">{{ editing ? 'Editar rol' : 'Crear rol' }}</h2>
      <v-alert v-if="error" type="error" class="mb-4">{{ error }}</v-alert>
      <v-form ref="form" @submit.prevent="save">
        <v-text-field v-model="data.name" label="Nombre del rol" maxlength="80" :rules="[v => v.trim().length >= 2 || 'Mínimo dos caracteres']" />
        <v-textarea v-model="data.description" label="Descripción (opcional)" maxlength="500" counter="500" variant="outlined" rows="3" />
        <v-select v-if="editing" v-model="data.status" label="Status" :items="['activo','inactivo']" :disabled="editing.system_code === 'admin'" />
        <p v-if="editing?.system_code === 'admin'" class="text-caption mb-4">El rol Administrador debe permanecer activo para gestionar el taller.</p>
        <v-btn color="primary" type="submit" :loading="busy">Guardar rol</v-btn><v-btn variant="text" class="ml-2" :disabled="busy" @click="dialog = false">Cancelar</v-btn>
      </v-form>
    </v-card>
  </v-dialog>
  <ConfirmActionDialog :model-value="!!confirmation" :title="confirmation?.targetStatus === 'activo' ? `Activar ${confirmation?.role.name}` : `Desactivar ${confirmation?.role.name}`" :message="confirmation?.type === 'deactivate' ? 'Se conservará el rol y se cerrarán las sesiones de sus usuarios. Podrás reactivarlo desde la edición.' : confirmation?.targetStatus === 'activo' ? 'El rol volverá a estar disponible para los usuarios autorizados.' : 'El rol quedará inactivo y se cerrarán las sesiones de sus usuarios.'" :confirm-text="confirmation?.targetStatus === 'activo' ? 'Activar' : 'Desactivar'" :confirm-color="confirmation?.targetStatus === 'activo' ? 'primary' : 'error'" :loading="busy" @update:model-value="cancelConfirmation" @confirm="confirmAction" />
</template>
