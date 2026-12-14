import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'

// Bootstrap 5 (CSS + JS, bundled: no CDN, no jQuery) and its icons
import 'bootstrap/dist/css/bootstrap.min.css'
import 'bootstrap-icons/font/bootstrap-icons.css'
// Bootstrap JS (menus déroulants, fenêtres, repliage du menu mobile)
import 'bootstrap/dist/js/bootstrap.bundle.min.js'

// Police des titres (page d'accueil, menu, pied de page), embarquée : pas de CDN
import '@fontsource-variable/bricolage-grotesque'

// Import global CSS
import './style.css'
// Charte des pages publiques (classes « pub- »)
import './styles/public.scss'

const app = createApp(App)

app.use(createPinia())
app.use(router)

app.mount('#app')
