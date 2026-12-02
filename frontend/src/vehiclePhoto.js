import {auth,restore} from './api'
export function vehicleBody(data,photo){
  const file=Array.isArray(photo)?photo[0]:photo
  if(!file)return data
  const body=new FormData()
  for(const [key,value]of Object.entries(data))if(value!==null&&value!==undefined)body.append(key,value)
  body.append('photo',file)
  return body
}
export async function fetchVehiclePhoto(path){
  if(!path)return ''
  if(!/^\/api\/vehicles\/\d+\/photo$/.test(path))throw Error('Ruta de foto inválida')
  let response=await fetch(path,{headers:{Authorization:`Bearer ${auth.token}`},credentials:'include'})
  if(response.status===401){await restore();response=await fetch(path,{headers:{Authorization:`Bearer ${auth.token}`},credentials:'include'})}
  if(!response.ok)throw Error('No se pudo cargar la foto del vehículo')
  return URL.createObjectURL(await response.blob())
}
