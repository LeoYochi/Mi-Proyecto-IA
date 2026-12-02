<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api } from '../api'

const props = defineProps({
  optionalPhoto: Boolean,
  postalPath: { type: String, default: '/codigos-postales' },
  errors: { type: Object, default: () => ({}) }
})
const data = defineModel({ required: true })
const photo = defineModel('photo')
const postalBusy = defineModel('postalBusy', { default: false })
const postalError = ref(''), preview = ref('')
const catalog = ref({ estados: [], municipios: [], colonias: [] })
const municipalities = computed(() => catalog.value.municipios.filter(m => m.estado_id === data.value.state_id))
const colonies = computed(() => catalog.value.colonias.filter(c => c.municipio_id === data.value.municipality_id))
const selectedPhoto = computed(() => Array.isArray(photo.value) ? photo.value[0] : photo.value)
const required = v => !!v || 'Campo obligatorio'
const rfcRule = v => /^[A-ZÑ&]{3,4}[0-9]{2}(0[1-9]|1[0-2])(0[1-9]|[12][0-9]|3[01])[A-Z0-9]{3}$/.test(v.trim().toUpperCase()) || 'RFC de persona física o moral inválido'
let timer, version = 0
watch(() => data.value.postal_code, code => {
  clearTimeout(timer); const requestVersion = ++version
  postalError.value = ''; postalBusy.value = false; data.value.state_id = ''; data.value.municipality_id = null; data.value.colony_id = null
  catalog.value = { estados: [], municipios: [], colonias: [] }
  if (!/^[0-9]{5}$/.test(code)) return
  postalBusy.value = true
  timer = setTimeout(async () => {
    try {
      const response = await api(`${props.postalPath}/${code}`)
      if (requestVersion !== version) return
      catalog.value = response
      data.value.state_id = response.estado?.id || ''
      data.value.municipality_id = response.municipio?.id || null
      if (colonies.value.length === 1) data.value.colony_id = colonies.value[0].id
    } catch(e) { if (requestVersion === version) postalError.value = e.message }
    finally { if (requestVersion === version) postalBusy.value = false }
  }, 350)
}, { immediate: true })
watch(selectedPhoto, file => { if (preview.value) URL.revokeObjectURL(preview.value); preview.value = file ? URL.createObjectURL(file) : '' })
function stateChanged() { data.value.municipality_id = municipalities.value.length === 1 ? municipalities.value[0].id : null; data.value.colony_id = null }
function municipalityChanged() { data.value.colony_id = colonies.value.length === 1 ? colonies.value[0].id : null }
function photoRule() {
  const file = selectedPhoto.value
  if (!file) return props.optionalPhoto || 'Selecciona la foto del taller'
  if (!['image/jpeg','image/png'].includes(file.type) || !/\.(jpe?g|png)$/i.test(file.name)) return 'Selecciona un archivo JPG o PNG'
  return file.size <= 5 * 1024 * 1024 || 'La foto supera los 5 MB'
}
onBeforeUnmount(() => { clearTimeout(timer); ++version; if (preview.value) URL.revokeObjectURL(preview.value) })
</script>

<template>
  <v-row>
      <v-col cols="12"><v-text-field v-model="data.name" :error-messages="errors.name" label="Nombre completo del taller" maxlength="120" :rules="[v => v.trim().length >= 3 || 'Mínimo tres caracteres']" /></v-col>
      <v-col cols="12" md="6"><v-text-field v-model="data.rfc" :error-messages="errors.rfc" label="RFC" maxlength="13" :rules="[required, rfcRule]" @blur="data.rfc = data.rfc.trim().toUpperCase()" /></v-col>
      <v-col cols="12" md="6"><v-text-field v-model="data.email" :error-messages="errors.email" label="Email de contacto" type="email" :rules="[required, v => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v) || 'Email inválido']" /></v-col>
      <v-col cols="12"><v-text-field v-model="data.street_number" :error-messages="errors.street_number" label="Calle y número" maxlength="180" :rules="[v => v.trim().length >= 3 || 'Indica calle y número']" /></v-col>
      <v-col cols="12" md="4"><v-text-field v-model="data.postal_code" :error-messages="errors.postal_code" label="Código postal" maxlength="5" inputmode="numeric" :loading="postalBusy" :rules="[v => /^[0-9]{5}$/.test(v) || 'Cinco dígitos obligatorios']" /></v-col>
      <v-col cols="12" md="8"><v-alert v-if="postalError" type="warning" variant="tonal">{{ postalError }}</v-alert><p v-else class="text-caption mt-3">Escribe los cinco dígitos para consultar las colonias disponibles.</p></v-col>
      <v-col cols="12" md="6"><v-select v-model="data.state_id" :error-messages="errors.state_id" :items="catalog.estados" item-title="nombre" item-value="id" label="Estado" :readonly="catalog.estados.length === 1" :disabled="postalBusy || !catalog.estados.length" :rules="[required]" @update:model-value="stateChanged" /></v-col>
      <v-col cols="12" md="6"><v-select v-model="data.municipality_id" :error-messages="errors.municipality_id" :items="municipalities" item-title="nombre" item-value="id" label="Municipio" :readonly="municipalities.length === 1" :disabled="postalBusy || !municipalities.length" :rules="[required]" @update:model-value="municipalityChanged" /></v-col>
      <v-col cols="12"><v-select v-model="data.colony_id" :error-messages="errors.colony_id" :items="colonies" item-title="nombre" item-value="id" label="Colonia" :disabled="postalBusy || !colonies.length" :rules="[required]" /></v-col>
      <v-col cols="12"><v-file-input v-model="photo" :label="optionalPhoto ? 'Foto opcional (JPG o PNG, máximo 5 MB)' : 'Foto del taller (JPG o PNG, máximo 5 MB)'" accept="image/jpeg,image/png" variant="outlined" show-size :rules="[photoRule]" /></v-col>
      <v-col v-if="preview" cols="12"><v-img :src="preview" alt="Vista previa de la foto del taller" max-height="220" /></v-col>
  </v-row>
</template>
