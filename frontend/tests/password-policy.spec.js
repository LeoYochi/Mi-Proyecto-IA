import {test,expect} from '@playwright/test'
for(const mode of ['alta','edicion','restablecer','perfil']){
 test(`contraseña ${mode}: contador y rango compartido`,async({page})=>{
  let writes=0
  const user={id:1,name:'Admin',role:'admin',workshop_id:1,email:'admin@example.com'}
  await page.route('**/api/**',async r=>{
   const path=new URL(r.request().url()).pathname
   if(path==='/api/auth/refresh')return r.fulfill({json:{access_token:'test',user}})
   if(path==='/api/roles')return r.fulfill({json:{roles:[{id:'technician',system_code:'technician',name:'Técnico',status:'activo'}]}})
   if(path==='/api/users/2'&&r.request().method()==='GET')return r.fulfill({json:{id:2,name:'Técnico',email:'tecnico@example.com',role:'technician',role_id:'technician',active:true}})
   if(path==='/api/me/sessions')return r.fulfill({json:[]})
   if(r.request().method()!=='GET'){writes++;expect(r.request().postDataJSON().password.length).toBe(6);return r.fulfill({status:path.startsWith('/api/users')?200:204,...(path.startsWith('/api/users')?{json:{id:2}}:{})})}
   return r.fulfill({json:{items:[],total:0}})
  })
  const paths={alta:'/usuarios/nuevo',edicion:'/usuarios/2/editar',restablecer:'/restablecer#token=token-largo-para-prueba-123',perfil:'/perfil'}
  await page.goto(paths[mode])
  if(mode==='alta'){await page.getByLabel('Nombre completo').fill('Técnico');await page.getByLabel('Correo electrónico').fill('tecnico@example.com')}
  if(mode==='perfil')await page.getByLabel('Contraseña actual',{exact:true}).fill('Clave123')
  const label=mode==='alta'?'Contraseña inicial':mode==='edicion'?'Nueva contraseña (opcional)':'Nueva contraseña'
  await page.getByLabel(label,{exact:true}).fill('123456789')
  if(['restablecer','perfil'].includes(mode))await page.getByLabel('Confirmar contraseña',{exact:true}).fill('123456789')
  const button=mode==='restablecer'?'Guardar contraseña':mode==='perfil'?'Actualizar contraseña':'Guardar usuario'
  await page.getByRole('button',{name:button,exact:true}).click();expect(writes).toBe(0)
  await expect(page.getByText('9 / 8',{exact:true}).first()).toBeVisible()
  await page.getByLabel(label,{exact:true}).fill('123456')
  if(['restablecer','perfil'].includes(mode))await page.getByLabel('Confirmar contraseña',{exact:true}).fill('123456')
  await page.getByRole('button',{name:button,exact:true}).click()
  await expect.poll(()=>writes).toBe(1)
 })
}
