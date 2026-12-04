import { createRouter, createWebHistory } from 'vue-router'
import { auth, cancelLogin, loginChallenge, restore } from './api'
import AuthView from './views/AuthView.vue'
import AuthenticatorSetupView from './views/AuthenticatorSetupView.vue'
import LoginVerificationView from './views/LoginVerificationView.vue'
import UsersView from './views/UsersView.vue'
import UserForm from './views/UserForm.vue'
import RolesView from './views/RolesView.vue'
import ProfileView from './views/ProfileView.vue'
import DeniedView from './views/DeniedView.vue'
import RoleManagementView from './views/RoleManagementView.vue'
import WorkshopCreateView from './views/WorkshopCreateView.vue'
import WorkshopManagementView from './views/WorkshopManagementView.vue'
import ClientsView from './views/ClientsView.vue'
import ClientForm from './views/ClientForm.vue'
import VehiclesView from './views/VehiclesView.vue'
import VehicleDetail from './views/VehicleDetail.vue'
import ClientVehiclesView from './views/ClientVehiclesView.vue'
import OwnVehiclesView from './views/OwnVehiclesView.vue'
import WorkOrdersView from './views/WorkOrdersView.vue'
import WorkOrderForm from './views/WorkOrderForm.vue'
import WorkOrderDetail from './views/WorkOrderDetail.vue'
export const router = createRouter({ history: createWebHistory(), routes: [
  { path: '/', redirect: '/perfil' },
  { path: '/login', component: AuthView, meta: { public: true, title: 'Iniciar sesión' } },
  { path: '/login/verificacion', component: LoginVerificationView, meta: { public: true, title: 'Verificación de seguridad' } },
  { path: '/registro', component: AuthView, meta: { public: true, title: 'Crear cuenta' } },
  { path: '/recuperar', component: AuthenticatorSetupView, meta: { public: true, title: 'Vincular o recuperar autenticador' } },
  { path: '/restablecer', redirect: { path: '/recuperar', hash: '' } },
  { path: '/confirmar-correo', component: AuthView, meta: { public: true, title: 'Confirmar correo' } },
  { path: '/confirmar-correo-taller', component: AuthView, meta: { public: true, title: 'Confirmar correo' } },
  { path: '/usuarios', component: UsersView, meta: { admin: true, title: 'Usuarios del taller' } },
  { path: '/usuarios/nuevo', component: UserForm, meta: { admin: true, title: 'Alta de usuario' } },
  { path: '/usuarios/:id/editar', component: UserForm, meta: { admin: true, title: 'Editar usuario' } },
  { path: '/roles', component: RolesView, meta: { admin: true, title: 'Roles y permisos' } },
  { path: '/administracion/roles', component: RoleManagementView, meta: { admin: true, title: 'Administración de roles' } },
  { path: '/talleres/nuevo', component: WorkshopCreateView, meta: { roles: ['admin','receptionist'], title: 'Alta del taller mecánico' } },
  { path: '/talleres', component: WorkshopManagementView, meta: { roles: ['admin','receptionist'], title: 'Administración de talleres' } },
  { path: '/clientes', component: ClientsView, meta: { roles: ['admin','receptionist'], module:'M02', title: 'Administración de clientes' } },
  { path: '/clientes/nuevo', component: ClientForm, meta: { roles: ['admin','receptionist'], module:'M02', title: 'Alta de cliente' } },
  { path: '/clientes/:id/editar', component: ClientForm, meta: { roles: ['admin','receptionist'], module:'M02', title: 'Actualizar cliente' } },
  { path: '/vehiculos', component: VehiclesView, meta: { roles: ['admin','receptionist','advisor','technician'], module:'M02', title: 'Consultar vehículos' } },
  { path: '/vehiculos/:id', component: VehicleDetail, meta: { roles: ['admin','receptionist','advisor','technician'], module:'M02', title: 'Ficha del vehículo' } },
  { path: '/clientes/:id/vehiculos', component: ClientVehiclesView, meta: { roles: ['admin','receptionist','advisor','technician'], module:'M02', title: 'Vehículos del cliente' } },
  { path: '/mis-vehiculos', component: OwnVehiclesView, meta: { roles: ['client'], module:'M02', title: 'Mis vehículos' } },
  { path: '/ordenes', component: WorkOrdersView, meta: { workOrders: true, module: 'M03', title: 'Órdenes de trabajo' } },
  { path: '/ordenes/nueva', component: WorkOrderForm, meta: { workOrders: true, roles: ['receptionist'], module: 'M03', title: 'Registrar recepción' } },
  { path: '/ordenes/:id', component: WorkOrderDetail, meta: { workOrders: true, module: 'M03', title: 'Detalle de la orden' } },
  { path: '/perfil', component: ProfileView, meta: { title: 'Perfil y sesiones' } },
  { path: '/403', component: DeniedView, meta: { title: 'Acceso denegado' } },
  { path: '/:pathMatch(.*)*', redirect: '/perfil' }
] })
router.beforeEach(async (to, from) => {
  if (from.path === '/login/verificacion' && to.path !== from.path) void cancelLogin()
  if (to.path === '/login/verificacion' && !loginChallenge.pending) return '/login'
  if (!auth.ready) await restore()
  if (!to.meta.public && !auth.user) return '/login'
  if (!to.meta.public && auth.user?.workshop_status === 'inactivo' && to.path !== '/perfil') return '/perfil'
  if (to.meta.admin && auth.user.role !== 'admin') return '/403'
  if (to.meta.roles && !to.meta.roles.includes(auth.user.role)) return '/403'
  if (to.meta.workOrders && !auth.user.work_orders) return '/403'
})
