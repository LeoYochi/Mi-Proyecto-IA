<script setup>
const props = defineProps({
  modelValue: { type: Boolean, default: false },
  title: { type: String, default: 'Confirmar acción' },
  message: { type: String, default: '¿Deseas continuar?' },
  confirmText: { type: String, default: 'Confirmar' },
  confirmColor: { type: String, default: 'primary' },
  loading: { type: Boolean, default: false }
})

const emit = defineEmits(['update:modelValue', 'confirm'])

function close() {
  if (!props.loading) emit('update:modelValue', false)
}
</script>

<template>
  <v-dialog :model-value="modelValue" max-width="480" :persistent="loading" @update:model-value="value => { if (!value) close() }">
    <v-card class="pa-6">
      <h2 class="text-h6 mb-4">{{ title }}</h2>
      <p class="mb-5">{{ message }}</p>
      <div class="d-flex ga-2 flex-wrap">
        <v-btn :color="confirmColor" :loading="loading" @click="emit('confirm')">{{ confirmText }}</v-btn>
        <v-btn variant="text" :disabled="loading" @click="close">Cancelar</v-btn>
      </div>
    </v-card>
  </v-dialog>
</template>
