<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api, auth, restore } from '../api'
import ConfirmActionDialog from '../components/ConfirmActionDialog.vue'

const items = ref([]), busy = ref(false), loading = ref(false), dialog = ref(false), confirm = ref(null)
const form = ref(), error = ref(''), formError = ref(''), postalError = ref(''), postalBusy = ref(false), message = ref(''), success = ref(false)
const photo = ref(null), currentPhoto = ref(''), newPhotoPreview = ref('')
const emptyWorkshop = () => ({ id: null, name: '', rfc: '', email: '', street_number: '', postal_code: '', state_id: '', municipality_id: null, colony_id: null })
const data = ref(emptyWorkshop())
const catalog = ref({ estados: [], municipios: [], colonias: [] })
const headers = [
  { title: 'ID', key: 'id' }, { title: 'Nombre', key: 'name' }, { title: 'RFC', key: 'rfc' },
  { title: 'Email', key: 'email' }, { title: 'Estado', key: 'estado' }, { title: 'Municipio', key: 'municipio' },
  { title: 'Status', key: 'status' }, { title: 'Acciones', key: 'actions', sortable: false }
]
const municipalities = computed(() => catalog.value.municipios.filter(item => item.estado_id === data.value.state_id))
const colonies = computed(() => catalog.value.colonias.filter(item => item.municipio_id === data.value.municipality_id))
const selectedPhoto = computed(() => Array.isArray(photo.value) ? photo.value[0] : photo.value)
const preview = computed(() => newPhotoPreview.value || currentPhoto.value)
const canManage = computed(() => ['admin', 'receptionist'].includes(auth.user?.role))
const required = value => !!value || 'Campo obligatorio'
const rfcRule = value => /^[A-ZÑ&]{3,4}[0-9]{2}(0[1-9]|1[0-2])(0[1-9]|[12][0-9]|3[01])[A-Z0-9]{3}$/.test(value.trim().toUpperCase()) || 'RFC de persona física o moral inválido'
let timer, version = 0

