<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { api } from '../api'
import WorkshopFields from './WorkshopFields.vue'
const form = ref(), busy = ref(false), postalBusy = ref(false), error = ref(''), photo = ref(null), preview = ref(''), result = ref(null)
const data = ref({ name: '', rfc: '', email: '', street_number: '', postal_code: '', state_id: '', municipality_id: null, colony_id: null })
const selectedPhoto = computed(() => Array.isArray(photo.value) ? photo.value[0] : photo.value)
async function submit() {
  if (!(await form.value.validate()).valid) return
  busy.value = true; error.value = ''
  try {
    const body = new FormData()
    for (const [key, value] of Object.entries(data.value)) body.append(key, key === 'rfc' ? value.trim().toUpperCase() : value)
    body.append('photo', selectedPhoto.value)
    result.value = await api('/talleres', 'POST', body)
    preview.value = URL.createObjectURL(selectedPhoto.value)
  } catch(e) { error.value = e.message } finally { busy.value = false }
}
onBeforeUnmount(() => { if (preview.value) URL.revokeObjectURL(preview.value) })
</script>
<template>
  <v-alert v-if="error" type="error" class="mb-4">{{ error }}</v-alert>
  <v-card v-if="result" class="pa-6">
    <v-alert type="success" class="mb-5">Taller registrado correctamente. ID: {{ result.id }}</v-alert>
    <h2 class="text-h6 mb-3">{{ result.name }}</h2><p>{{ result.rfc }} · {{ result.email }}</p>
    <p class="mt-3">{{ result.street_number }}, {{ result.colonia }}, {{ result.municipio }}, {{ result.estado }}, CP {{ result.codigo_postal }}</p>
    <v-img v-if="preview" :src="preview" alt="Foto del taller registrado" max-height="260" class="mt-5" />
  </v-card>
  <v-card v-else class="pa-6">
    <p class="mb-6">Registra los datos fiscales, el domicilio y la foto. El código postal completa el estado y municipio.</p>
    <v-form ref="form" @submit.prevent="submit">
      <WorkshopFields v-model="data" v-model:photo="photo" v-model:postal-busy="postalBusy" />
      <v-btn color="primary" size="large" type="submit" class="mt-4" :loading="busy" :disabled="postalBusy || !data.colony_id">Registrar taller</v-btn></v-form>
  </v-card>
</template>
