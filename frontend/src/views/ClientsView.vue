<script setup>
import { onMounted, ref } from 'vue'
import { api, auth } from '../api'
import ConfirmActionDialog from '../components/ConfirmActionDialog.vue'
const items = ref([]), total = ref(0), page = ref(1), search = ref(''), busy = ref(false), error = ref(''), message = ref(''), pending = ref(null)
const headers = [{title:'ID',key:'id'},{title:'Nombre',key:'name'},{title:'Email',key:'email'},{title:'Teléfono',key:'phone'},{title:'Status',key:'status'},{title:'Acciones',key:'actions',sortable:false}]
async function load() {
  busy.value = true; error.value = ''
  try { const data = await api(`/clients?page=${page.value}&size=20&search=${encodeURIComponent(search.value)}`); items.value = data.items; total.value = data.total }
  catch(e) { error.value = e.message } finally { busy.value = false }
}
async function deactivate() {
  busy.value = true; error.value = ''
  try { await api(`/clients/${pending.value.id}/desactivar`, 'POST'); pending.value = null; message.value = 'Cliente desactivado. Sus datos y vehículos se conservaron.'; await load() }
  catch(e) { error.value = e.message } finally { busy.value = false }
}
async function changePage(delta) { page.value += delta; await load() }
onMounted(load)
</script>
<template>
  <v-alert v-if="error" type="error" class="mb-4">{{ error }}</v-alert>
  <v-alert v-if="message" type="success" class="mb-4">{{ message }}</v-alert>
  <v-card class="pa-5">
    <v-row align="center"><v-col><p>Clientes del taller de tu sesión.</p></v-col><v-col cols="auto"><v-btn color="primary" to="/clientes/nuevo" prepend-icon="mdi-plus">Crear cliente</v-btn></v-col></v-row>
    <v-form class="mt-4" @submit.prevent="page = 1; load()"><v-row align="center"><v-col><v-text-field v-model="search" label="Buscar por nombre, email o teléfono" maxlength="120" hide-details clearable @click:clear="search = ''" /></v-col><v-col cols="auto"><v-btn type="submit" variant="tonal" :loading="busy">Buscar</v-btn></v-col></v-row></v-form>
    <v-data-table :headers="headers" :items="items" :loading="busy" :items-per-page="20" hide-default-footer no-data-text="No hay clientes registrados" class="mt-5">
      <template #item.status="{item}"><v-chip :color="item.status === 'activo' ? 'primary' : item.status === 'suspendido' ? 'warning' : 'grey'" size="small">{{ item.status }}</v-chip></template>
      <template #item.actions="{item}">
        <v-btn :to="`/clientes/${item.id}/editar`" variant="text" size="small">Actualizar datos del cliente</v-btn>
        <v-btn v-if="auth.user.role === 'admin'" icon="mdi-account-off-outline" variant="text" color="error" :aria-label="`Desactivar ${item.name}`" :disabled="item.status === 'inactivo'" @click="pending = item" />
      </template>
    </v-data-table>
    <div class="d-flex align-center justify-end ga-3 mt-4"><span class="text-caption">{{ total }} clientes · Página {{ page }}</span><v-btn :disabled="busy || page <= 1" variant="text" @click="changePage(-1)">Anterior</v-btn><v-btn :disabled="busy || page * 20 >= total" variant="text" @click="changePage(1)">Siguiente</v-btn></div>
  </v-card>
  <ConfirmActionDialog :model-value="!!pending" title="Desactivar cliente" :message="`El cliente ${pending?.name || ''} pasará a inactivo. Su registro y sus vehículos se conservarán.`" confirm-text="Desactivar cliente" confirm-color="error" :loading="busy" @update:model-value="pending = null" @confirm="deactivate" />
</template>

