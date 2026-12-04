<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api, auth } from '../api'
import { conceptCents, decimalPesos, formatIntake, formatPesos, localIntake, orderStatusColor, orderVehicle } from '../workOrders'
import WorkOrderEvidence from './WorkOrderEvidence.vue'
import WorkOrderDocument from './WorkOrderDocument.vue'

const route = useRoute()
const order = ref(null), error = ref('')
const dialog = ref(''), dialogError = ref(''), busy = ref(false), intakeForm = ref(null)
const intake = ref({}), mechanics = ref([]), mechanicId = ref(null)
const editable = computed(() => auth.user?.role === 'receptionist' && order.value?.status === 'activa')
const canDiagnose = computed(() => order.value?.status === 'activa' && auth.user?.role === 'technician'
  && order.value.mechanic_id === auth.user.id)
const canCancel = computed(() => order.value?.status === 'activa' && auth.user?.role === 'admin')
const canReadDocument = computed(() => order.value?.status === 'completada'
  && ['admin', 'receptionist'].includes(auth.user?.role))
const resolutionNote = ref('')
const concepts = ref([]), reviewingDiagnosis = ref(false)
let nextConcept = 0
const endpoint = `/orders/${encodeURIComponent(route.params.id)}`
const required = value => !!String(value ?? '').trim() || 'Campo obligatorio'
const validMileage = value => (/^[0-9]+$/.test(String(value)) && Number(value) <= 2147483647) || 'Escribe un kilometraje entero válido'
const validConceptCost = value => conceptCents(value) !== null || 'Escribe un importe válido con hasta dos decimales'
const draftPricing = computed(() => {
  const subtotal = concepts.value.reduce((sum, concept) => sum + (conceptCents(concept.cost) ?? 0n), 0n)
  const tax = (subtotal * 16n + 50n) / 100n
  return { subtotal, tax, total: subtotal + tax }
})
const validDiagnosis = computed(() => !!resolutionNote.value.trim() && draftPricing.value.total <= 99999999999999n
  && concepts.value.every(concept => concept.description.trim() && conceptCents(concept.cost) !== null))

async function load() {
  error.value = ''
  try { order.value = await api(endpoint) }
  catch (failure) { error.value = failure.message }
}

function openIntake() {
  const current = order.value
  intake.value = { at: localIntake(current.intake_at), mileage: current.intake_mileage,
    reason: current.reason, observations: current.observations }
  dialogError.value = ''
  dialog.value = 'intake'
}

async function run(action) {
  if (busy.value) return
  busy.value = true
  dialogError.value = ''
  try { await action() }
  catch (failure) { dialogError.value = failure.message }
  finally { busy.value = false }
}

function saveIntake() {
  return run(async () => {
    if (!(await intakeForm.value.validate()).valid) return
    order.value = await api(`${endpoint}/intake`, 'PUT', {
      intake_at: intake.value.at === localIntake(order.value.intake_at)
        ? order.value.intake_at : new Date(intake.value.at).toISOString(),
      intake_mileage: Number(intake.value.mileage),
      reason: intake.value.reason.trim(), observations: intake.value.observations.trim()
    })
    dialog.value = ''
  })
}

function openMechanic() {
  mechanics.value = []
  mechanicId.value = order.value.mechanic_id
  dialog.value = 'mechanic'
  return run(async () => {
    mechanics.value = (await api('/orders/mechanics')).items
    if (!mechanics.value.some(item => item.id === mechanicId.value)) mechanicId.value = null
  })
}

function saveMechanic() {
  return run(async () => {
    order.value = await api(`${endpoint}/mechanic`, 'PUT', { mechanic_id: mechanicId.value })
    dialog.value = ''
  })
}

function openResolution(action) {
  resolutionNote.value = ''
  concepts.value = []
  reviewingDiagnosis.value = false
  dialogError.value = ''
  dialog.value = action
}

function addConcept() {
  concepts.value.push({ id: nextConcept++, description: '', cost: '' })
}

