<script setup>
import { onMounted, ref } from 'vue'
import { api, auth } from '../api'
import { documentStatusLabel, formatIntake, orderStatusColor, orderVehicle } from '../workOrders'

const orders = ref([]), search = ref(''), page = ref(1), total = ref(0)
const busy = ref(false), error = ref('')
const size = 20
const headers = [
  { title: 'Folio', key: 'folio' }, { title: 'Cliente', key: 'client_name' },
  { title: 'Vehículo', key: 'vehicle' }, { title: 'Ingreso', key: 'intake_at' },
  { title: 'Estado', key: 'status' }, { title: 'Mecánico', key: 'mechanic_name' },
  ...(['admin', 'receptionist'].includes(auth.user?.role) ? [{ title: 'Documentos', key: 'document_status' }] : []),
  { title: 'Acción', key: 'action' }
].map(header => ({ ...header, sortable: false }))

async function load(target = 1) {
  busy.value = true
  error.value = ''
  try {
    const result = await api(`/orders?${new URLSearchParams({ page: target, size, search: search.value.trim() })}`)
    orders.value = result.items
    total.value = result.total
    page.value = target
  } catch (failure) {
    error.value = failure.message
  } finally {
    busy.value = false
  }
}

onMounted(() => load())
</script>

<template>
  <v-alert v-if="error" type="error" class="mb-4">{{ error }}</v-alert>
  <v-card class="pa-5">
    <v-btn v-if="auth.user.role === 'receptionist'" to="/ordenes/nueva" color="primary" prepend-icon="mdi-plus">
      Registrar orden
    </v-btn>
    <v-form class="mt-4" @submit.prevent="load()">
      <v-row align="center">
        <v-col><v-text-field v-model="search" label="Buscar por folio, cliente o vehículo" maxlength="120" hide-details /></v-col>
        <v-col cols="auto"><v-btn type="submit" variant="tonal" :loading="busy">Buscar</v-btn></v-col>
      </v-row>
    </v-form>
    <v-data-table :headers="headers" :items="orders" :loading="busy" :items-per-page="size" hide-default-footer
      no-data-text="No hay órdenes para mostrar" class="mt-4">
      <template #item.vehicle="{ item }">{{ orderVehicle(item) }}</template>
      <template #item.intake_at="{ item }">{{ formatIntake(item.intake_at) }}</template>
      <template #item.status="{ item }"><v-chip size="small" :color="orderStatusColor[item.status]" class="text-capitalize">{{ item.status }}</v-chip></template>
      <template #item.document_status="{ item }">{{ documentStatusLabel[item.document_status] || '—' }}</template>
      <template #item.mechanic_name="{ item }">{{ item.mechanic_name || 'Sin asignar' }}</template>
      <template #item.action="{ item }"><v-btn :to="`/ordenes/${item.id}`" variant="text" size="small">Consultar</v-btn></template>
    </v-data-table>
    <div class="d-flex flex-wrap align-center justify-end ga-2 mt-4">
      <span class="text-caption">{{ total }} órdenes · Página {{ page }}</span>
      <v-btn :disabled="busy || page <= 1" variant="text" @click="load(page - 1)">Anterior</v-btn>
      <v-btn :disabled="busy || page * size >= total" variant="text" @click="load(page + 1)">Siguiente</v-btn>
    </div>
  </v-card>
</template>
