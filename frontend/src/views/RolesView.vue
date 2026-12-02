<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api'
const roles = ref([]), catalog = ref([]), error = ref(''), message = ref(''), busy = ref('')
onMounted(async () => { try { const data = await api('/roles'); roles.value = data.roles; catalog.value = data.catalog } catch(e) { error.value = e.message } })
async function save(role) { busy.value = role.id; error.value = ''; message.value = ''; try { await api(`/roles/${role.id}/permissions`, 'PUT', { permissions: role.permissions }); message.value = `Permisos de ${role.name} guardados` } catch(e) { error.value = e.message } finally { busy.value = '' } }
</script>
<template>
  <v-alert v-if="error" type="error" class="mb-4">{{ error }}</v-alert><v-alert v-if="message" type="success" class="mb-4">{{ message }}</v-alert>
  <p class="mb-6">Los permisos disponibles dependen del rol y se aplican dentro de este taller.</p>
  <v-row><v-col v-for="role in roles" :key="role.id" cols="12" md="6"><v-card class="pa-6">
    <h2 class="text-h6 mb-3">{{ role.name }}</h2>
    <v-chip v-if="role.system_code === 'system'" variant="tonal" class="mb-4">Reservado para procesos internos</v-chip>
    <v-select v-model="role.permissions" :items="role.allowed_permissions || catalog" label="Permisos" multiple chips :disabled="['admin', 'system'].includes(role.system_code) || role.status === 'inactivo'" />
    <v-btn v-if="!['admin', 'system'].includes(role.system_code) && role.status === 'activo'" color="primary" @click="save(role)" :loading="busy === role.id">Guardar permisos</v-btn>
    <p v-else class="text-caption">{{ role.status === 'inactivo' ? 'Rol inactivo.' : role.system_code === 'admin' ? 'Permisos administrativos fijos para conservar la gestión del taller.' : 'Sin sesión interactiva. Integraciones fuera del alcance de M01.' }}</p>
  </v-card></v-col></v-row>
</template>
