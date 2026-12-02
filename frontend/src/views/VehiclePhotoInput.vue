<script setup>
import {computed,onBeforeUnmount,ref,watch} from 'vue'
const file=defineModel(),props=defineProps({disabled:Boolean}),preview=ref('')
const selected=computed(()=>Array.isArray(file.value)?file.value[0]:file.value)
watch(selected,f=>{if(preview.value)URL.revokeObjectURL(preview.value);preview.value=f?URL.createObjectURL(f):''})
function rule(){const f=selected.value;return !f||(['image/jpeg','image/png'].includes(f.type)&&/\.(jpe?g|png)$/i.test(f.name)&&f.size<=5242880)||'Usa JPG o PNG de máximo 5 MB'}
onBeforeUnmount(()=>{if(preview.value)URL.revokeObjectURL(preview.value)})
</script>
<template><v-file-input v-model="file" label="Foto del vehículo (opcional, JPG/PNG, máximo 5 MB)" accept="image/jpeg,image/png" show-size :disabled="props.disabled" :rules="[rule]" /><v-img v-if="preview" :src="preview" alt="Vista previa de la foto del vehículo" height="240" max-height="260" class="mb-4" /></template>

