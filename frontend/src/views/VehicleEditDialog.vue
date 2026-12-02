<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { api } from '../api'
import { vehicleBody, fetchVehiclePhoto } from '../vehiclePhoto'
import VehiclePhotoInput from './VehiclePhotoInput.vue'

const props = defineProps({ modelValue: Boolean, vehicle: { type: Object, default: null } })
const emit = defineEmits(['update:modelValue', 'saved'])
const form = ref(null), busy = ref(false), error = ref(''), data = ref({}), photo = ref(null)
const fieldErrors = ref({}), currentPhoto = ref('')
let previewGeneration = 0
const platePattern = /^[A-Z0-9]{3,20}$/
const plateNormalized = value => (value || '').toUpperCase().replace(/[\s-]+/g, '')
const requiredTextRule = value => !!value?.trim() || 'Campo obligatorio'
const textLengthRule = value => value.trim().length <= 80 || 'Máximo 80 caracteres'
const yearRule = value => Number.isInteger(Number(value)) && Number(value) >= 1886 && Number(value) <= 2100 || 'Año entre 1886 y 2100'

function setVehicle(vehicle) {
  data.value = {
    vin: vehicle.vin || '', plate: vehicle.plate || '', brand: vehicle.brand || '',
    model: vehicle.model || '', version: vehicle.version || '', year: vehicle.year ?? null,
    color: vehicle.color || '', mileage: vehicle.mileage ?? null
  }
  photo.value = null
  fieldErrors.value = {}
  error.value = ''
  form.value?.resetValidation()
}

function applyServerErrors(exception) {
  const details = exception.details
  if (details?.field && ['plate', 'brand', 'model', 'version', 'year', 'color', 'mileage'].includes(details.field)) {
    fieldErrors.value[details.field] = [details.message || exception.message]
    return
  }
  const errors = details?.errors || []
  for (const item of errors) {
    const key = item.loc?.at(-1)
    if (['plate', 'brand', 'model', 'version', 'year', 'color', 'mileage'].includes(key)) {
      fieldErrors.value[key] = [...(fieldErrors.value[key] || []), item.msg]
    }
  }
  if (!Object.keys(fieldErrors.value).length) error.value = exception.message
}

async function save() {
  fieldErrors.value = {}; error.value = ''
  if (!(await form.value.validate()).valid) return
  busy.value = true
  try {
    const body = {
      plate: plateNormalized(data.value.plate),
      brand: data.value.brand.trim(),
      model: data.value.model.trim(), version: data.value.version.trim(), year: data.value.year,
      color: data.value.color.trim(), mileage: data.value.mileage
    }
    const result = await api(`/vehicles/${props.vehicle.id}`, 'PUT', vehicleBody(body, photo.value))
    emit('saved', result)
  } catch (exception) {
    applyServerErrors(exception)
  } finally {
    busy.value = false
  }
}

watch(() => [props.modelValue, props.vehicle], async ([open, vehicle]) => {
  const generation = ++previewGeneration
  if (currentPhoto.value) URL.revokeObjectURL(currentPhoto.value)
  currentPhoto.value = ''
  if (!open || !vehicle) return
  setVehicle(vehicle)
  if (vehicle.foto_url) {
    try {
      const url = await fetchVehiclePhoto(vehicle.foto_url)
      if (generation === previewGeneration) currentPhoto.value = url
      else URL.revokeObjectURL(url)
    } catch {
      // La sustitución de la foto sigue disponible aunque la previsualización falle.
    }
  }
}, { immediate: true })

onBeforeUnmount(() => {
  previewGeneration++
  if (currentPhoto.value) URL.revokeObjectURL(currentPhoto.value)
})
</script>

<template>
  <v-dialog :model-value="props.modelValue" max-width="720" :persistent="busy" @update:model-value="emit('update:modelValue', $event)">
    <v-card class="pa-6">
      <h2 id="vehicle-edit-title" class="text-h6 mb-2">Actualizar vehículo</h2>
      <p v-if="props.vehicle" class="text-medium-emphasis mb-5">Vehículo {{ props.vehicle.id }} asociado al cliente.</p>
      <v-alert v-if="error" type="error" class="mb-4">{{ error }}</v-alert>
      <v-img v-if="currentPhoto" :src="currentPhoto" alt="Foto actual del vehículo" height="200" max-height="220" class="mb-4" />
      <v-form ref="form" @submit.prevent="save">
        <v-text-field :model-value="data.vin" label="VIN" readonly persistent-hint hint="El VIN es un identificador inmutable." />
        <v-text-field v-model="data.plate" label="Placa" maxlength="24" autocomplete="off"
          :rules="[v => !!plateNormalized(v) || 'La placa es obligatoria', v => platePattern.test(plateNormalized(v)) || 'Entre 3 y 20 letras o números; se omiten espacios y guiones']"
          :error="!!fieldErrors.plate?.length" :error-messages="fieldErrors.plate" :disabled="busy" @blur="data.plate = plateNormalized(data.plate); fieldErrors.plate = []" />
        <v-text-field v-model="data.brand" label="Marca" maxlength="80" counter="80" :rules="[requiredTextRule, textLengthRule]"
          :error="!!fieldErrors.brand?.length" :error-messages="fieldErrors.brand" :disabled="busy" @update:model-value="fieldErrors.brand = []" />
        <v-text-field v-model="data.model" label="Modelo" maxlength="80" counter="80" :rules="[requiredTextRule, textLengthRule]"
          :error="!!fieldErrors.model?.length" :error-messages="fieldErrors.model" :disabled="busy" @update:model-value="fieldErrors.model = []" />
        <v-text-field v-model="data.version" label="Versión" maxlength="80" counter="80" :rules="[requiredTextRule, textLengthRule]"
          :error="!!fieldErrors.version?.length" :error-messages="fieldErrors.version" :disabled="busy" @update:model-value="fieldErrors.version = []" />
        <v-text-field v-model.number="data.year" label="Año" type="number" min="1886" max="2100" :rules="[yearRule]"
          :error="!!fieldErrors.year?.length" :error-messages="fieldErrors.year" :disabled="busy" @blur="fieldErrors.year = []" />
        <v-text-field v-model="data.color" label="Color" maxlength="50" counter="50" :rules="[requiredTextRule]"
          :error="!!fieldErrors.color?.length" :error-messages="fieldErrors.color" :disabled="busy" @update:model-value="fieldErrors.color = []" />
        <v-text-field v-model.number="data.mileage" label="Kilometraje" type="number" min="0" max="2000000" :rules="[v => v != null && String(v).trim() !== '' && Number.isInteger(Number(v)) && Number(v) >= 0 && Number(v) <= 2000000 || 'Kilometraje entre 0 y 2,000,000']"
          :error="!!fieldErrors.mileage?.length" :error-messages="fieldErrors.mileage" :disabled="busy" @blur="fieldErrors.mileage = []" />
        <VehiclePhotoInput v-model="photo" :disabled="busy" />
        <div class="d-flex flex-wrap ga-2 mt-4">
          <v-btn color="primary" type="submit" :loading="busy">Guardar cambios</v-btn>
          <v-btn variant="text" :disabled="busy" @click="emit('update:modelValue', false)">Cancelar</v-btn>
        </div>
      </v-form>
    </v-card>
  </v-dialog>
</template>
