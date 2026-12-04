<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api, apiBlob } from '../api'
import { formatIntake } from '../workOrders'
import ConfirmActionDialog from '../components/ConfirmActionDialog.vue'

const props = defineProps({ orderId: { type: Number, required: true }, editable: Boolean })
const emit = defineEmits(['changed'])
const files = ref([]), previews = ref([]), gallery = ref([]), selected = ref(null), pending = ref(null)
const page = ref(1), total = ref(0), busy = ref(false), error = ref('')
const size = 12
const endpoint = `/orders/${props.orderId}/evidence`
let alive = true

function release(images) {
  for (const image of images) if (image.url) URL.revokeObjectURL(image.url)
}

watch(files, selection => {
  release(previews.value)
  previews.value = (selection || []).map(file => ({ name: file.name,
    url: ['image/jpeg', 'image/png'].includes(file.type) ? URL.createObjectURL(file) : '' }))
})

onBeforeUnmount(() => {
  alive = false
  release(gallery.value)
  release(previews.value)
})

async function load(target = page.value) {
  const result = await api(`${endpoint}?page=${target}&size=${size}`)
  if (!result.items.length && target > 1) return load(target - 1)
  const images = await Promise.all(result.items.map(async item => {
    try {
      const blob = await apiBlob(`${endpoint}/${item.id}`)
      return { ...item, url: URL.createObjectURL(blob) }
    } catch {
      return { ...item, url: '' }
    }
  }))
  if (!alive) return release(images)
  release(gallery.value)
  gallery.value = images
  page.value = target
  total.value = result.total
}

async function run(action) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try { await action() }
  catch (failure) { error.value = failure.message }
  finally { busy.value = false }
}

function upload() {
  return run(async () => {
    const body = new FormData()
    for (const file of files.value) body.append('photos', file)
    await api(endpoint, 'POST', body)
    files.value = []
    emit('changed')
    await load(1)
  })
}

function remove() {
  return run(async () => {
    await api(`${endpoint}/${pending.value.id}`, 'DELETE')
    pending.value = null
    emit('changed')
    await load()
  })
}

onMounted(() => run(load))
</script>

<template>
  <v-card class="pa-5 mt-4">
    <h2 class="text-h6 mb-3">Evidencias fotográficas</h2>
    <v-alert v-if="error" type="error" class="mb-3">{{ error }}</v-alert>
    <v-form v-if="editable" :disabled="busy" @submit.prevent="upload">
      <v-file-input v-model="files" label="Seleccionar fotografías" accept="image/jpeg,image/png"
        multiple chips show-size hint="Selecciona JPEG o PNG. Puedes subir las evidencias en varias tandas." persistent-hint />
      <div v-if="previews.length" class="d-flex flex-wrap ga-2 mb-3">
        <template v-for="(preview, index) in previews" :key="index">
          <v-img v-if="preview.url" :src="preview.url" :alt="preview.name" width="84" max-width="84" height="64" cover />
          <span v-else class="text-caption">{{ preview.name }}</span>
        </template>
      </div>
      <v-btn type="submit" color="primary" :disabled="!files?.length" :loading="busy">Cargar fotografías</v-btn>
    </v-form>
    <v-progress-linear v-if="busy" indeterminate class="mt-4" />
    <p v-if="!busy && !gallery.length && !error" class="text-body-2 mt-4">Todavía no hay evidencias.</p>
    <v-row v-if="gallery.length" class="mt-2">
      <v-col v-for="photo in gallery" :key="photo.id" cols="12" sm="6" md="3">
        <v-card variant="outlined">
          <v-img v-if="photo.url" :src="photo.url" :alt="`Evidencia ${photo.id}`" height="116" cover />
          <p v-else class="pa-3">Imagen no disponible</p>
          <div class="px-3 pt-2 text-caption">{{ formatIntake(photo.uploaded_at) }}</div>
          <v-card-actions class="flex-wrap">
            <v-btn variant="text" :disabled="busy || !photo.url" @click="selected = photo">Ver fotografía</v-btn>
            <v-btn v-if="editable" variant="text" color="error" :disabled="busy" @click="pending = photo">Eliminar</v-btn>
          </v-card-actions>
        </v-card>
      </v-col>
    </v-row>
    <div v-if="total > size" class="d-flex align-center justify-end ga-2 mt-3">
      <span class="text-caption">Página {{ page }}</span>
      <v-btn variant="text" :disabled="busy || page <= 1" @click="run(() => load(page - 1))">Anterior</v-btn>
      <v-btn variant="text" :disabled="busy || page * size >= total" @click="run(() => load(page + 1))">Siguiente</v-btn>
    </div>
  </v-card>
  <v-dialog :model-value="!!selected" max-width="840" @update:model-value="selected = null">
    <v-card v-if="selected" title="Fotografía de evidencia">
      <v-img :src="selected.url" alt="Fotografía de evidencia" max-height="70vh" />
      <v-card-actions>
        <v-btn :href="selected.url" :download="`evidencia-${selected.id}.${selected.media_type === 'image/png' ? 'png' : 'jpg'}`">Descargar</v-btn>
        <v-spacer />
        <v-btn @click="selected = null">Cerrar</v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
  <ConfirmActionDialog :model-value="!!pending" title="Eliminar evidencia"
    message="La fotografía se retirará de la orden." confirm-text="Eliminar fotografía" confirm-color="error"
    :loading="busy" @update:model-value="pending = null" @confirm="remove" />
</template>
