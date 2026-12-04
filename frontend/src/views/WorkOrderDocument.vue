<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { VCheckbox } from 'vuetify/components'
import { api, apiBlob, auth } from '../api'
import { documentStatusLabel, formatIntake } from '../workOrders'

const props = defineProps({ order: { type: Object, required: true } })
const emit = defineEmits(['issued', 'archived', 'refresh'])
const busy = ref(false), error = ref(''), message = ref('')
const file = ref(null), confirmed = ref(false)
const selected = computed(() => Array.isArray(file.value) ? file.value[0] : file.value)
const maxBytes = computed(() => props.order.signed_pdf_max_bytes ?? 20 * 1024 * 1024)
const tooLarge = computed(() => selected.value && selected.value.size > maxBytes.value)
const status = computed(() => props.order.signed_document ? 'archived' : props.order.document ? 'pending_signed' : 'pending_original')
const urls = new Set()
let mounted = true
const numberFormat = new Intl.NumberFormat('es-MX', { maximumFractionDigits: 2 })

function endpoint(signed = false) { return `/orders/${props.order.id}/document${signed ? '/signed' : ''}` }

function sizeLabel(bytes) {
  if (bytes >= 1024 * 1024) return `${numberFormat.format(bytes / (1024 * 1024))} MiB`
  if (bytes >= 1024) return `${numberFormat.format(bytes / 1024)} KiB`
  return `${bytes} bytes`
}

watch(selected, () => { confirmed.value = false })

async function run(action) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  message.value = ''
  try { await action() }
  catch (failure) { error.value = failure.message }
  finally { busy.value = false }
}

function issue() {
  return run(async () => emit('issued', await api(endpoint(), 'POST')))
}

function archive() {
  if (!selected.value || !confirmed.value || tooLarge.value || props.order.signed_document) return
  return run(async () => {
    const body = new FormData()
    body.append('file', selected.value)
    body.append('confirmed', 'true')
    try {
      emit('archived', await api(endpoint(true), 'POST', body))
      file.value = null
      message.value = 'El PDF firmado quedó archivado.'
    } catch (failure) {
      if (failure.status === 409) emit('refresh')
      throw failure
    }
  })
}

function preview(print, signed = false) {
  if (busy.value) return
  const viewer = window.open('about:blank', '_blank')
  if (!viewer) {
    error.value = 'El navegador bloqueó el visor. Habilita las ventanas emergentes o descarga el PDF.'
    return
  }
  viewer.opener = null
  return run(async () => {
    try {
      const blob = await apiBlob(endpoint(signed))
      if (!mounted) return viewer.close()
      const url = URL.createObjectURL(blob)
      urls.add(url)
      viewer.location.replace(`${url}#toolbar=1`)
      if (print) message.value = 'En el visor PDF, selecciona Imprimir o presiona Ctrl+P.'
    } catch (failure) {
      viewer.close()
      throw failure
    }
  })
}

function download(signed = false) {
  return run(async () => {
    const blob = await apiBlob(`${endpoint(signed)}?download=true`)
    if (!mounted) return
    const url = URL.createObjectURL(blob)
    urls.add(url)
    const link = document.createElement('a')
    link.href = url
    link.download = (signed ? props.order.signed_document : props.order.document).filename
    link.click()
  })
}

onBeforeUnmount(() => {
  mounted = false
  for (const url of urls) URL.revokeObjectURL(url)
})
</script>

<template>
  <v-card class="pa-5 mt-4">
    <h2 class="text-h6 mb-2">Documentos de la orden</h2>
    <v-chip size="small" :color="status === 'archived' ? 'success' : 'default'" class="mb-3">{{ documentStatusLabel[status] }}</v-chip>
    <v-alert v-if="error" type="error" class="mb-3">{{ error }}</v-alert>
    <v-alert v-if="message" :type="status === 'archived' ? 'success' : 'info'" class="mb-3">{{ message }}</v-alert>
    <h3 class="text-subtitle-1 font-weight-bold mb-2">PDF original</h3>
    <template v-if="order.document">
      <p class="text-body-2 mb-3">Emitida el {{ formatIntake(order.document.issued_at) }} · Firma {{ order.document.administrator_name }}</p>
      <div class="d-flex flex-wrap ga-2">
        <v-btn variant="tonal" :disabled="busy" @click="preview(false)">Visualizar PDF</v-btn>
        <v-btn variant="tonal" :disabled="busy" @click="download()">Descargar PDF</v-btn>
        <v-btn variant="tonal" :disabled="busy" @click="preview(true)">Imprimir orden</v-btn>
      </div>
    </template>
    <p v-else-if="!order.pricing">El PDF definitivo requiere costos registrados en la orden.</p>
    <v-btn v-else-if="auth.user?.role === 'admin'" color="primary" :loading="busy" @click="issue">Generar orden en PDF</v-btn>
    <p v-else>Administración todavía no ha emitido el PDF de esta orden.</p>
    <template v-if="order.document">
      <v-divider class="my-4" />
      <h3 class="text-subtitle-1 font-weight-bold mb-2">PDF firmado</h3>
      <template v-if="order.signed_document">
        <p class="text-body-2 mb-1">
          {{ order.signed_document.original_filename }} · {{ sizeLabel(order.signed_document.size_bytes) }}
        </p>
        <p class="text-body-2 mb-3">
          Archivado el {{ formatIntake(order.signed_document.uploaded_at) }} por {{ order.signed_document.uploaded_by_name }}
        </p>
        <div class="d-flex flex-wrap ga-2">
          <v-btn variant="tonal" :disabled="busy" @click="preview(false, true)">Visualizar firmado</v-btn>
          <v-btn variant="tonal" :disabled="busy" @click="download(true)">Descargar firmado</v-btn>
        </div>
      </template>
      <v-form v-else :disabled="busy" @submit.prevent="archive">
        <v-file-input v-model="file" label="Seleccionar PDF firmado" accept=".pdf,application/pdf" show-size
          :hint="`Tamaño máximo ${sizeLabel(maxBytes)}`" persistent-hint
          :error-messages="tooLarge ? 'El PDF supera el tamaño permitido.' : undefined" />
        <v-checkbox v-model="confirmed" :disabled="!selected || tooLarge"
          label="Confirmo que revisé el PDF, corresponde a esta orden y contiene las firmas físicas del administrador y del cliente." />
        <v-btn type="submit" color="primary" :loading="busy" :disabled="!selected || !confirmed || tooLarge">Archivar PDF firmado</v-btn>
      </v-form>
    </template>
  </v-card>
</template>
