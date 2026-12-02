<script setup>
import { ref } from 'vue'
import { api } from '../api'
import { roleName } from '../roles'
const items = ref([]), total = ref(0), page = ref(1), q = ref(''), busy = ref(false), error = ref('')
const headers = [{ title: 'Nombre', key: 'name' }, { title: 'Correo', key: 'email' }, { title: 'Rol', key: 'role' }, { title: 'Estado', key: 'active' }, { title: '', key: 'actions', sortable: false }]
async function load() {
  busy.value = true; error.value = ''
  try { const result = await api(`/users?page=${page.value}&size=10&q=${encodeURIComponent(q.value)}`); items.value = result.items; total.value = result.total }
  catch (e) { error.value = e.message } finally { busy.value = false }
}
function search() { page.value = 1; load() }
</script>
<template>
  <v-alert v-if="error" type="error" class="mb-4">{{ error }}</v-alert>
  <v-card class="pa-5">
    <v-row align="center"><v-col cols="12" md="8"><p class="text-body-1 mb-4">Personas con acceso a tu taller</p><v-text-field v-model="q" label="Buscar por nombre o correo" prepend-inner-icon="mdi-magnify" hide-details @keyup.enter="search" /></v-col>
      <v-col cols="6" md="2"><v-btn variant="tonal" @click="search" :disabled="busy">Buscar</v-btn></v-col>
      <v-col cols="6" md="2"><v-btn to="/usuarios/nuevo" color="primary" prepend-icon="mdi-plus">Nuevo</v-btn></v-col></v-row>
    <v-data-table-server v-model:page="page" :headers="headers" :items="items" :items-length="total" :items-per-page="10" :items-per-page-options="[10]" :loading="busy" @update:options="load" class="mt-6" no-data-text="No hay usuarios para esta búsqueda" loading-text="Cargando usuarios…">
      <template #item.role="{ item }">{{ item.role_name || roleName(item.role) }}</template>
      <template #item.active="{ item }"><v-chip :color="item.active ? 'primary' : 'grey'" size="small">{{ item.active ? 'Activo' : 'Inactivo' }}</v-chip></template>
      <template #item.actions="{ item }"><v-btn :to="`/usuarios/${item.id}/editar`" variant="text" icon="mdi-pencil-outline" :aria-label="`Editar a ${item.name}`" /></template>
    </v-data-table-server>
  </v-card>
</template>
