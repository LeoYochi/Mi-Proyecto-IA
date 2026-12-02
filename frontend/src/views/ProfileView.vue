<script setup>
import {passwordPolicy,passwordMessage,passwordRule,passwordCounter} from '../passwordPolicy'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, auth, clearAuth, logout } from '../api'
import { roleName } from '../roles'
import ConfirmActionDialog from '../components/ConfirmActionDialog.vue'
const router = useRouter(), sessions = ref([]), error = ref(''), busy = ref(false), form = ref()
const data = ref({ current_password: '', password: '', confirm: '' })
const inactive = computed(() => auth.user?.workshop_status === 'inactivo')
const confirmReactivation = ref(false)
async function load() { try { sessions.value = await api('/me/sessions') } catch(e) { error.value = e.message } }
onMounted(load)
async function change() {
  if (!(await form.value.validate()).valid) return
  busy.value = true
  try { await api('/me/password', 'PUT', { current_password: data.value.current_password, password: data.value.password }); clearAuth(); await router.push('/login') } catch(e) { error.value = e.message } finally { busy.value = false }
}
async function close(item) { try { await api(`/me/sessions/${item.id}`, 'DELETE'); if (item.current) { clearAuth(); await router.push('/login') } else await load() } catch(e) { error.value = e.message } }
async function exit() { try { await logout(); await router.push('/login') } catch(e) { error.value = e.message } }
async function reactivate() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await api(`/talleres/${auth.user.workshop_id}/reactivar`, 'POST')
    auth.user.workshop_status = 'activo'
    confirmReactivation.value = false
  } catch (e) { error.value = e.message }
  finally { busy.value = false }
}
</script>
<template>
  <v-alert v-if="error" type="error" class="mb-4">{{ error }}</v-alert>
  <v-row><v-col cols="12" md="5"><v-card class="pa-6">
    <v-avatar color="primary" size="56" class="mb-4"><v-icon>mdi-account-outline</v-icon></v-avatar>
    <h2 class="text-h6">{{ auth.user?.name }}</h2><p class="mb-3">{{ auth.user?.email }}</p><v-chip color="primary">{{ auth.user?.role_name || roleName(auth.user?.role) }}</v-chip>
    <v-divider class="my-6" />
    <template v-if="inactive">
      <p class="mb-4">El taller está inactivo.</p>
      <v-btn v-if="auth.user?.role === 'admin'" color="primary" @click="confirmReactivation = true">Reactivar mi taller</v-btn>
    </template>
    <template v-else>
    <h3 class="text-subtitle-1 mb-4">Cambiar contraseña</h3>
    <v-form ref="form" @submit.prevent="change">
      <v-text-field v-model="data.current_password" label="Contraseña actual" type="password" autocomplete="current-password" :rules="[v => !!v || 'Campo obligatorio']" />
      <v-text-field v-model="data.password" label="Nueva contraseña" type="password" autocomplete="new-password" :counter="passwordPolicy.maxLength" persistent-counter :counter-value="passwordCounter" :hint="passwordMessage" persistent-hint :rules="[passwordRule]" />
      <v-text-field v-model="data.confirm" label="Confirmar contraseña" type="password" autocomplete="new-password" :counter="passwordPolicy.maxLength" persistent-counter :counter-value="passwordCounter" :hint="passwordMessage" persistent-hint :rules="[v => v === data.password || 'Las contraseñas no coinciden']" />
      <p class="text-caption mb-4">Al guardar se cerrarán todas tus sesiones.</p><v-btn type="submit" color="primary" :loading="busy">Actualizar contraseña</v-btn>
    </v-form>
    </template>
  </v-card></v-col><v-col cols="12" md="7"><v-card class="pa-6">
    <h2 class="text-h6 mb-4">Sesiones activas</h2>
    <v-list lines="three"><v-list-item v-for="item in sessions" :key="item.id" prepend-icon="mdi-monitor-cellphone">
      <v-list-item-title>{{ item.current ? 'Esta sesión' : 'Otro dispositivo' }}</v-list-item-title>
      <v-list-item-subtitle>{{ item.agent }}<br>Vence: {{ new Date(item.expires_at + 'Z').toLocaleString('es-MX') }}</v-list-item-subtitle>
      <template #append><v-btn variant="text" color="error" @click="close(item)">Cerrar</v-btn></template>
    </v-list-item></v-list>
    <v-divider class="my-4" /><v-btn variant="tonal" prepend-icon="mdi-logout" @click="exit">Cerrar mi sesión</v-btn>
  </v-card></v-col></v-row>
  <ConfirmActionDialog v-model="confirmReactivation" title="Reactivar taller"
    message="El taller volverá a estar activo." confirm-text="Reactivar" :loading="busy" @confirm="reactivate" />
</template>

