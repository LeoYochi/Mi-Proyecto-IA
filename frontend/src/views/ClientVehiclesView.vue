<script setup>
import {onMounted,ref,watch} from 'vue'
import {useRoute} from 'vue-router'
import {api} from '../api'
const route=useRoute(),history=ref(false),items=ref([]),error=ref(''),busy=ref(false)
const page=ref(1), size=ref(20), total=ref(0)
let requestId=0
const headers=[{title:'VIN',key:'vehicle.vin'},{title:'Placa',key:'vehicle.plate'},{title:'Status',key:'vehicle.status'},{title:'Inicio (UTC)',key:'relationship.started_at'},{title:'Fin (UTC)',key:'relationship.ended_at'}]
async function load() {
  const id = ++requestId
  busy.value = true
  error.value = ''
  try {
    const result = await api(`/clients/${route.params.id}/vehicles?history=${history.value}&page=${page.value}&size=${size.value}`)
    if (id === requestId) {
      items.value = result.items
      total.value = result.total ?? result.items.length
    }
  } catch (e) {
    if (id === requestId) error.value = e.message
  } finally {
    if (id === requestId) busy.value = false
  }
}
watch([history,page,size],load);onMounted(load)
</script>
<template><v-alert v-if="error" type="error" class="mb-4">{{error}}</v-alert><v-card class="pa-6"><p>Vehículos del cliente {{route.params.id}}. La relación vigente no tiene fecha de fin.</p><v-switch v-model="history" label="Incluir relaciones históricas" color="primary" @update:model-value="page = 1" /><v-data-table-server v-model:page="page" v-model:items-per-page="size" :headers="headers" :items="items" :items-length="total" :items-per-page-options="[10,20,50,100]" :loading="busy" disable-sort items-per-page-text="Filas por página" page-text="{0}-{1} de {2}" no-data-text="No hay vehículos relacionados"><template #item.vehicle.vin="{item}"><router-link :to="`/vehiculos/${item.vehicle.id}`">{{item.vehicle.vin}}</router-link></template></v-data-table-server></v-card></template>
