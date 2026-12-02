<script setup>
import {onMounted,onBeforeUnmount,ref,computed,watch} from 'vue'
import VehiclePhotoInput from './VehiclePhotoInput.vue'
import {vehicleBody,fetchVehiclePhoto} from '../vehiclePhoto'
import ConfirmActionDialog from '../components/ConfirmActionDialog.vue'
const photo=ref(null), photoUrl=ref(''), photoError=ref('')
onBeforeUnmount(()=>{if(photoUrl.value)URL.revokeObjectURL(photoUrl.value)})
import {useRoute} from 'vue-router'
import {api,auth} from '../api'
const route=useRoute(), summary=ref(null), history=ref([]), error=ref(''), message=ref(''), busy=ref(false), form=ref(), data=ref({}), ownerId=ref(null), clients=ref([]), clientSearch=ref(''), confirm=ref(false)
const historyPage=ref(1), historySize=ref(20), historyTotal=ref(0), historyBusy=ref(false)
let historyRequest=0
const editable=computed(()=>['admin','receptionist'].includes(auth.user.role))
const active=computed(()=>summary.value?.vehicle.status==='activo')
const headers=[{title:'Cliente',key:'client_name'},{title:'Inicio (UTC)',key:'started_at'},{title:'Fin (UTC)',key:'ended_at'},{title:'Vigente',key:'current'}]
async function loadHistory() {
  const id = ++historyRequest
  historyBusy.value = true
  try {
    const result = await api(`/vehicles/${route.params.id}/ownership-history?page=${historyPage.value}&size=${historySize.value}`)
    if (id === historyRequest) {
      history.value = result.items
      historyTotal.value = result.total ?? result.items.length
    }
  } catch (e) {
    if (id === historyRequest) error.value = e.message
  } finally {
    if (id === historyRequest) historyBusy.value = false
  }
}
watch([historyPage,historySize],loadHistory)
async function load(){const [s]=await Promise.all([api(`/vehicles/${route.params.id}/summary`),loadHistory()]);summary.value=s;data.value={vin:s.vehicle.vin,plate:s.vehicle.plate,brand:s.vehicle.brand,model:s.vehicle.model,version:s.vehicle.version,year:s.vehicle.year,color:s.vehicle.color,mileage:s.vehicle.mileage};photoError.value='';if(photoUrl.value)URL.revokeObjectURL(photoUrl.value);photoUrl.value='';try{photoUrl.value=await fetchVehiclePhoto(s.vehicle.foto_url)}catch(e){photoError.value=e.message}}
async function searchClients(){try{const r=await api(`/clients?search=${encodeURIComponent(clientSearch.value||'')}&size=100`);clients.value=r.items.filter(c=>c.status==='activo').map(c=>({title:`${c.id} · ${c.name}`,value:c.id}))}catch(e){error.value=e.message}}
async function run(action,text){busy.value=true;error.value='';message.value='';try{await action();await load();message.value=text}catch(e){error.value=e.message}finally{busy.value=false}}
async function save(){if(!(await form.value.validate()).valid)return;await run(async()=>{const {vin,...body}=data.value;await api(`/vehicles/${route.params.id}`,'PUT',vehicleBody(body,photo.value));photo.value=null},'Vehículo actualizado.')}
async function changeOwner(){if(!ownerId.value)return;await run(()=>api(`/vehicles/${route.params.id}/owner`,'POST',{client_id:ownerId.value}),'Propietario actualizado. Se conservó la relación anterior.');ownerId.value=null}
async function deactivate(){confirm.value=false;await run(()=>api(`/vehicles/${route.params.id}/desactivar`,'POST'),'Vehículo desactivado.')}
onMounted(async()=>{busy.value=true;try{await load();if(editable.value)await searchClients()}catch(e){error.value=e.message}finally{busy.value=false}})
</script>
<template>
  <v-alert v-if="error" type="error" class="mb-4">{{error}}</v-alert><v-alert v-if="message" type="success" class="mb-4">{{message}}</v-alert>
  <template v-if="summary">
    <v-card class="pa-6 mb-5"><h2 class="text-h6 mb-4">Resumen del vehículo</h2><p class="mb-3">{{summary.vehicle.vin}} · {{summary.vehicle.plate}}</p><v-chip class="mb-4" :color="active?'primary':'grey'">{{summary.vehicle.status}}</v-chip>
      <v-img v-if="photoUrl" :src="photoUrl" alt="Foto del vehículo" height="320" max-height="320" class="mb-4" />
      <v-alert v-if="photoError" type="warning" class="mb-4">{{photoError}}</v-alert>
      <p>VIN del sistema: {{summary.vehicle.system_vin}}</p>
      <p>{{summary.vehicle.brand}} · {{summary.vehicle.model}} · {{summary.vehicle.version}} · {{summary.vehicle.year}}</p>
      <p>Color: {{summary.vehicle.color}} · Kilometraje: {{summary.vehicle.mileage}}</p>
      <p class="mt-3">Propietario vigente: {{summary.current_client?.name||'Sin relación vigente'}}</p><p v-if="summary.current_client">Status del cliente: {{summary.current_client.status}}</p>
      <p class="mt-3">{{summary.available_for_new_operations?'Disponible para nuevas operaciones':'No disponible para nuevas operaciones'}}</p>
      <v-btn v-if="summary.current_client" :to="`/clientes/${summary.current_client.id}/vehiculos`" variant="text" class="mt-3">Consultar vehículos del cliente</v-btn>
      <v-btn v-if="auth.user.role==='admin'" color="error" variant="tonal" class="mt-3" :disabled="!active||busy" @click="confirm=true">Desactivar vehículo</v-btn>
    </v-card>
    <v-card v-if="editable" class="pa-6 mb-5"><h2 class="text-h6 mb-4">Actualizar vehículo</h2><v-alert v-if="!active" type="warning" variant="tonal" class="mb-4">El vehículo debe estar activo para modificarlo o cambiar propietario.</v-alert>
      <v-form ref="form" @submit.prevent="save"><v-text-field :model-value="data.vin" label="VIN" readonly persistent-hint hint="El VIN es un identificador inmutable." />
      <v-text-field v-model="data.plate" label="Placa" :disabled="!active||busy" :rules="[v=>/^[A-Z0-9]{3,20}$/.test(v.toUpperCase().replace(/[\s-]+/g,''))||'Placa inválida']" />
      <v-text-field v-model="data.brand" label="Marca" maxlength="80" :disabled="!active||busy" :rules="[v=>!!v?.trim()||'Campo obligatorio']" /><v-text-field v-model="data.model" label="Modelo" maxlength="80" :disabled="!active||busy" :rules="[v=>!!v?.trim()||'Campo obligatorio']" /><v-text-field v-model="data.version" label="Versión" maxlength="80" :disabled="!active||busy" :rules="[v=>!!v?.trim()||'Campo obligatorio']" />
      <v-text-field v-model.number="data.year" label="Año" type="number" min="1886" max="2100" :disabled="!active||busy" :rules="[v=>Number.isInteger(Number(v))&&Number(v)>=1886&&Number(v)<=2100||'Año inválido']" />
      <v-text-field v-model="data.color" label="Color" maxlength="50" :disabled="!active||busy" :rules="[v=>!!v?.trim()||'Campo obligatorio']" /><v-text-field v-model.number="data.mileage" label="Kilometraje" type="number" min="0" max="2000000" :disabled="!active||busy" :rules="[v=>v != null && String(v).trim() !== '' && Number.isInteger(Number(v))&&Number(v)>=0&&Number(v)<=2000000||'Kilometraje inválido']" />
      <VehiclePhotoInput v-model="photo" :disabled="!active||busy" />
      <v-btn color="primary" type="submit" :loading="busy" :disabled="!active">Actualizar vehículo</v-btn></v-form>
    </v-card>
    <v-card v-if="editable" class="pa-6 mb-5"><h2 class="text-h6 mb-4">Cambiar propietario</h2><v-form @submit.prevent="searchClients"><v-text-field v-model="clientSearch" label="Buscar cliente activo por nombre, email o teléfono" :disabled="!active||busy" /><v-btn type="submit" variant="tonal" :disabled="!active||busy">Buscar clientes</v-btn></v-form>
      <v-select v-model="ownerId" label="Nuevo propietario" :items="clients" :disabled="!active||busy" class="mt-4" no-data-text="No se encontraron clientes activos" />
      <p class="mb-4">El cambio cerrará la relación vigente y conservará su historial.</p><v-btn color="primary" :disabled="!ownerId||!active" :loading="busy" @click="changeOwner">Cambiar propietario</v-btn>
    </v-card>
    <v-card class="pa-6"><h2 class="text-h6 mb-4">Historial de propietarios</h2><v-data-table-server v-model:page="historyPage" v-model:items-per-page="historySize" :headers="headers" :items="history" :items-length="historyTotal" :items-per-page-options="[10,20,50,100]" :loading="historyBusy" disable-sort items-per-page-text="Filas por página" page-text="{0}-{1} de {2}" no-data-text="Sin relaciones registradas"><template #item.ended_at="{item}">{{item.ended_at||'Sin fecha de fin'}}</template><template #item.current="{item}">{{item.ended_at?'No':'Sí'}}</template></v-data-table-server></v-card>
  </template>
  <ConfirmActionDialog v-model="confirm" title="Desactivar vehículo" message="Se conservarán sus datos y el historial. Quedará excluido de nuevas operaciones." confirm-text="Desactivar vehículo" confirm-color="error" :loading="busy" @confirm="deactivate" />
</template>


