<script setup>
import {passwordPolicy,passwordMessage,passwordRule,passwordCounter} from '../passwordPolicy'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { VRadio, VRadioGroup } from 'vuetify/components'
import { api, login, auth, registerAccount } from '../api'
import WorkshopFields from './WorkshopFields.vue'
const route = useRoute(), router = useRouter()
const mode = computed(() => route.path), form = ref(), busy = ref(false), error = ref(''), message = ref(''), show = ref(false)
const registration = computed(() => mode.value === '/registro')
const workshopVerification = computed(() => mode.value === '/confirmar-correo-taller')
const verification = computed(() => mode.value === '/confirmar-correo' || workshopVerification.value)
const linkMode = computed(() => verification.value || mode.value === '/restablecer')
const registrationType = ref('client')
const workshopRegistration = computed(() => registration.value && registrationType.value === 'workshop')
const workshop = ref({ name: '', rfc: '', email: '', street_number: '', postal_code: '', state_id: '', municipality_id: null, colony_id: null })
const photo = ref(null), postalBusy = ref(false)
const signup = mode.value === '/login' ? history.state?.signup : null
if (signup) {
  const { signup: consumed, ...state } = history.state
  history.replaceState(state, '')
}
const snackbar = ref(!!signup)
const fieldErrors = ref({})
const data = ref({ name: '', workshop: '', workshopRfc: signup?.workshopRfc || '', email: signup?.email || '', password: '', confirm: '' })
const resetToken = new URLSearchParams(location.hash.slice(1)).get('token') || ''
if (resetToken && linkMode.value) history.replaceState(history.state, '', location.pathname)
const required = v => !!v || 'Campo obligatorio'
const nameRule = v => v.trim().length >= 2 || 'Escribe al menos dos caracteres'
const emailRule = v => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v.trim()) || 'Correo electrónico inválido'
const rfcRule = v => /^[A-ZÑ&]{3,4}[0-9]{2}(0[1-9]|1[0-2])(0[1-9]|[12][0-9]|3[01])[A-Z0-9]{3}$/.test(v.trim().toUpperCase()) || 'RFC inválido'
const clearField = field => { delete fieldErrors.value[field] }
watch(() => ({ ...workshop.value }), (current, previous) => {
  for (const field of Object.keys(current)) {
    if (current[field] !== previous[field]) clearField(field)
  }
})
function changeRegistrationType() {
  error.value = ''
  fieldErrors.value = {}
  form.value?.resetValidation()
}

async function submit() {
  if (busy.value || !(await form.value.validate()).valid || busy.value ||
      (workshopRegistration.value && (postalBusy.value || !workshop.value.colony_id))) return
  busy.value = true; error.value = ''; message.value = ''
  try {
    if (registration.value) {
      const { name, email, password, confirm, workshopRfc } = data.value
      const rfc = (workshopRegistration.value ? workshop.value.rfc : workshopRfc).trim().toUpperCase()
      const response = workshopRegistration.value
        ? await registerWorkshop(name, email, password, confirm, rfc)
        : await registerAccount({ name: name.trim(), email: email.trim(), password, password_confirmation: confirm, workshop_rfc: rfc })
      await router.push({ path: '/login', state: { signup: { email: email.trim(), workshopRfc: rfc, message: response.message } } })
    }
    else if (verification.value) {
      const { password, confirm } = data.value
      const endpoint = workshopVerification.value ? 'confirm-workshop-email' : 'confirm-client-email'
      const result = await api('/auth/' + endpoint, 'POST', {
        token: resetToken, password, password_confirmation: confirm
      })
      await router.replace({ path: '/login', state: {
        signup: { email: result.email, workshopRfc: result.workshop_rfc, message: result.message }
      } })
    }
    else if (mode.value === '/login') {
      const { email, password, workshopRfc } = data.value
      await login({ email, password, ...(workshopRfc.trim() ? { workshop_rfc: workshopRfc.trim() } : {}) })
      await router.push(auth.user.role === 'admin' && auth.user.workshop_status !== 'inactivo' ? '/usuarios' : '/perfil')
    }
    else if (mode.value === '/recuperar') message.value = (await api('/auth/forgot-password', 'POST', { workshop: data.value.workshop, email: data.value.email })).message
    else { await api('/auth/reset-password', 'POST', { token: resetToken, password: data.value.password }); message.value = 'Contraseña restablecida. Ya puedes iniciar sesión.'; data.value.password = ''; data.value.confirm = '' }
  } catch (e) {
    error.value = e.message
    if (registration.value) fieldErrors.value = e.details?.fields || {}
  } finally { busy.value = false }
}

