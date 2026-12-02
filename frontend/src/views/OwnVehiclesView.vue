<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api'

const items = ref([]), page = ref(1), total = ref(0), busy = ref(false), error = ref('')
const size = 20
const headers = [
  { title: 'VIN', key: 'vin' }, { title: 'VIN del sistema', key: 'system_vin' },
  { title: 'Placa', key: 'plate' }, { title: 'Marca', key: 'brand' },
  { title: 'Modelo', key: 'model' }, { title: 'Versión', key: 'version' },
  { title: 'Año', key: 'year' }, { title: 'Color', key: 'color' },
  { title: 'Km', key: 'mileage' }, { title: 'Status', key: 'status' }
]

async function load(targetPage = 1) {
  busy.value = true
  error.value = ''
  try {
    const result = await api(`/me/vehicles?page=${targetPage}&size=${size}`)
    items.value = result.items
    total.value = result.total
    page.value = result.page
  } catch (exception) {
    error.value = exception.message
  } finally {
    busy.value = false
  }
}
onMounted(load)
</script>

<template>
  <v-alert v-if="error" type="error" class="mb-4">{{ error }}</v-alert>
  <v-card class="pa-6">
    <v-data-table :headers="headers" :items="items" :loading="busy" :items-per-page="size"
      hide-default-footer no-data-text="No tienes vehículos asociados">
      <template #item.status="{ item }">
        <v-chip :color="item.status === 'activo' ? 'primary' : 'grey'">{{ item.status }}</v-chip>
      </template>
    </v-data-table>
    <div v-if="total > size" class="d-flex flex-wrap justify-end align-center ga-2 mt-4">
      <span>{{ total }} vehículos · Página {{ page }}</span>
      <v-btn variant="text" :disabled="page === 1 || busy" @click="load(page - 1)">Anterior</v-btn>
      <v-btn variant="text" :disabled="page * size >= total || busy" @click="load(page + 1)">Siguiente</v-btn>
    </div>
  </v-card>
</template>