function submitResolution() {
  if (dialog.value === 'diagnosis') {
    if (!validDiagnosis.value || !canDiagnose.value) return
    if (!reviewingDiagnosis.value) {
      reviewingDiagnosis.value = true
      return
    }
  }
  return run(async () => {
    const action = dialog.value
    const note = resolutionNote.value.trim()
    const payload = action === 'diagnosis' ? {
      description: note,
      concepts: concepts.value.map(concept => ({
        description: concept.description.trim(), cost: decimalPesos(conceptCents(concept.cost))
      }))
    } : { reason: note }
    try {
      order.value = await api(`${endpoint}/${action}`, 'POST', payload)
      dialog.value = ''
    } catch (failure) {
      if (failure.status === 409) await load()
      throw failure
    }
  })
}

onMounted(load)
</script>

<template>
  <v-alert v-if="error" type="error" class="mb-4">{{ error }}</v-alert>
  <v-progress-linear v-else-if="!order" indeterminate />
  <v-card v-else class="pa-5">
    <div class="d-flex align-center ga-4 mb-4">
      <h2 class="text-h5">Folio {{ order.folio }}</h2>
      <v-chip :color="orderStatusColor[order.status]" class="text-capitalize">{{ order.status }}</v-chip>
    </div>
    <dl>
      <dt class="font-weight-bold">Cliente</dt><dd class="mb-3">{{ order.client_name }}</dd>
      <dt class="font-weight-bold">Vehículo</dt><dd class="mb-3">{{ orderVehicle(order) }}</dd>
      <dt class="font-weight-bold">Fecha de ingreso</dt><dd class="mb-3">{{ formatIntake(order.intake_at) }}</dd>
      <dt class="font-weight-bold">Kilometraje de ingreso</dt><dd class="mb-3">{{ order.intake_mileage }} km</dd>
      <dt class="font-weight-bold">Recibió</dt><dd class="mb-3">{{ order.received_by_name }}</dd>
      <dt class="font-weight-bold">Mecánico</dt><dd class="mb-3">{{ order.mechanic_name || 'Sin asignar' }}</dd>
      <dt class="font-weight-bold">Motivo de ingreso</dt><dd class="mb-3 text-break" style="white-space: pre-wrap">{{ order.reason }}</dd>
      <dt class="font-weight-bold">Observaciones</dt><dd class="text-break" style="white-space: pre-wrap">{{ order.observations || 'Sin observaciones' }}</dd>
    </dl>
    <div class="text-caption mt-4">
      <div v-if="order.created_at">Creada el {{ formatIntake(order.created_at) }}</div>
      <div v-if="order.updated_at">Última actualización {{ formatIntake(order.updated_at) }}</div>
    </div>
    <div v-if="editable" class="d-flex flex-wrap ga-2 mt-4">
      <v-btn variant="tonal" @click="openIntake">Corregir recepción</v-btn>
      <v-btn variant="tonal" @click="openMechanic">{{ order.mechanic_id ? 'Reasignar mecánico' : 'Asignar mecánico' }}</v-btn>
    </div>
    <v-btn v-if="canDiagnose" class="mt-4" color="primary" @click="openResolution('diagnosis')">Registrar diagnóstico</v-btn>
    <v-btn v-if="canCancel" class="mt-4" color="error" variant="tonal" @click="openResolution('cancel')">Cancelar orden</v-btn>
  </v-card>
  <v-card v-if="order?.diagnosis && !error" class="pa-5 mt-4">
    <h2 class="text-h6 mb-2">Diagnóstico técnico</h2>
    <p class="text-caption mb-2">{{ order.mechanic_name || `Técnico #${order.diagnosis.mechanic_id}` }} · {{ formatIntake(order.diagnosis.diagnosed_at) }}</p>
    <p class="text-break" style="white-space: pre-wrap">{{ order.diagnosis.description }}</p>
  </v-card>
  <v-card v-if="order?.status === 'completada' && !error" class="pa-5 mt-4">
    <h2 class="text-h6 mb-2">Costos de reparación y refacciones</h2>
    <p v-if="!order.pricing">Sin costos registrados para esta orden histórica.</p>
    <template v-else>
      <v-table v-if="order.pricing.concepts.length" density="compact">
        <thead><tr><th scope="col">Concepto</th><th scope="col" class="text-right">Costo</th></tr></thead>
        <tbody><tr v-for="concept in order.pricing.concepts" :key="concept.id">
          <td>{{ concept.description }}</td><td class="text-right">{{ formatPesos(concept.cost) }}</td>
        </tr></tbody>
      </v-table>
      <p v-else>Diagnóstico sin costo.</p>
      <div class="mt-3 text-right">
        <div>Subtotal {{ formatPesos(order.pricing.subtotal) }}</div>
        <div>IVA ({{ Number(order.pricing.tax_rate) * 100 }} %) {{ formatPesos(order.pricing.tax) }}</div>
        <div class="font-weight-bold">Total {{ formatPesos(order.pricing.total) }} MXN</div>
      </div>
    </template>
  </v-card>
  <v-card v-if="order?.cancellation && !error" class="pa-5 mt-4">
    <h2 class="text-h6 mb-2">Cancelación</h2>
    <p class="text-caption mb-2">Administrador #{{ order.cancellation.administrator_id }} · {{ formatIntake(order.cancellation.cancelled_at) }}</p>
    <p class="text-break" style="white-space: pre-wrap">{{ order.cancellation.reason || 'Sin motivo registrado' }}</p>
  </v-card>
  <WorkOrderDocument v-if="canReadDocument && !error" :order="order" @issued="order.document = $event"
    @archived="order.signed_document = $event" @refresh="load" />
  <WorkOrderEvidence v-if="order && !error" :order-id="order.id" :editable="editable" @changed="load" />
  <v-btn to="/ordenes" variant="text" class="mt-4">Volver a órdenes</v-btn>
  <v-dialog :model-value="dialog === 'intake'" max-width="620" :persistent="busy" @update:model-value="dialog = ''">
    <v-card title="Corregir datos de recepción" class="pa-4">
      <v-alert v-if="dialogError" type="error" class="mb-3">{{ dialogError }}</v-alert>
      <v-form ref="intakeForm" :disabled="busy" @submit.prevent="saveIntake">
        <v-text-field v-model="intake.at" type="datetime-local" label="Fecha y hora de ingreso" :rules="[required]" />
        <v-text-field v-model="intake.mileage" label="Kilometraje de ingreso" inputmode="numeric" :rules="[validMileage]" />
        <v-textarea v-model="intake.reason" label="Motivo de ingreso" maxlength="1000" :rules="[required]" rows="3" />
        <v-textarea v-model="intake.observations" label="Observaciones de recepción" maxlength="2000" rows="2" />
        <v-btn type="submit" color="primary" :loading="busy">Confirmar corrección</v-btn>
        <v-btn variant="text" :disabled="busy" @click="dialog = ''">Cancelar</v-btn>
      </v-form>
    </v-card>
  </v-dialog>
  <v-dialog :model-value="dialog === 'mechanic'" max-width="480" :persistent="busy" @update:model-value="dialog = ''">
    <v-card title="Mecánico responsable" class="pa-4">
      <v-alert v-if="dialogError" type="error" class="mb-3">{{ dialogError }}</v-alert>
      <v-form :disabled="busy" @submit.prevent="saveMechanic">
        <v-select v-model="mechanicId" :items="mechanics" item-title="name" item-value="id"
          label="Técnico disponible" :loading="busy" no-data-text="No hay técnicos disponibles" />
        <v-btn type="submit" color="primary" :loading="busy" :disabled="!mechanicId || mechanicId === order?.mechanic_id">Confirmar asignación</v-btn>
        <v-btn variant="text" :disabled="busy" @click="dialog = ''">Cancelar</v-btn>
      </v-form>
    </v-card>
  </v-dialog>
  <v-dialog :model-value="dialog === 'diagnosis' || dialog === 'cancel'" max-width="760" :persistent="busy"
    @update:model-value="dialog = ''">
    <v-card :title="dialog === 'diagnosis' ? 'Registrar diagnóstico técnico' : 'Cancelar orden'" class="pa-4">
      <v-alert v-if="dialogError" type="error" class="mb-3">{{ dialogError }}</v-alert>
      <v-form :disabled="busy" @submit.prevent="submitResolution">
        <template v-if="dialog === 'diagnosis'">
          <template v-if="reviewingDiagnosis">
            <v-alert type="warning" class="mb-3">Al confirmar el diagnóstico, la orden quedará Completada y el diagnóstico y los importes serán definitivos.</v-alert>
            <p v-if="!concepts.length" class="mb-2">Diagnóstico sin costo.</p>
          </template>
          <template v-else>
            <v-textarea v-model="resolutionNote" label="Diagnóstico" maxlength="4000" counter rows="4" :rules="[required]" />
            <h3 class="text-subtitle-1 mb-2">Conceptos en pesos mexicanos</h3>
            <v-table v-if="concepts.length" density="compact">
              <thead><tr><th scope="col">Concepto</th><th scope="col" style="min-width: 145px">Costo</th><th scope="col">Acción</th></tr></thead>
              <tbody>
                <tr v-for="(concept, index) in concepts" :key="concept.id">
                  <td class="pt-2"><v-text-field v-model="concept.description" :aria-label="`Concepto ${index + 1}`"
                    maxlength="500" :rules="[required]" density="compact" /></td>
                  <td class="pt-2"><v-text-field v-model="concept.cost" :aria-label="`Costo ${index + 1}`"
                    maxlength="13" inputmode="decimal" prefix="$" :rules="[validConceptCost]" density="compact" /></td>
                  <td><v-btn variant="text" size="small" :aria-label="`Quitar concepto ${index + 1}`"
                    @click="concepts.splice(index, 1)">Quitar</v-btn></td>
                </tr>
              </tbody>
            </v-table>
            <v-btn variant="text" prepend-icon="mdi-plus" @click="addConcept">Agregar concepto</v-btn>
            <v-alert v-if="draftPricing.total > 99999999999999n" type="error">El total supera el límite monetario de la orden.</v-alert>
          </template>
          <div class="my-3 text-right">
            <div>Subtotal {{ formatPesos(decimalPesos(draftPricing.subtotal)) }}</div>
            <div>IVA (16 %) {{ formatPesos(decimalPesos(draftPricing.tax)) }}</div>
            <div class="font-weight-bold">Total {{ formatPesos(decimalPesos(draftPricing.total)) }} MXN</div>
          </div>
          <v-btn v-if="reviewingDiagnosis" type="submit" color="primary" :loading="busy" :disabled="!canDiagnose">
            Confirmar diagnóstico
          </v-btn>
          <v-btn v-else type="submit" color="primary" :disabled="!canDiagnose || !validDiagnosis">Revisar cierre</v-btn>
        </template>
        <template v-else>
          <p class="mb-3">La orden quedará Cancelada. El folio, los datos de recepción y las evidencias se conservarán.</p>
          <v-textarea v-model="resolutionNote" label="Motivo de cancelación (opcional)" maxlength="500" counter rows="2" />
          <v-btn type="submit" color="error" :loading="busy" :disabled="!canCancel">Confirmar cancelación</v-btn>
        </template>
        <v-btn v-if="dialog === 'diagnosis' && reviewingDiagnosis" variant="text" :disabled="busy"
          @click="reviewingDiagnosis = false">Volver a la edición</v-btn>
        <v-btn v-else variant="text" :disabled="busy" @click="dialog = ''">Volver</v-btn>
      </v-form>
    </v-card>
  </v-dialog>
</template>