function registerWorkshop(name, email, password, confirm, rfc) {
  const body = new FormData()
  const values = { ...workshop.value, rfc, account_name: name.trim(), account_email: email.trim(),
    password, password_confirmation: confirm }
  for (const [key, value] of Object.entries(values)) body.append(key, value)
  const file = Array.isArray(photo.value) ? photo.value[0] : photo.value
  if (file) body.append('photo', file)
  return registerAccount(body, true)
}
</script>
<template>
  <v-row align="center">
    <v-col cols="12" md="6" order="2" order-md="1"><v-card color="primary" class="pa-8 pa-md-12" min-height="330">
      <v-icon size="56" class="mb-6">mdi-shield-lock-outline</v-icon>
      <h2 class="text-h4 mb-4">Cada persona.<br>Cada permiso.<br>Un taller conectado.</h2>
      <p class="text-body-1">Administra la identidad de tu equipo y de tus clientes desde un solo lugar.</p>
    </v-card></v-col>
    <v-col cols="12" md="6" order="1" order-md="2"><v-card class="pa-6 pa-md-8">
      <v-alert v-if="error" type="error" class="mb-4">{{ error }}</v-alert>
      <v-alert v-if="message" type="success" class="mb-4" role="status">{{ message }}</v-alert>
      <v-alert v-if="linkMode && !resetToken" type="warning" class="mb-4">Abre el enlace que recibiste por correo.</v-alert>
      <v-snackbar v-model="snackbar" color="success" timeout="5000">{{ signup?.message }}</v-snackbar>
      <v-radio-group v-if="registration" v-model="registrationType" inline hide-details class="mb-4"
        aria-label="Tipo de registro" :disabled="busy" @update:model-value="changeRegistrationType">
        <v-radio label="Registrar mi taller" value="workshop" />
        <v-radio label="Soy cliente" value="client" />
      </v-radio-group>
      <v-form ref="form" :validate-on="registration ? 'blur' : 'input'" :disabled="busy" @submit.prevent="submit">
        <v-text-field v-if="registration" v-model="data.name" label="Nombre completo" maxlength="120" autocomplete="name"
          :rules="[nameRule]" :error-messages="workshopRegistration ? fieldErrors.account_name : fieldErrors.name"
          @update:model-value="clearField('name'); clearField('account_name')" />
        <template v-if="!linkMode">
          <v-text-field v-if="mode === '/recuperar'" v-model="data.workshop" label="Clave del taller" :rules="[required]" autocomplete="organization" />
          <v-text-field v-model="data.email" label="Correo electrónico" type="email" :rules="registration ? [emailRule] : [required]" autocomplete="username"
            :error-messages="workshopRegistration ? fieldErrors.account_email : fieldErrors.email"
            @update:model-value="clearField('email'); clearField('account_email')" />
        </template>
        <template v-if="mode !== '/recuperar'">
          <v-text-field v-model="data.password" :label="linkMode ? 'Nueva contraseña' : 'Contraseña'" :type="show ? 'text' : 'password'" :rules="mode === '/login' ? [required] : [passwordRule]" :autocomplete="mode === '/login' ? 'current-password' : 'new-password'" :counter="mode === '/login' ? false : passwordPolicy.maxLength" :counter-value="passwordCounter" :persistent-counter="mode !== '/login'" :hint="mode === '/login' ? '' : passwordMessage" :persistent-hint="mode !== '/login'" :append-inner-icon="show ? 'mdi-eye-off' : 'mdi-eye'" @click:append-inner="show = !show"
            :error-messages="fieldErrors.password" @update:model-value="clearField('password'); clearField('password_confirmation')" />
          <v-text-field v-if="linkMode || registration" v-model="data.confirm" label="Confirmar contraseña" type="password" autocomplete="new-password" :counter="passwordPolicy.maxLength" persistent-counter :counter-value="passwordCounter" :hint="mode === '/restablecer' ? passwordMessage : ''" :persistent-hint="mode === '/restablecer'" :rules="[v => v === data.password || 'Las contraseñas no coinciden']"
            :error-messages="fieldErrors.password_confirmation" @update:model-value="clearField('password_confirmation')" />
        </template>
        <WorkshopFields v-if="workshopRegistration" v-model="workshop" v-model:photo="photo" v-model:postal-busy="postalBusy"
          postal-path="/auth/register/postal" optional-photo :errors="fieldErrors" />
        <v-text-field v-if="registration && !workshopRegistration" v-model="data.workshopRfc"
          label="RFC del taller" maxlength="13"
          :rules="[rfcRule]" :error-messages="fieldErrors.workshop_rfc"
          @update:model-value="clearField('workshop_rfc')" />
        <v-btn block color="primary" size="large" type="submit" :loading="busy"
          :disabled="(linkMode && !resetToken) || (workshopRegistration && (postalBusy || !workshop.colony_id))">
          {{ registration ? 'Crear cuenta' : mode === '/login' ? 'Iniciar sesión' : mode === '/recuperar' ? 'Enviar enlace' : verification ? 'Confirmar correo' : 'Guardar contraseña' }}
        </v-btn>
      </v-form>
      <template v-if="mode === '/login'">
        <v-btn to="/recuperar" variant="text" block class="mt-3">Olvidé mi contraseña</v-btn>
        <v-btn to="/registro" variant="text" color="blue-darken-3" block class="mt-4 font-weight-bold">
          ¿No tienes cuenta? Regístrate aquí
        </v-btn>
      </template>
      <v-btn v-else to="/login" variant="text" block class="mt-3">Volver a iniciar sesión</v-btn>
    </v-card></v-col>
  </v-row>
</template>


