import { createApp } from 'vue'
import { createVuetify } from 'vuetify'
import {
  VApp, VAppBar, VAppBarNavIcon, VAppBarTitle, VNavigationDrawer, VMain, VContainer, VFooter,
  VAlert, VAvatar, VBtn, VCard, VChip, VCol, VDivider, VForm, VIcon, VList, VListItem,
  VListItemSubtitle, VListItemTitle, VListSubheader, VRow, VSelect, VSwitch, VTextField, VDataTableServer,
  VDataTable, VDialog, VTextarea, VFileInput, VImg, VSnackbar
} from 'vuetify/components'
import * as directives from 'vuetify/directives'
import 'vuetify/styles'
import '@mdi/font/css/materialdesignicons.css'
import App from './App.vue'
import { router } from './router'
const components = { VApp, VAppBar, VAppBarNavIcon, VAppBarTitle, VNavigationDrawer, VMain, VContainer, VFooter,
  VAlert, VAvatar, VBtn, VCard, VChip, VCol, VDivider, VForm, VIcon, VList, VListItem,
  VListItemSubtitle, VListItemTitle, VListSubheader, VRow, VSelect, VSwitch, VTextField, VDataTableServer,
  VDataTable, VDialog, VTextarea, VFileInput, VImg, VSnackbar }
const vuetify = createVuetify({ components, directives, theme: { defaultTheme: 'taller', themes: { taller: {
  dark: false, colors: { primary: '#145E63', secondary: '#D38438', background: '#F2F5F5', surface: '#FFFFFF', error: '#B3261E' }
} } }, defaults: { VBtn: { rounded: 'lg', elevation: 0 }, VTextField: { variant: 'outlined', density: 'comfortable' }, VSelect: { variant: 'outlined' }, VCard: { rounded: 'xl', elevation: 0, border: true } } })
createApp(App).use(vuetify).use(router).mount('#app')
