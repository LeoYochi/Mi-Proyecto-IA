<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api'
import { localIntake } from '../workOrders'

const route = useRoute(), router = useRouter()
const form = ref(null), error = ref(''), busy = ref(false)
const search = ref(''), currentSearch = ref(''), clients = ref([]), client = ref(null)
const clientPage = ref(1), clientTotal = ref(0)
const vehicle = ref(null), vehicles = ref([]), vehiclePage = ref(1), vehicleTotal = ref(0)
const size = 20
const intake = ref(localIntake())
const mileage = ref(null), reason = ref(''), observations = ref('')
const fieldsBusy = computed(() => busy.value || !client.value)
const required = value => !!String(value ?? '').trim() || 'Campo obligatorio'
const validMileage = value => (/^[0-9]+$/.test(String(value)) && Number(value) <= 2147483647) || 'Escribe un kilometraje entero válido'
const vehicleLabel = item => `${item.plate} · ${item.brand} ${item.model}`

async function run(action) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try { await action() }
  catch (failure) { error.value = failure.message }
  finally { busy.value = false }
}

function findClients(target = 1) {
  return run(async () => {
    const term = target === 1 ? search.value.trim() : currentSearch.value
    const result = await api(`/clients?${new URLSearchParams({ search: term, page: target, size })}`)
    clients.value = result.items.filter(item => item.status === 'activo')
    clientTotal.value = result.total
    clientPage.value = target
    currentSearch.value = term
  })
}

async function loadVehiclePage(clientId, target) {
  const result = await api(`/clients/${clientId}?vehicle_page=${target}&vehicle_size=${size}`)
  if (result.status !== 'activo') throw new Error('Selecciona un cliente activo.')
  client.value = { id: result.id, name: result.name }
  vehicles.value = result.vehicles.filter(item => item.status === 'activo')
  vehicleTotal.value = result.vehicle_total
  vehiclePage.value = target
}

function selectClient(clientId) {
  client.value = null
  vehicle.value = null
  vehicles.value = []
  if (clientId) return run(() => loadVehiclePage(clientId, 1))
}

function changeVehiclePage(target) {
  vehicle.value = null
  return run(() => loadVehiclePage(client.value.id, target))
}

function save() {
  return run(async () => {
    if (!(await form.value.validate()).valid) return
    const order = await api('/orders', 'POST', {
      client_id: client.value.id, vehicle_id: vehicle.value, intake_at: new Date(intake.value).toISOString(),
      intake_mileage: Number(mileage.value), reason: reason.value.trim(), observations: observations.value.trim()
    })
    await router.push(`/ordenes/${order.id}`)
  })
}

onMounted(() => {
  const id = Number(route.query.cliente)
  if (Number.isSafeInteger(id) && id > 0) selectClient(id)
})
</script>

<template>
  <v-alert v-if="error" type="error" class="mb-4">{{ error }}</v-alert>
  <v-card class="pa-5">
    <v-form :disabled="busy" @submit.prevent="findClients()">
      <v-row align="center">
        <v-col><v-text-field v-model="search" label="Buscar cliente por nombre, correo o teléfono" maxlength="120" hide-details /></v-col>
        <v-col cols="auto"><v-btn type="submit" variant="tonal" :loading="busy">Buscar cliente</v-btn></v-col>
        <v-col cols="auto"><v-btn :to="{ path: '/clientes/nuevo', query: { orden: '1' } }" variant="text">Registrar cliente</v-btn></v-col>
      </v-row>
    </v-form>
    <v-select :model-value="client?.id" :items="client && !clients.some(item => item.id === client.id) ? [client, ...clients] : clients"
      item-title="name" item-value="id" label="Cliente" :disabled="busy" no-data-text="Busca un cliente activo"
      class="mt-4" @update:model-value="selectClient" />
    <div v-if="clientTotal > size" class="d-flex align-center ga-2 mb-4">
      <span class="text-caption">Página {{ clientPage }}</span>
      <v-btn variant="text" :disabled="busy || clientPage <= 1" @click="findClients(clientPage - 1)">Clientes anteriores</v-btn>
      <v-btn variant="text" :disabled="busy || clientPage * size >= clientTotal" @click="findClients(clientPage + 1)">Clientes siguientes</v-btn>
    </div>
    <v-form ref="form" :disabled="fieldsBusy" @submit.prevent="save">
      <v-select v-model="vehicle" :items="vehicles" :item-title="vehicleLabel" item-value="id" label="Vehículo asociado"
        no-data-text="Sin vehículos activos en esta página" :rules="[required]" />
      <div v-if="client" class="d-flex flex-wrap align-center ga-2 mb-4">
        <v-btn :to="{ path: `/clientes/${client.id}/editar`, query: { orden: '1' } }" variant="text">Registrar vehículo para este cliente</v-btn>
        <template v-if="vehicleTotal > size">
          <v-btn variant="text" :disabled="busy || vehiclePage <= 1" @click="changeVehiclePage(vehiclePage - 1)">Vehículos anteriores</v-btn>
          <v-btn variant="text" :disabled="busy || vehiclePage * size >= vehicleTotal" @click="changeVehiclePage(vehiclePage + 1)">Vehículos siguientes</v-btn>
        </template>
      </div>
      <v-row>
        <v-col cols="12" sm="6"><v-text-field v-model="intake" type="datetime-local" label="Fecha y hora de ingreso" :rules="[required]" /></v-col>
        <v-col cols="12" sm="6"><v-text-field v-model="mileage" label="Kilometraje de ingreso" inputmode="numeric" suffix="km" :rules="[validMileage]" /></v-col>
      </v-row>
      <v-textarea v-model="reason" label="Motivo de ingreso" maxlength="1000" :rules="[required]" rows="3" auto-grow />
      <v-textarea v-model="observations" label="Observaciones de recepción" maxlength="2000" rows="2" auto-grow />
      <v-btn type="submit" color="primary" :loading="busy" :disabled="!client || !vehicle">Registrar orden</v-btn>
      <v-btn to="/ordenes" variant="text" class="ml-2">Volver a órdenes</v-btn>
    </v-form>
  </v-card>
</template>
