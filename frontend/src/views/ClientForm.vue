<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, auth } from '../api'
import VehiclePhotoInput from './VehiclePhotoInput.vue'
import VehicleEditDialog from './VehicleEditDialog.vue'
import ConfirmActionDialog from '../components/ConfirmActionDialog.vue'
import {vehicleBody} from '../vehiclePhoto'
const vehiclePhoto = ref(null)
const duplicates = ref([]), duplicateDialog = ref(false), duplicatesTruncated = ref(false)
const statusOptions = computed(() => auth.user.role === 'admin' ? ['activo','suspendido','inactivo'] : ['activo','suspendido'])
const canUpdateVehicles = computed(() => ['admin','receptionist'].includes(auth.user?.role))
const route = useRoute(), router = useRouter(), form = ref(), vehicleForm = ref()
const editing = !!route.params.id, loaded = ref(!editing), busy = ref(false), vehicleBusy = ref(false), statusBusy = ref(false), error = ref(''), vehicleError = ref(''), message = ref('')
const data = ref({name:'',email:'',phone:'',status:'activo'}), selectedStatus = ref('activo'), statusConfirmation = ref(false), vehicles = ref([])
const vehiclePage = ref(1), vehicleSize = ref(20), vehicleTotal = ref(0), vehiclePageBusy = ref(false)
let vehiclePageRequest = 0
const vehicle = ref({vin:'',plate:'',brand:'',model:'',version:'',year:null,color:'',mileage:null})
const vehicleFieldErrors = ref({vin:[],plate:[]})
const selectedVehicle = ref(null), vehicleEditOpen = ref(false), vehicleUpdated = ref(false), vehicleAssociated = ref(false)
const active = computed(() => loaded.value && data.value.status === 'activo')
const headers = computed(() => [
  {title:'ID',key:'id'}, {title:'VIN',key:'vin'}, {title:'Placa',key:'plate'}, {title:'Marca',key:'brand'},
  {title:'Modelo',key:'model'}, {title:'Versión',key:'version'}, {title:'Año',key:'year'}, {title:'Color',key:'color'}, {title:'Kilometraje',key:'mileage'}, {title:'Status',key:'status'},
  ...(canUpdateVehicles.value ? [{title:'Acciones',key:'actions',sortable:false}] : [])
])
const plateNormalized = value => value.toUpperCase().replace(/[\s-]+/g,'')
const emptyVehicle = () => ({vin:'',plate:'',brand:'',model:'',version:'',year:null,color:'',mileage:null})
function clearVehicleFieldError(field) { vehicleFieldErrors.value[field] = [] }
async function resetVehicleForm() {
  vehicleForm.value?.reset()
  vehicle.value = emptyVehicle()
  vehiclePhoto.value = null
  await nextTick()
  vehicleForm.value?.resetValidation()
}
async function load(refreshClient = true) {
  const id = ++vehiclePageRequest
  vehiclePageBusy.value = true
  try {
    const query = vehiclePage.value === 1 && vehicleSize.value === 20
      ? '' : `?vehicle_page=${vehiclePage.value}&vehicle_size=${vehicleSize.value}`
    const response = await api(`/clients/${route.params.id}${query}`)
    if (id !== vehiclePageRequest) return
    vehicles.value = response.vehicles
    vehicleTotal.value = response.vehicle_total ?? response.vehicles.length
    if (refreshClient) {
      data.value = response
      selectedStatus.value = response.status
      loaded.value = true
    }
  } finally {
    if (id === vehiclePageRequest) vehiclePageBusy.value = false
  }
}
watch([vehiclePage, vehicleSize], async () => {
  try { await load(false) } catch (e) { error.value = e.message }
})
onMounted(async () => { if (editing) { busy.value = true; try { await load() } catch(e) { error.value = e.message } finally { busy.value = false } } })
async function save(confirmed = false) {
  if (!(await form.value.validate()).valid) return
  busy.value = true; error.value = ''; message.value = ''
  try {
    const body = {name:data.value.name, email:data.value.email.trim(), phone:data.value.phone.trim()}
    if (!editing && !confirmed) {
      const check = await api('/clients/duplicates', 'POST', body)
      if (check.matches?.length) {
        duplicates.value = check.matches
        duplicatesTruncated.value = !!check.matches_truncated
        duplicateDialog.value = true
        return
      }
    }
    if (!editing && confirmed) body.confirm_duplicates = true
    const result = await api(editing ? `/clients/${route.params.id}` : '/clients', editing ? 'PUT' : 'POST', body)
    if (!editing) await router.push({ path: `/clientes/${result.id}/editar`, query: route.query.orden === '1' ? { orden: '1' } : {} })
    else { data.value = {...data.value, ...result}; message.value = 'Datos del cliente actualizados.' }
  } catch(e) {
    error.value = e.message
    if (e.details?.code === 'potential_duplicates') {
      duplicates.value = e.details.matches
      duplicatesTruncated.value = !!e.details.matches_truncated
      duplicateDialog.value = true
    }
  } finally { busy.value = false }
}
function requestStatusChange() {
  if (selectedStatus.value !== data.value.status) statusConfirmation.value = true
}
function cancelStatusChange() {
  selectedStatus.value = data.value.status
  statusConfirmation.value = false
}
async function changeStatus() {
  statusConfirmation.value = false
  statusBusy.value = true; error.value = ''; message.value = ''
  try {
    const response = await api(`/clients/${route.params.id}/status`, 'PATCH', {status:selectedStatus.value})
    data.value.status = response.status; message.value = 'Status del cliente actualizado.'
  } catch(e) { error.value = e.message; selectedStatus.value = data.value.status } finally { statusBusy.value = false }
}
async function associate() {
  if (!active.value || !(await vehicleForm.value.validate()).valid) return
  vehicleBusy.value = true; vehicleError.value = ''; message.value = ''; vehicleFieldErrors.value = {vin:[],plate:[]}
  try {
    const body = {
      vin:vehicle.value.vin.trim().toUpperCase(), plate:plateNormalized(vehicle.value.plate),
      brand:vehicle.value.brand.trim(), model:vehicle.value.model.trim(), version:vehicle.value.version.trim(),
      year:vehicle.value.year, color:vehicle.value.color.trim(), mileage:vehicle.value.mileage
    }
    await api(`/clients/${route.params.id}/vehicles`, 'POST', vehicleBody(body,vehiclePhoto.value))
    await load()
    await resetVehicleForm()
    vehicleAssociated.value = true
  } catch(e) {
    vehicleError.value = e.message
    if (e.status === 409 && e.details?.code === 'duplicate_vehicle') {
      vehicleFieldErrors.value = {
        vin: e.details.fields?.vin ? [e.details.fields.vin] : [],
        plate: e.details.fields?.plate ? [e.details.fields.plate] : []
      }
    }
    if (e.status === 403) { try { await load() } catch (_) { /* conserva el error de asociación */ } }
  } finally { vehicleBusy.value = false }
}
function editVehicle(item) { selectedVehicle.value = {...item}; vehicleEditOpen.value = true }
async function onVehicleUpdated() {
  vehicleEditOpen.value = false
  try { await load() } catch(e) { error.value = e.message }
  vehicleUpdated.value = true
}
</script>
<template>
  <v-alert v-if="error" type="error" class="mb-4">{{ error }}</v-alert><v-alert v-if="message" type="success" class="mb-4">{{ message }}</v-alert>
  <v-card class="pa-6 mb-6" :loading="busy">
    <h2 class="text-h6 mb-4">{{ editing ? 'Actualizar datos del cliente' : 'Datos del nuevo cliente' }}</h2>
    <p class="text-medium-emphasis mb-5">{{ editing ? 'Actualiza únicamente nombre y datos de contacto del cliente.' : 'El cliente se registrará activo en el taller de tu sesión.' }}</p>
    <v-form ref="form" @submit.prevent="save()">
      <v-text-field v-model="data.name" label="Nombre completo del cliente" maxlength="120" :rules="[v => v.trim().length >= 2 || 'Mínimo dos caracteres']" />
      <v-text-field v-model="data.email" label="Email del cliente" type="email" :rules="[v => !!v?.trim() || 'Campo obligatorio', v => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v?.trim()) || 'Email inválido']" />
      <v-text-field v-model="data.phone" label="Teléfono del cliente" maxlength="20" :rules="[v => !!v?.trim() || 'Campo obligatorio']" />
      <v-btn color="primary" type="submit" :loading="busy" :disabled="!loaded">{{ editing ? 'Actualizar datos del cliente' : 'Guardar cliente' }}</v-btn>
      <v-btn v-if="route.query.orden === '1' && auth.user.work_orders && auth.user.role === 'receptionist'"
        :to="{ path: '/ordenes/nueva', query: editing ? { cliente: route.params.id } : {} }" variant="text" class="ml-2">Volver a la orden</v-btn>
      <v-btn v-else to="/clientes" variant="text" class="ml-2">Volver a clientes</v-btn>
    </v-form>
  </v-card>
  <template v-if="editing && loaded">
    <v-card class="pa-6 mb-6"><h2 class="text-h6 mb-4">Status del cliente</h2>
      <v-chip class="mb-4" :color="active ? 'primary' : 'warning'">{{ data.status }}</v-chip>
      <v-select v-model="selectedStatus" label="Nuevo status" :items="statusOptions" :disabled="data.status === 'inactivo' && auth.user.role !== 'admin'" />
      <v-btn variant="tonal" :loading="statusBusy" :disabled="selectedStatus === data.status || vehicleBusy || (data.status === 'inactivo' && auth.user.role !== 'admin')" @click="requestStatusChange">Cambiar status</v-btn>
    </v-card>
    <v-card class="pa-6"><h2 class="text-h6 mb-4">Vehículos del cliente</h2>
      <v-btn :to="`/clientes/${route.params.id}/vehiculos`" variant="text" class="mb-4">Consultar vehículos e historial del cliente</v-btn>
      <v-data-table-server v-model:page="vehiclePage" v-model:items-per-page="vehicleSize" :headers="headers" :items="vehicles" :items-length="vehicleTotal"
        :items-per-page-options="[10,20,50,100]" :loading="vehiclePageBusy" disable-sort
        no-data-text="El cliente no tiene vehículos registrados" items-per-page-text="Filas por página" page-text="{0}-{1} de {2}" class="mb-6">
        <template #item.vin="{item}"><router-link :to="`/vehiculos/${item.id}`">{{ item.vin }}</router-link></template>
        <template v-if="canUpdateVehicles" #item.actions="{item}">
          <v-btn variant="text" color="primary" :aria-label="`Actualizar vehículo ${item.plate}`"
            :disabled="item.status !== 'activo'" @click="editVehicle(item)">Actualizar vehículo</v-btn>
        </template>
      </v-data-table-server>
      <v-alert v-if="!active" type="warning" variant="tonal" class="mb-4">El cliente debe estar activo. No se pueden asociar vehículos a clientes suspendidos o inactivos.</v-alert>
      <v-alert v-if="vehicleError" type="error" class="mb-4">{{ vehicleError }}</v-alert>
      <h3 class="text-subtitle-1 font-weight-bold mb-4">Registrar y asociar vehículo</h3>
      <v-form ref="vehicleForm" @submit.prevent="associate">
        <v-text-field v-model="vehicle.vin" label="VIN" maxlength="17" :disabled="!active || statusBusy" :rules="[v => /^[A-HJ-NPR-Z0-9]{17}$/.test(v.trim().toUpperCase()) || '17 caracteres alfanuméricos, sin I, O ni Q']" :error-messages="vehicleFieldErrors.vin" @update:model-value="clearVehicleFieldError('vin')" @blur="vehicle.vin = vehicle.vin.trim().toUpperCase()" />
        <v-text-field v-model="vehicle.plate" label="Placa" :disabled="!active || statusBusy" :rules="[v => /^[A-Z0-9]{3,20}$/.test(plateNormalized(v)) || 'Entre 3 y 20 letras o números']" :error-messages="vehicleFieldErrors.plate" @update:model-value="clearVehicleFieldError('plate')" @blur="vehicle.plate = plateNormalized(vehicle.plate)" />
        <v-text-field v-model="vehicle.brand" label="Marca" maxlength="80" :disabled="!active || statusBusy" :rules="[v => !!v?.trim() || 'Campo obligatorio']" />
        <v-text-field v-model="vehicle.model" label="Modelo" maxlength="80" :disabled="!active || statusBusy" :rules="[v => !!v?.trim() || 'Campo obligatorio']" />
        <v-text-field v-model="vehicle.version" label="Versión" maxlength="80" :disabled="!active || statusBusy" :rules="[v => !!v?.trim() || 'Campo obligatorio']" />
        <v-text-field v-model.number="vehicle.year" label="Año" type="number" min="1886" max="2100" :disabled="!active || statusBusy" :rules="[v => Number.isInteger(Number(v)) && Number(v) >= 1886 && Number(v) <= 2100 || 'Año entre 1886 y 2100']" />
        <v-text-field v-model="vehicle.color" label="Color" maxlength="50" :disabled="!active || statusBusy" :rules="[v => !!v?.trim() || 'Campo obligatorio']" />
        <v-text-field v-model.number="vehicle.mileage" label="Kilometraje" type="number" min="0" max="2000000" :disabled="!active || statusBusy" :rules="[v => v != null && String(v).trim() !== '' && Number.isInteger(Number(v)) && Number(v) >= 0 && Number(v) <= 2000000 || 'Kilometraje entre 0 y 2,000,000']" />
        <VehiclePhotoInput v-model="vehiclePhoto" :disabled="!active || statusBusy || vehicleBusy" />
        <v-btn color="primary" type="submit" :loading="vehicleBusy" :disabled="!active || statusBusy">Asociar vehículo</v-btn>
      </v-form>
    </v-card>
  </template>
  <v-dialog v-model="duplicateDialog" max-width="650" :persistent="busy"><v-card class="pa-6">
    <h2 class="text-h6 mb-4">Cliente potencialmente duplicado</h2>
    <p class="mb-4">El Sistema encontró coincidencias en tu taller. Revisa los datos antes de continuar.</p>
    <v-list><v-list-item v-for="item in duplicates" :key="item.id" :title="`${item.id} · ${item.name}`" :subtitle="`${item.email || ''} · ${item.phone || ''} · Coincide: ${item.reasons.join(', ')}`" /></v-list>
    <p v-if="duplicatesTruncated" class="text-caption mb-2">Se muestran las primeras 100 coincidencias.</p>
    <v-btn color="primary" :loading="busy" @click="duplicateDialog = false; save(true)">Continuar y registrar</v-btn>
    <v-btn variant="text" :disabled="busy" @click="duplicateDialog = false">Cancelar</v-btn>
  </v-card></v-dialog>
  <VehicleEditDialog v-model="vehicleEditOpen" :vehicle="selectedVehicle" @saved="onVehicleUpdated" />
  <ConfirmActionDialog v-model="statusConfirmation" :title="selectedStatus === 'activo' ? 'Activar cliente' : 'Cambiar status del cliente'" :message="selectedStatus === 'activo' ? 'El cliente volverá a estar disponible para nuevas operaciones.' : `El cliente cambiará a status ${selectedStatus}. Sus datos y vehículos se conservarán.`" :confirm-text="selectedStatus === 'activo' ? 'Activar' : 'Confirmar'" :confirm-color="selectedStatus === 'activo' ? 'primary' : 'error'" :loading="statusBusy" @update:model-value="cancelStatusChange" @confirm="changeStatus" />
  <v-snackbar v-model="vehicleAssociated" color="success" timeout="3500">Vehículo registrado y asociado al cliente.</v-snackbar>
  <v-snackbar v-model="vehicleUpdated" color="success" timeout="3500">Vehículo actualizado correctamente.</v-snackbar>
</template>
