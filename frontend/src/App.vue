<script setup>
import { ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { auth, logout } from './api'
const router = useRouter(), route = useRoute(), drawer = ref(false), error = ref('')
async function exit() { try { await logout(); await router.push('/login') } catch (e) { error.value = e.message } }
</script>
<template>
  <v-app>
    <v-app-bar flat border color="surface">
      <v-app-bar-nav-icon v-if="auth.user" @click="drawer = !drawer" aria-label="Abrir navegación" />
      <v-icon color="primary" class="ml-5 mr-3">mdi-car-wrench</v-icon>
      <v-app-bar-title class="font-weight-bold">Taller <span class="text-primary">/ Gestión</span></v-app-bar-title>
      <v-chip v-if="auth.user" class="mr-4" color="primary" variant="tonal">{{ auth.user.name }}</v-chip>
    </v-app-bar>
    <v-navigation-drawer v-if="auth.user" v-model="drawer" temporary>
      <v-list nav>
        <v-list-subheader>M01 · SEGURIDAD</v-list-subheader>
        <v-list-item to="/perfil" prepend-icon="mdi-account-circle-outline" title="Perfil y sesiones" />
        <template v-if="auth.user.role === 'admin'">
          <v-list-item to="/usuarios" prepend-icon="mdi-account-group-outline" title="Usuarios del taller" />
          <v-list-item to="/roles" prepend-icon="mdi-shield-account-outline" title="Roles y permisos" />
          <v-list-item to="/administracion/roles" prepend-icon="mdi-account-cog-outline" title="Administración de roles" />
        </template>
        <v-list-item v-if="['admin','receptionist'].includes(auth.user.role)" to="/talleres/nuevo" prepend-icon="mdi-garage" title="Alta de taller" />
        <v-list-item v-if="['admin','receptionist'].includes(auth.user.role)" to="/talleres" prepend-icon="mdi-garage-variant" title="Administración de talleres" />
        <template v-if="['admin','receptionist'].includes(auth.user.role)">
          <v-list-subheader>M02 · CLIENTES Y VEHÍCULOS</v-list-subheader>
          <v-list-item to="/clientes" prepend-icon="mdi-account-multiple-outline" title="Administración de clientes" />
        </template>
        <v-list-item @click="exit" prepend-icon="mdi-logout" title="Cerrar sesión" />
        <v-list-item v-if="['admin','receptionist','advisor','technician'].includes(auth.user.role)" to="/vehiculos" prepend-icon="mdi-car-search-outline" title="Consultar vehículos" />
        <v-list-item v-if="auth.user.role === 'client'" to="/mis-vehiculos" prepend-icon="mdi-car-search-outline" title="Mis vehículos" />
        <v-list-item v-if="auth.user.work_orders" to="/ordenes" prepend-icon="mdi-clipboard-text-outline" title="Órdenes de trabajo" />
      </v-list>
    </v-navigation-drawer>
    <v-main><v-container class="py-8" style="max-width: 1180px">
      <v-alert v-if="error" type="error" closable @click:close="error = ''" class="mb-4">{{ error }}</v-alert>
      <div class="text-overline text-primary mb-2">{{ route.meta.module === 'M03' ? 'M03' : `FASE 1 / ${route.meta.module || 'M01'}` }}</div>
      <h1 class="text-h4 font-weight-bold mb-6">{{ route.meta.title }}</h1>
      <router-view :key="route.path" />
    </v-container></v-main>
    <v-footer class="text-caption text-medium-emphasis justify-center">Gestión del taller · Acceso limitado al taller de cada usuario</v-footer>
  </v-app>
</template>
