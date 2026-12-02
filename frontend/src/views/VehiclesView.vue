<script setup>
import {onMounted, ref} from 'vue'
import {api} from '../api'
const items=ref([]), search=ref(''), page=ref(1), total=ref(0), busy=ref(false), error=ref('')
const headers=[{title:'ID',key:'id'},{title:'VIN',key:'vin'},{title:'Placa',key:'plate'},{title:'Marca',key:'brand'},{title:'Modelo',key:'model'},{title:'Versión',key:'version'},{title:'Año',key:'year'},{title:'Color',key:'color'},{title:'Km',key:'mileage'},{title:'Status',key:'status'}]
async function load(){busy.value=true;error.value='';try{const r=await api(`/vehicles?search=${encodeURIComponent(search.value||'')}&page=${page.value}`);items.value=r.items;total.value=r.total}catch(e){error.value=e.message}finally{busy.value=false}}
async function move(delta){page.value+=delta;await load()}
onMounted(load)
</script>
<template>
  <v-alert v-if="error" type="error" class="mb-4">{{error}}</v-alert>
  <v-card class="pa-6"><v-form @submit.prevent="page=1;load()"><v-text-field v-model="search" label="Buscar por VIN, placa, marca o modelo" maxlength="120" /><v-btn type="submit" color="primary" :loading="busy">Consultar vehículos</v-btn></v-form>
    <v-data-table :headers="headers" :items="items" :loading="busy" :items-per-page="20" hide-default-footer no-data-text="No se encontraron vehículos" class="mt-5">
      <template #item.vin="{item}"><router-link :to="`/vehiculos/${item.id}`">{{item.vin}}</router-link></template>
      <template #item.status="{item}"><v-chip :color="item.status==='activo'?'primary':'grey'">{{item.status}}</v-chip></template>
    </v-data-table><div class="d-flex flex-wrap justify-end align-center ga-2 mt-4"><span>{{total}} vehículos · Página {{page}}</span><v-btn :disabled="page===1||busy" @click="move(-1)" variant="text">Anterior</v-btn><v-btn :disabled="page*20>=total||busy" @click="move(1)" variant="text">Siguiente</v-btn></div>
  </v-card>
</template>