function revokePhoto(url) { if (url) URL.revokeObjectURL(url) }
function clearPreviews() {
  revokePhoto(currentPhoto.value); revokePhoto(newPhotoPreview.value)
  currentPhoto.value = ''; newPhotoPreview.value = ''
}
async function fetchPhoto(path) {
  if (!/^\/api\/talleres\/\d+\/foto$/.test(path || '')) return ''
  let response = await fetch(path, { headers: { Authorization: `Bearer ${auth.token}` }, credentials: 'include' })
  if (response.status === 401) { await restore(); response = await fetch(path, { headers: { Authorization: `Bearer ${auth.token}` }, credentials: 'include' }) }
  if (!response.ok) throw Error('No se pudo cargar la foto del taller')
  return URL.createObjectURL(await response.blob())
}
function photoRule() {
  const file = selectedPhoto.value
  if (!file) return true
  if (!['image/jpeg', 'image/png'].includes(file.type) || !/\.(jpe?g|png)$/i.test(file.name)) return 'Selecciona un archivo JPG o PNG'
  return file.size <= 5 * 1024 * 1024 || 'La foto supera los 5 MB'
}
function stateChanged() { data.value.municipality_id = municipalities.value.length === 1 ? municipalities.value[0].id : null; data.value.colony_id = null }
function municipalityChanged() { data.value.colony_id = colonies.value.length === 1 ? colonies.value[0].id : null }
async function load() {
  loading.value = true; error.value = ''
  try { items.value = (await api('/talleres')).items } catch (exception) { error.value = exception.message } finally { loading.value = false }
}
async function lookupPostal(code) {
  const requestVersion = ++version
  postalError.value = ''; postalBusy.value = false
  catalog.value = { estados: [], municipios: [], colonias: [] }
  if (!/^[0-9]{5}$/.test(code)) return
  postalBusy.value = true
  try {
    const response = await api(`/codigos-postales/${code}`)
    if (requestVersion !== version) return
    catalog.value = response
    data.value.state_id = response.estado?.id || ''
    data.value.municipality_id = response.municipio?.id || null
    if (colonies.value.length === 1) data.value.colony_id = colonies.value[0].id
  } catch (exception) { if (requestVersion === version) postalError.value = exception.message }
  finally { if (requestVersion === version) postalBusy.value = false }
}
watch(() => data.value.postal_code, code => {
  clearTimeout(timer)
  timer = setTimeout(() => lookupPostal(code), 350)
})
watch(selectedPhoto, file => {
  revokePhoto(newPhotoPreview.value)
  newPhotoPreview.value = file ? URL.createObjectURL(file) : ''
})
async function openEdit(item) {
  formError.value = ''; photo.value = null; clearPreviews(); catalog.value = { estados: [], municipios: [], colonias: [] }
  busy.value = true
  try {
    const workshop = await api(`/talleres/${item.id}`)
    data.value = { id: workshop.id, name: workshop.name, rfc: workshop.rfc, email: workshop.email, street_number: workshop.street_number,
      postal_code: workshop.codigo_postal, state_id: workshop.state_id, municipality_id: workshop.municipality_id, colony_id: workshop.colony_id }
    if (workshop.photo_url) currentPhoto.value = await fetchPhoto(workshop.photo_url)
    await nextTick()
    await lookupPostal(data.value.postal_code)
    data.value.state_id = workshop.state_id; data.value.municipality_id = workshop.municipality_id; data.value.colony_id = workshop.colony_id
    dialog.value = true
  } catch (exception) { error.value = exception.message } finally { busy.value = false }
}
function closeDialog() { dialog.value = false; formError.value = ''; photo.value = null; clearPreviews(); data.value = emptyWorkshop() }
async function save() {
  if (!(await form.value.validate()).valid) return
  busy.value = true; formError.value = ''
  try {
    const body = new FormData()
    for (const [key, value] of Object.entries(data.value)) if (key !== 'id' && key !== 'rfc') body.append(key, value)
    if (selectedPhoto.value) body.append('photo', selectedPhoto.value)
    await api(`/talleres/${data.value.id}`, 'PUT', body)
    closeDialog(); await load(); message.value = 'Taller actualizado correctamente.'; success.value = true
  } catch (exception) { formError.value = exception.message } finally { busy.value = false }
}
async function changeStatus() {
  if (!confirm.value || busy.value) return
  const { id, status } = confirm.value
  const reactivating = status === 'inactivo'
  const action = reactivating ? 'reactivar' : 'desactivar'
  busy.value = true; error.value = ''
  try {
    await api(`/talleres/${id}/${action}`, 'POST')
    confirm.value = null
    await load()
    message.value = reactivating ? 'Taller reactivado correctamente.' : 'Taller desactivado correctamente.'
    success.value = true
  } catch (exception) {
    confirm.value = null
    error.value = exception.message
  } finally { busy.value = false }
}
onMounted(load)
onBeforeUnmount(() => { clearTimeout(timer); ++version; clearPreviews() })
</script>

