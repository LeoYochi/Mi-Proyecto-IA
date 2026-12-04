<script setup>
import { ref } from 'vue'
import { api, authErrorMessage } from '../api'

const authorization = ref('')
const secret = ref('')
const code = ref('')
const busy = ref(false)
const complete = ref(false)
const error = ref('')

async function submit() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const token = authorization.value.trim()
    if (!secret.value) {
      const setup = await api('/auth/totp/setup', 'POST', { token })
      secret.value = setup.secret
    } else {
      await api('/auth/totp/confirm', 'POST', { token, code: code.value })
      secret.value = ''
      authorization.value = ''
      complete.value = true
    }
  } catch (failure) {
    error.value = authErrorMessage(failure)
  } finally {
    code.value = ''
    busy.value = false
  }
}

function startOver() {
  secret.value = ''
  authorization.value = ''
  code.value = ''
  error.value = ''
}
</script>

<template>
  <v-card class="pa-6 mx-auto" max-width="620">
    <h1 class="text-h5 mb-4">Vincular o recuperar autenticador</h1>
    <v-alert v-if="error" type="error" class="mb-4">{{ error }}</v-alert>
    <v-alert v-if="complete" type="success" class="mb-4" role="status">
      Autenticador vinculado. Espera a que aparezca un código nuevo para iniciar sesión.
    </v-alert>
    <v-form v-else :disabled="busy" @submit.prevent="submit">
      <template v-if="!secret">
        <p class="mb-4">Pide a un operador autorizado que verifique tu identidad y te entregue una autorización de configuración.</p>
        <v-text-field v-model="authorization" label="Autorización de configuración" type="password"
          maxlength="43" autocomplete="off" required />
      </template>
      <template v-else>
        <p class="mb-4">En Google Authenticator, pulsa + y selecciona la opción para introducir una clave de configuración.
          Escribe un nombre para esta cuenta, elige el tipo basado en el tiempo e introduce la clave que aparece abajo.</p>
        <v-text-field :model-value="secret" label="Clave de configuración" readonly autocomplete="off" />
        <v-text-field v-model="code" label="Código de Google Authenticator" inputmode="numeric"
          maxlength="6" autocomplete="one-time-code" required />
      </template>
      <v-btn block type="submit" color="primary" :loading="busy"
        :disabled="secret ? !/^[0-9]{6}$/.test(code) : !/^[A-Za-z0-9_-]{43}$/.test(authorization.trim())">
        {{ secret ? 'Confirmar vinculación' : 'Obtener clave de configuración' }}
      </v-btn>
      <v-btn v-if="secret" variant="text" block class="mt-2" @click="startOver">Usar otra autorización</v-btn>
    </v-form>
    <v-btn to="/login" variant="text" block class="mt-2">Volver a iniciar sesión</v-btn>
  </v-card>
</template>
