<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { auth, authErrorMessage, loginChallenge, verifyLogin } from '../api'

const router = useRouter()
const code = ref(''), choice = ref(null), busy = ref(false), error = ref('')
const workshops = computed(() => loginChallenge.pending?.workshops ?? [])
const requiresChoice = computed(() => workshops.value.length > 1)
const validCode = computed(() => /^[0-9]{6}$/.test(code.value))

async function submit() {
  if (busy.value || !validCode.value || (requiresChoice.value && !choice.value)) return
  busy.value = true
  error.value = ''
  try {
    await verifyLogin(code.value, choice.value)
    await router.replace(auth.user.role === 'admin' && auth.user.workshop_status !== 'inactivo' ? '/usuarios' : '/perfil')
  } catch (failure) {
    error.value = failure.status === 401
      ? 'No pudimos verificar el acceso. Usa un código nuevo o vuelve a iniciar sesión si el desafío venció.'
      : authErrorMessage(failure)
    code.value = ''
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <v-card class="pa-6 mx-auto" max-width="620">
    <p class="mb-4">Introduce el código de seis dígitos de Google Authenticator. La verificación vence a los tres minutos.</p>
    <v-alert v-if="error" type="error" class="mb-4">{{ error }}</v-alert>
    <v-form :disabled="busy" @submit.prevent="submit">
      <v-select v-if="requiresChoice" v-model="choice" :items="workshops" item-value="id"
        :item-title="workshop => workshop.rfc ? `${workshop.name} · ${workshop.rfc}` : workshop.name" label="Taller" />
      <v-text-field v-model="code" label="Código de Google Authenticator" inputmode="numeric"
        maxlength="6" autocomplete="one-time-code" />
      <v-btn block type="submit" color="primary" :loading="busy" :disabled="!validCode || (requiresChoice && !choice)">
        Verificar código
      </v-btn>
    </v-form>
    <v-btn to="/login" replace variant="text" block class="mt-2" :disabled="busy">Volver a iniciar sesión</v-btn>
  </v-card>
</template>