<template>
  <v-alert v-if="error" type="error" class="mb-4">{{ error }}</v-alert>
  <v-card class="pa-5">
    <p class="mb-4">Talleres disponibles desde el taller de tu sesión.</p>
    <v-data-table :headers="headers" :items="items" :loading="loading" :items-per-page="10" no-data-text="No hay talleres disponibles">
      <template #item.status="{ item }"><v-chip :color="item.status === 'activo' ? 'primary' : 'grey'" size="small">{{ item.status }}</v-chip></template>
      <template #item.actions="{ item }">
        <v-btn v-if="canManage" variant="text" color="primary" :aria-label="`Actualizar ${item.name}`" @click="openEdit(item)">Actualizar</v-btn>
        <v-btn v-if="canManage && item.status === 'inactivo'" variant="text" color="primary" :aria-label="`Reactivar ${item.name}`" :disabled="busy" @click="confirm = item">Reactivar</v-btn>
        <v-btn v-else-if="canManage" variant="text" color="error" :aria-label="`Desactivar ${item.name}`" :disabled="busy" @click="confirm = item">Desactivar</v-btn>
      </template>
    </v-data-table>
  </v-card>
  <v-dialog v-model="dialog" max-width="780" :persistent="busy">
    <v-card class="pa-6">
      <h2 class="text-h6 mb-5">Actualizar taller</h2>
      <v-alert v-if="formError" type="error" class="mb-4">{{ formError }}</v-alert>
      <v-form ref="form" @submit.prevent="save"><v-row>
        <v-col cols="12"><v-text-field v-model="data.name" label="Nombre completo del taller" maxlength="120" :rules="[value => value.trim().length >= 3 || 'Mínimo tres caracteres']" /></v-col>
        <v-col cols="12" md="6"><v-text-field :model-value="data.rfc" label="RFC" readonly persistent-hint hint="El RFC no se puede modificar." :rules="[required, rfcRule]" /></v-col>
        <v-col cols="12" md="6"><v-text-field v-model="data.email" label="Email de contacto" type="email" :rules="[required, value => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value) || 'Email inválido']" /></v-col>
        <v-col cols="12"><v-text-field v-model="data.street_number" label="Calle y número" maxlength="180" :rules="[value => value.trim().length >= 3 || 'Indica calle y número']" /></v-col>
        <v-col cols="12" md="4"><v-text-field v-model="data.postal_code" label="Código postal" maxlength="5" inputmode="numeric" :loading="postalBusy" :rules="[value => /^[0-9]{5}$/.test(value) || 'Cinco dígitos obligatorios']" /></v-col>
        <v-col cols="12" md="8"><v-alert v-if="postalError" type="warning" variant="tonal">{{ postalError }}</v-alert><p v-else class="text-caption mt-3">El código postal define las opciones de ubicación.</p></v-col>
        <v-col cols="12" md="6"><v-select v-model="data.state_id" :items="catalog.estados" item-title="nombre" item-value="id" label="Estado" :readonly="catalog.estados.length === 1" :disabled="postalBusy || !catalog.estados.length" :rules="[required]" @update:model-value="stateChanged" /></v-col>
        <v-col cols="12" md="6"><v-select v-model="data.municipality_id" :items="municipalities" item-title="nombre" item-value="id" label="Municipio" :readonly="municipalities.length === 1" :disabled="postalBusy || !municipalities.length" :rules="[required]" @update:model-value="municipalityChanged" /></v-col>
        <v-col cols="12"><v-select v-model="data.colony_id" :items="colonies" item-title="nombre" item-value="id" label="Colonia" :disabled="postalBusy || !colonies.length" :rules="[required]" /></v-col>
        <v-col cols="12"><v-file-input v-model="photo" label="Reemplazar foto del taller (JPG o PNG, máximo 5 MB)" accept="image/jpeg,image/png" variant="outlined" show-size :rules="[photoRule]" /></v-col>
        <v-col v-if="preview" cols="12"><v-img :src="preview" alt="Vista previa de la foto del taller" max-height="220" /></v-col>
      </v-row><v-btn color="primary" type="submit" :loading="busy" :disabled="postalBusy || !data.colony_id">Guardar cambios</v-btn><v-btn variant="text" class="ml-2" :disabled="busy" @click="closeDialog">Cancelar</v-btn></v-form>
    </v-card>
  </v-dialog>
  <ConfirmActionDialog :model-value="!!confirm"
    :title="confirm?.status === 'inactivo' ? 'Reactivar taller' : 'Desactivar taller'"
    :message="confirm?.status === 'inactivo' ? `El taller ${confirm.name} volverá a estar activo.` : `El taller ${confirm?.name || ''} quedará inactivo. Sus datos se conservarán.`"
    :confirm-text="confirm?.status === 'inactivo' ? 'Reactivar' : 'Desactivar'"
    :confirm-color="confirm?.status === 'inactivo' ? 'primary' : 'error'"
    :loading="busy" @update:model-value="confirm = null" @confirm="changeStatus" />
  <v-snackbar v-model="success" color="success" timeout="3500">{{ message }}</v-snackbar>
</template>
