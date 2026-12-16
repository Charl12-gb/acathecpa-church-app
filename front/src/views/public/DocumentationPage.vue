<script setup lang="ts">
// Documentation fonctionnelle de l'application, réservée aux personnes qui ont
// le code d'accès (vérifié par l'API : le code n'est jamais dans le site).
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import logoMark from '../../assets/logo-mark.png'
import {
  documentationCaptureUrl,
  fetchDocumentation,
  requestDocumentationAccess,
  type DocumentationResponse,
} from '../../services/api/documentation'
import {
  buildIndex,
  clearHighlights,
  highlightIn,
  renderChapter,
  searchDocumentation,
  type RenderedChapter,
} from '../../services/documentation/markdown'
import { getApiErrorMessage } from '../../services/api/errors'

const PASS_KEY = 'acathecpa-documentation'

const route = useRoute()
const router = useRouter()

// ── Laissez-passer ────────────────────────────────────────────────────────────
interface StoredPass { token: string; expiresAt: number }
const readPass = (): StoredPass | null => {
  try {
    const stored = JSON.parse(localStorage.getItem(PASS_KEY) || 'null') as StoredPass | null
    return stored && stored.token && stored.expiresAt > Date.now() ? stored : null
  } catch {
    return null
  }
}
const pass = ref<StoredPass | null>(readPass())

const code = ref('')
const showCode = ref(false)
const codeError = ref('')
const gateNotice = ref('')
const submitting = ref(false)

const unlock = async () => {
  codeError.value = ''
  if (!code.value.trim()) {
    codeError.value = "Saisissez le code d'accès."
    return
  }
  submitting.value = true
  try {
    const result = await requestDocumentationAccess(code.value.trim())
    pass.value = { token: result.token, expiresAt: Date.now() + result.expires_in * 1000 }
    localStorage.setItem(PASS_KEY, JSON.stringify(pass.value))
    code.value = ''
    gateNotice.value = ''
    await load()
  } catch (err: any) {
    codeError.value =
      err?.response?.status === 503
        ? "La documentation n'est pas disponible pour le moment."
        : getApiErrorMessage(err, "Le code n'a pas pu être vérifié. Réessayez dans un instant.")
  } finally {
    submitting.value = false
  }
}

const lock = (notice = '') => {
  localStorage.removeItem(PASS_KEY)
  pass.value = null
  doc.value = null
  gateNotice.value = notice
}

// ── Contenu ───────────────────────────────────────────────────────────────────
const doc = ref<DocumentationResponse | null>(null)
const loading = ref(false)
const loadError = ref('')

const load = async () => {
  if (!pass.value) return
  loading.value = true
  loadError.value = ''
  try {
    doc.value = await fetchDocumentation(pass.value.token)
  } catch (err: any) {
    const status = err?.response?.status
    if (status === 403) lock('Votre accès a expiré. Saisissez à nouveau le code.')
    else loadError.value = getApiErrorMessage(err, "La documentation n'a pas pu être chargée. Réessayez dans un instant.")
  } finally {
    loading.value = false
  }
}

const chapters = computed<RenderedChapter[]>(() => {
  if (!doc.value || !pass.value) return []
  const token = pass.value.token
  const index = buildIndex(doc.value.chapters)
  const sizes = doc.value.captures ?? {}
  return doc.value.chapters.map(c =>
    renderChapter(c, name => documentationCaptureUrl(name, token), index, name => sizes[name]),
  )
})

const currentSlug = computed(() => (typeof route.params.chapitre === 'string' ? route.params.chapitre : ''))
const currentIndex = computed(() => chapters.value.findIndex(c => c.slug === currentSlug.value))
const current = computed(() => chapters.value[currentIndex.value] ?? null)
const previous = computed(() => (currentIndex.value > 0 ? chapters.value[currentIndex.value - 1] : null))
const next = computed(() => {
  if (!chapters.value.length) return null
  if (currentIndex.value < 0) return currentSlug.value ? null : chapters.value[0]
  return chapters.value[currentIndex.value + 1] ?? null
})
const notFound = computed(() => !!currentSlug.value && chapters.value.length > 0 && !current.value)

const chapterNumber = (slug: string) => slug.slice(0, 2)
const totalFigures = computed(() => chapters.value.reduce((n, c) => n + c.figures, 0))
const updatedLabel = computed(() =>
  doc.value?.updated_at
    ? new Date(doc.value.updated_at).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })
    : '',
)

// Par où commencer, selon le profil (chapitres présents seulement).
const STARTERS = [
  { label: 'Je découvre le site', icon: 'bi-globe2', slugs: ['01-prise-en-main', '02-site-public'] },
  { label: 'Je suis étudiant', icon: 'bi-mortarboard', slugs: ['03-votre-compte', '04-espace-etudiant'] },
  { label: 'Je suis professeur', icon: 'bi-easel', slugs: ['05-professeur-cours', '06-professeur-direct-et-contenus', '08-assistant-ia'] },
  { label: "J'administre la plateforme", icon: 'bi-shield-check', slugs: ['07-administration', '09-reference'] },
]

// Chapitres renumérotés : les anciens liens mènent au bon chapitre.
const RENAMED: Record<string, string> = { '08-reference': '09-reference' }
watch(
  currentSlug,
  slug => {
    const target = RENAMED[slug]
    if (target) router.replace({ name: 'documentation', params: { chapitre: target }, query: route.query, hash: route.hash })
  },
  { immediate: true },
)
const starters = computed(() =>
  STARTERS.map(s => ({ ...s, chapters: chapters.value.filter(c => s.slugs.includes(c.slug)) })).filter(s => s.chapters.length),
)
const firstParagraph = (c: RenderedChapter) => {
  const intro = c.entries[0]
  const text = intro && intro.sectionId === c.slug ? intro.text : ''
  return text.length > 190 ? text.slice(0, 187).trimEnd() + '…' : text
}

// ── Recherche ─────────────────────────────────────────────────────────────────
const query = ref(typeof route.query.q === 'string' ? route.query.q : '')
const searchOpen = ref(false)
const activeResult = ref(0)
const searchInput = ref<HTMLInputElement | null>(null)
const results = computed(() => (query.value.trim().length >= 2 ? searchDocumentation(chapters.value, query.value) : []))
watch(results, () => (activeResult.value = 0))

const openResult = async (index: number) => {
  const result = results.value[index]
  if (!result) return
  searchOpen.value = false
  tocOpen.value = false
  const { chapterSlug, sectionId } = result.entry
  await router.push({
    name: 'documentation',
    params: { chapitre: chapterSlug },
    query: { q: query.value.trim() },
    hash: sectionId !== chapterSlug ? `#${sectionId}` : '',
  })
}

const onSearchKey = (event: KeyboardEvent) => {
  if (!results.value.length) return
  if (event.key === 'ArrowDown') {
    event.preventDefault()
    searchOpen.value = true
    activeResult.value = (activeResult.value + 1) % results.value.length
  } else if (event.key === 'ArrowUp') {
    event.preventDefault()
    activeResult.value = (activeResult.value - 1 + results.value.length) % results.value.length
  } else if (event.key === 'Enter') {
    event.preventDefault()
    openResult(activeResult.value)
  }
}

const clearSearch = () => {
  query.value = ''
  searchOpen.value = false
  if (route.query.q) router.replace({ query: {}, hash: route.hash })
}

// ── Lecture : défilement, surlignage, section en cours, agrandissement ────────
const article = ref<HTMLElement | null>(null)
const activeSection = ref('')
const tocOpen = ref(false)
const zoom = ref<{ src: string; alt: string } | null>(null)
// Section en cours : la dernière section dont le titre est passé sous la barre du haut.
const updateActiveSection = () => {
  const headings = article.value ? [...article.value.querySelectorAll<HTMLElement>('h2[id]')] : []
  let active = headings[0]?.id ?? ''
  for (const h of headings) {
    if (h.getBoundingClientRect().top <= 120) active = h.id
    else break
  }
  activeSection.value = active
}
let scrollFrame = 0
const onScroll = () => {
  if (scrollFrame) return
  scrollFrame = requestAnimationFrame(() => {
    scrollFrame = 0
    updateActiveSection()
  })
}

const highlightQuery = computed(() => (typeof route.query.q === 'string' ? route.query.q : ''))

const afterRender = async () => {
  await nextTick()
  const el = article.value
  if (!el) return
  if (highlightQuery.value) highlightIn(el, highlightQuery.value)
  else clearHighlights(el)

  const target = route.hash ? document.getElementById(decodeURIComponent(route.hash.slice(1))) : null
  if (target) target.scrollIntoView({ block: 'start' })
  else if (highlightQuery.value) el.querySelector('mark.doc-hit')?.scrollIntoView({ block: 'center' })
  else window.scrollTo({ top: 0 })

  updateActiveSection()
}

watch(() => [current.value?.slug, route.hash, highlightQuery.value], afterRender)

const onArticleClick = (event: MouseEvent) => {
  const target = event.target as HTMLElement
  const img = target.closest('img[data-zoom]') as HTMLImageElement | null
  if (img) {
    zoom.value = { src: img.src, alt: img.alt }
    return
  }
  // Renvoi vers un autre chapitre ou une section : navigation dans la page, sans rechargement.
  const link = target.closest('a.doc-xref') as HTMLAnchorElement | null
  if (link && !event.metaKey && !event.ctrlKey && !event.shiftKey) {
    event.preventDefault()
    router.push(link.getAttribute('href') || '/documentation')
  }
}

const onKey = (event: KeyboardEvent) => {
  const typing = /^(INPUT|TEXTAREA|SELECT)$/.test((event.target as HTMLElement)?.tagName || '')
  if (event.key === 'Escape') {
    if (zoom.value) zoom.value = null
    else if (searchOpen.value) searchOpen.value = false
    else if (tocOpen.value) tocOpen.value = false
  } else if (!typing && (event.key === '/' || ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k'))) {
    if (!pass.value) return
    event.preventDefault()
    searchInput.value?.focus()
    searchOpen.value = true
  }
}

// La page ne doit pas être référencée par les moteurs de recherche.
let robots: HTMLMetaElement | null = null
const previousTitle = document.title
onMounted(() => {
  document.title = 'Documentation — ACATHECPA'
  robots = document.createElement('meta')
  robots.name = 'robots'
  robots.content = 'noindex, nofollow'
  document.head.appendChild(robots)
  window.addEventListener('keydown', onKey)
  window.addEventListener('scroll', onScroll, { passive: true })
  load()
})
onBeforeUnmount(() => {
  document.title = previousTitle
  robots?.remove()
  window.removeEventListener('keydown', onKey)
  window.removeEventListener('scroll', onScroll)
  if (scrollFrame) cancelAnimationFrame(scrollFrame)
})
watch(chapters, afterRender)
</script>

<template>
  <!-- ═════ Code d'accès ═════ -->
  <div v-if="!pass" class="doc-gate">
    <div class="doc-gate-card">
      <RouterLink to="/" class="doc-gate-brand">
        <img :src="logoMark" alt="" width="60" height="40" />
        <span>ACATHECPA</span>
      </RouterLink>
      <h1>Documentation</h1>
      <p class="doc-gate-text">
        Le guide complet de l'application, page par page. Il est réservé : saisissez le code d'accès qui vous a été
        communiqué.
      </p>

      <div v-if="gateNotice" class="pub-alert pub-alert--info doc-gate-alert" role="status">
        <i class="bi bi-clock-history" aria-hidden="true"></i>
        <span>{{ gateNotice }}</span>
      </div>

      <form novalidate @submit.prevent="unlock">
        <label for="doc-code" class="pub-label">Code d'accès</label>
        <div class="doc-code-control">
          <input
            id="doc-code"
            v-model="code"
            :type="showCode ? 'text' : 'password'"
            class="pub-input"
            :class="{ 'is-invalid': codeError }"
            autocomplete="off"
            autocapitalize="characters"
            spellcheck="false"
            placeholder="Votre code"
            :aria-invalid="!!codeError"
            aria-describedby="doc-code-error"
          />
          <button
            type="button"
            class="doc-code-eye"
            :aria-label="showCode ? 'Masquer le code' : 'Afficher le code'"
            @click="showCode = !showCode"
          >
            <i :class="showCode ? 'bi bi-eye-slash' : 'bi bi-eye'" aria-hidden="true"></i>
          </button>
        </div>
        <p v-if="codeError" id="doc-code-error" class="pub-field-error" role="alert">{{ codeError }}</p>
        <button type="submit" class="pub-btn pub-btn--gold pub-btn--block doc-gate-submit" :disabled="submitting">
          <span v-if="submitting" class="spinner-border spinner-border-sm" aria-hidden="true"></span>
          {{ submitting ? 'Vérification…' : 'Ouvrir la documentation' }}
        </button>
      </form>
      <RouterLink to="/" class="doc-gate-back"><i class="bi bi-arrow-left" aria-hidden="true"></i> Retour au site</RouterLink>
    </div>
  </div>

  <!-- ═════ Documentation ═════ -->
  <div v-else class="doc-shell">
    <header class="doc-top">
      <button type="button" class="doc-icon-btn doc-toc-toggle" aria-label="Afficher le sommaire" @click="tocOpen = !tocOpen">
        <i class="bi bi-list" aria-hidden="true"></i>
      </button>
      <RouterLink :to="{ name: 'documentation' }" class="doc-brand">
        <img :src="logoMark" alt="" width="42" height="28" />
        <span class="doc-brand-name">ACATHECPA</span>
        <span class="doc-brand-tag">Documentation</span>
      </RouterLink>

      <div class="doc-search" @focusout="(e: FocusEvent) => { if (!(e.currentTarget as HTMLElement).contains(e.relatedTarget as Node)) searchOpen = false }">
        <i class="bi bi-search doc-search-icon" aria-hidden="true"></i>
        <input
          ref="searchInput"
          v-model="query"
          type="search"
          class="doc-search-input"
          placeholder="Rechercher dans la documentation…"
          aria-label="Rechercher dans la documentation"
          role="combobox"
          aria-autocomplete="list"
          :aria-expanded="searchOpen && query.trim().length >= 2"
          aria-controls="doc-results"
          @focus="searchOpen = true"
          @input="searchOpen = true"
          @keydown="onSearchKey"
        />
        <kbd class="doc-search-kbd" aria-hidden="true">/</kbd>
        <button v-if="query" type="button" class="doc-search-clear" aria-label="Effacer la recherche" @click="clearSearch">
          <i class="bi bi-x-lg" aria-hidden="true"></i>
        </button>

        <div v-if="searchOpen && query.trim().length >= 2" id="doc-results" class="doc-results" role="listbox">
          <p class="doc-results-count" aria-live="polite">
            {{ results.length ? `${results.length}${results.length === 40 ? '+' : ''} résultat${results.length > 1 ? 's' : ''}` : 'Aucun résultat' }}
          </p>
          <button
            v-for="(r, i) in results"
            :key="`${r.entry.chapterSlug}-${r.entry.sectionId}`"
            type="button"
            role="option"
            class="doc-result"
            :class="{ 'is-active': i === activeResult }"
            :aria-selected="i === activeResult"
            @mouseenter="activeResult = i"
            @click="openResult(i)"
          >
            <span class="doc-result-path">
              {{ r.entry.chapterTitle }}<template v-if="r.entry.sectionId !== r.entry.chapterSlug"> › {{ r.entry.sectionTitle }}</template>
            </span>
            <span class="doc-result-snippet" v-html="r.snippet"></span>
          </button>
          <p v-if="!results.length" class="doc-results-empty">
            Essayez un autre mot, par exemple le nom d'un bouton ou d'une page (« certificat », « quiz », « paiement »).
          </p>
        </div>
      </div>

      <RouterLink to="/" class="doc-top-link"><i class="bi bi-box-arrow-up-right" aria-hidden="true"></i><span>Aller au site</span></RouterLink>
      <button type="button" class="doc-icon-btn" title="Verrouiller la documentation" aria-label="Verrouiller la documentation" @click="lock()">
        <i class="bi bi-lock" aria-hidden="true"></i>
      </button>
    </header>

    <div class="doc-body">
      <div v-if="tocOpen" class="doc-toc-backdrop" @click="tocOpen = false"></div>
      <nav class="doc-toc" :class="{ 'is-open': tocOpen }" aria-label="Sommaire de la documentation">
        <p class="doc-toc-title">Sommaire</p>
        <ol class="doc-toc-list">
          <li v-for="c in chapters" :key="c.slug" :class="{ 'is-current': c.slug === currentSlug }">
            <RouterLink :to="{ name: 'documentation', params: { chapitre: c.slug } }" class="doc-toc-chapter" @click="tocOpen = false">
              <span class="doc-toc-num">{{ chapterNumber(c.slug) }}</span>
              <span>{{ c.title }}</span>
            </RouterLink>
            <ul v-if="c.slug === currentSlug" class="doc-toc-sections">
              <li v-for="s in c.sections.filter(s => s.level === 2)" :key="s.id">
                <RouterLink
                  :to="{ name: 'documentation', params: { chapitre: c.slug }, query: route.query, hash: `#${s.id}` }"
                  :class="{ 'is-active': s.id === activeSection }"
                  @click="tocOpen = false"
                >{{ s.title }}</RouterLink>
              </li>
            </ul>
          </li>
        </ol>
        <p v-if="updatedLabel" class="doc-toc-foot">
          {{ chapters.length }} chapitres · {{ totalFigures }} captures<br />Mise à jour le {{ updatedLabel }}
        </p>
      </nav>

      <main class="doc-main">
        <div v-if="loading" class="doc-state" role="status">
          <span class="spinner-border text-secondary" aria-hidden="true"></span>
          <p>Chargement de la documentation…</p>
        </div>

        <div v-else-if="loadError" class="doc-state">
          <div class="pub-alert pub-alert--error" role="alert">
            <i class="bi bi-exclamation-triangle-fill" aria-hidden="true"></i><span>{{ loadError }}</span>
          </div>
          <button type="button" class="pub-btn pub-btn--teal" @click="load">Réessayer</button>
        </div>

        <div v-else-if="notFound" class="doc-state">
          <h1 class="doc-h1">Chapitre introuvable</h1>
          <p>Ce chapitre n'existe pas ou a été renommé.</p>
          <RouterLink :to="{ name: 'documentation' }" class="pub-btn pub-btn--teal">Revenir au sommaire</RouterLink>
        </div>

        <!-- Accueil de la documentation -->
        <div v-else-if="!current && chapters.length" class="doc-home">
          <p class="doc-kicker">Guide de l'application</p>
          <h1 class="doc-h1">Documentation ACATHECPA</h1>
          <p class="doc-lead">
            Tout ce qu'il faut savoir pour utiliser la plateforme, de la découverte du site à l'administration :
            chaque page, chaque bouton, chaque règle, avec des captures d'écran. Utilisez le sommaire ou la recherche
            (touche <kbd>/</kbd>) pour aller droit au but.
          </p>

          <h2 class="doc-h2">Par où commencer ?</h2>
          <div class="doc-starters">
            <div v-for="s in starters" :key="s.label" class="doc-starter">
              <p class="doc-starter-title"><i :class="['bi', s.icon]" aria-hidden="true"></i> {{ s.label }}</p>
              <RouterLink v-for="c in s.chapters" :key="c.slug" :to="{ name: 'documentation', params: { chapitre: c.slug } }">
                {{ chapterNumber(c.slug) }} · {{ c.title }}
              </RouterLink>
            </div>
          </div>

          <h2 class="doc-h2">Les chapitres</h2>
          <div class="doc-cards">
            <RouterLink v-for="c in chapters" :key="c.slug" :to="{ name: 'documentation', params: { chapitre: c.slug } }" class="doc-card">
              <span class="doc-card-num">{{ chapterNumber(c.slug) }}</span>
              <span class="doc-card-title">{{ c.title }}</span>
              <span v-if="firstParagraph(c)" class="doc-card-text">{{ firstParagraph(c) }}</span>
              <span class="doc-card-meta">
                {{ c.sections.filter(s => s.level === 2).length }} sections · {{ c.figures }} captures
              </span>
            </RouterLink>
          </div>
        </div>

        <!-- Un chapitre -->
        <template v-else-if="current">
          <p class="doc-kicker">Chapitre {{ chapterNumber(current.slug) }}</p>
          <article ref="article" class="doc-article" v-html="current.html" @click="onArticleClick"></article>

          <nav class="doc-pager" aria-label="Chapitre précédent ou suivant">
            <RouterLink v-if="previous" :to="{ name: 'documentation', params: { chapitre: previous.slug } }" class="doc-pager-link">
              <span class="doc-pager-dir"><i class="bi bi-arrow-left" aria-hidden="true"></i> Chapitre précédent</span>
              <span class="doc-pager-title">{{ previous.title }}</span>
            </RouterLink>
            <span v-else></span>
            <RouterLink v-if="next" :to="{ name: 'documentation', params: { chapitre: next.slug } }" class="doc-pager-link doc-pager-link--next">
              <span class="doc-pager-dir">Chapitre suivant <i class="bi bi-arrow-right" aria-hidden="true"></i></span>
              <span class="doc-pager-title">{{ next.title }}</span>
            </RouterLink>
          </nav>
        </template>

        <div v-else-if="!loading && doc && !chapters.length" class="doc-state">
          <p>La documentation est en cours de rédaction.</p>
        </div>
      </main>
    </div>

    <!-- Capture agrandie -->
    <div v-if="zoom" class="doc-zoom" role="dialog" aria-modal="true" :aria-label="zoom.alt || 'Capture agrandie'" @click="zoom = null">
      <button type="button" class="doc-zoom-close" aria-label="Fermer"><i class="bi bi-x-lg" aria-hidden="true"></i></button>
      <figure @click.stop>
        <img :src="zoom.src" :alt="zoom.alt" />
        <figcaption v-if="zoom.alt">{{ zoom.alt }}</figcaption>
      </figure>
    </div>
  </div>
</template>

<style scoped lang="scss">
@use '../../styles/brand' as *;

/* ═════ Code d'accès ═════ */
.doc-gate {
  min-height: 100vh;
  display: grid;
  place-items: center;
  padding: 32px 16px;
  background:
    radial-gradient(circle at 85% 10%, rgba($gold, 0.16), transparent 45%),
    radial-gradient(circle at 10% 90%, rgba($teal, 0.35), transparent 50%),
    $night;
}
.doc-gate-card {
  width: 100%;
  max-width: 440px;
  padding: 36px 32px 28px;
  border-radius: 22px;
  background: $cream;
  color: $ink;
  box-shadow: 0 30px 80px rgba(0, 0, 0, 0.35);

  h1 {
    font-family: $display;
    font-size: 2rem;
    letter-spacing: -0.02em;
    margin: 18px 0 8px;
  }
}
.doc-gate-brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  color: $ink;
  font-family: $display;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-decoration: none;
}
.doc-gate-text {
  color: $muted;
  margin-bottom: 20px;
}
.doc-gate-alert {
  margin-bottom: 16px;
}
.doc-code-control {
  position: relative;

  .pub-input {
    padding-right: 48px;
    letter-spacing: 0.08em;
  }
  .is-invalid {
    border-color: $brick;
  }
}
.doc-code-eye {
  position: absolute;
  top: 50%;
  right: 6px;
  transform: translateY(-50%);
  width: 38px;
  height: 38px;
  border: 0;
  border-radius: 10px;
  background: transparent;
  color: $muted;

  &:hover,
  &:focus-visible {
    background: $sand;
    color: $ink;
  }
}
.doc-gate-submit {
  margin-top: 18px;
}
.doc-gate-back {
  display: inline-flex;
  gap: 6px;
  margin-top: 18px;
  color: $teal-ink;
  font-weight: 600;
  font-size: 0.9rem;
  text-decoration: none;

  &:hover {
    text-decoration: underline;
  }
}

/* ═════ Mise en page ═════ */
$top-h: 64px;
$toc-w: 290px;

.doc-shell {
  min-height: 100vh;
  background: $cream;
  color: $ink;
}
.doc-top {
  position: sticky;
  top: 0;
  z-index: 30;
  height: $top-h;
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 0 20px;
  background: $night;
  color: $cream;
  box-shadow: 0 1px 0 rgba(255, 255, 255, 0.06);
}
.doc-brand {
  display: flex;
  align-items: center;
  gap: 10px;
  color: $cream;
  text-decoration: none;
  flex-shrink: 0;
}
.doc-brand-name {
  font-family: $display;
  font-weight: 700;
  letter-spacing: 0.04em;
}
.doc-brand-tag {
  padding: 3px 10px;
  border-radius: 999px;
  background: rgba($gold, 0.16);
  color: $gold;
  font-size: 0.78rem;
  font-weight: 600;
}
.doc-icon-btn {
  width: 40px;
  height: 40px;
  display: grid;
  place-items: center;
  flex-shrink: 0;
  border: 1px solid rgba($cream, 0.16);
  border-radius: 12px;
  background: transparent;
  color: $cream;
  font-size: 1.1rem;

  &:hover,
  &:focus-visible {
    background: rgba($cream, 0.08);
  }
}
.doc-toc-toggle {
  display: none;
}
.doc-top-link {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: rgba($cream, 0.85);
  font-size: 0.9rem;
  text-decoration: none;
  white-space: nowrap;

  &:hover {
    color: $gold;
  }
}

/* Recherche */
.doc-search {
  position: relative;
  flex: 1;
  max-width: 560px;
  margin: 0 auto;
}
.doc-search-icon {
  position: absolute;
  left: 14px;
  top: 50%;
  transform: translateY(-50%);
  color: rgba($cream, 0.6);
  pointer-events: none;
}
.doc-search-input {
  width: 100%;
  height: 42px;
  padding: 0 70px 0 40px;
  border: 1px solid rgba($cream, 0.18);
  border-radius: 12px;
  background: rgba($cream, 0.08);
  color: $cream;
  font-size: 0.95rem;

  &::placeholder {
    color: rgba($cream, 0.55);
  }
  &:focus {
    outline: none;
    border-color: $gold;
    background: rgba($cream, 0.12);
    box-shadow: 0 0 0 3px rgba($gold, 0.2);
  }
  &::-webkit-search-cancel-button {
    display: none;
  }
}
.doc-search-kbd {
  position: absolute;
  right: 12px;
  top: 50%;
  transform: translateY(-50%);
  padding: 1px 8px;
  border: 1px solid rgba($cream, 0.25);
  border-radius: 6px;
  color: rgba($cream, 0.6);
  font-size: 0.75rem;
  background: transparent;
}
.doc-search-clear {
  position: absolute;
  right: 40px;
  top: 50%;
  transform: translateY(-50%);
  width: 26px;
  height: 26px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: rgba($cream, 0.75);
  font-size: 0.8rem;

  &:hover {
    background: rgba($cream, 0.12);
  }
}
.doc-results {
  position: absolute;
  top: calc(100% + 8px);
  left: 0;
  right: 0;
  max-height: min(70vh, 560px);
  overflow-y: auto;
  padding: 8px;
  border: 1px solid $line;
  border-radius: 16px;
  background: #fff;
  color: $ink;
  box-shadow: 0 24px 60px rgba($night, 0.25);
}
.doc-results-count {
  margin: 4px 10px 8px;
  color: $muted;
  font-size: 0.8rem;
  font-weight: 600;
}
.doc-results-empty {
  margin: 0 10px 8px;
  color: $muted;
  font-size: 0.88rem;
}
.doc-result {
  display: block;
  width: 100%;
  padding: 10px 12px;
  border: 0;
  border-radius: 10px;
  background: transparent;
  text-align: left;

  &.is-active {
    background: $sand;
  }
}
.doc-result-path {
  display: block;
  font-weight: 700;
  font-size: 0.88rem;
  color: $teal-ink;
}
.doc-result-snippet {
  display: block;
  margin-top: 2px;
  font-size: 0.84rem;
  color: $muted;
  line-height: 1.45;

  :deep(mark) {
    padding: 0 2px;
    border-radius: 3px;
    background: $gold-soft;
    color: $ink;
  }
}

/* Corps */
.doc-body {
  display: flex;
  align-items: flex-start;
}
.doc-toc {
  position: sticky;
  top: $top-h;
  flex: 0 0 $toc-w;
  height: calc(100vh - #{$top-h});
  overflow-y: auto;
  padding: 24px 18px 32px;
  background: $sand;
  border-right: 1px solid $line;
}
.doc-toc-title {
  margin: 0 8px 12px;
  font-size: 0.75rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: $muted;
}
.doc-toc-list {
  list-style: none;
  margin: 0;
  padding: 0;

  > li + li {
    margin-top: 2px;
  }
}
.doc-toc-chapter {
  display: flex;
  gap: 10px;
  padding: 8px 10px;
  border-radius: 10px;
  color: $ink;
  font-weight: 600;
  font-size: 0.92rem;
  line-height: 1.35;
  text-decoration: none;

  &:hover {
    background: rgba($teal, 0.08);
  }
  .is-current > & {
    background: $teal;
    color: #fff;

    .doc-toc-num {
      color: $gold;
    }
  }
}
.doc-toc-num {
  flex-shrink: 0;
  min-width: 22px;
  color: $teal-ink;
  font-variant-numeric: tabular-nums;
}
.doc-toc-sections {
  list-style: none;
  margin: 6px 0 10px;
  padding: 0 0 0 22px;
  border-left: 2px solid $line;
  margin-left: 20px;

  a {
    display: block;
    padding: 5px 10px;
    border-radius: 8px;
    color: $muted;
    font-size: 0.86rem;
    line-height: 1.35;
    text-decoration: none;

    &:hover {
      color: $ink;
      background: rgba($teal, 0.06);
    }
    &.is-active {
      color: $teal-ink;
      font-weight: 700;
    }
  }
}
.doc-toc-foot {
  margin: 20px 10px 0;
  color: $muted;
  font-size: 0.78rem;
  line-height: 1.5;
}
.doc-main {
  flex: 1;
  min-width: 0;
  padding: 40px 48px 80px;
}
.doc-state {
  max-width: 820px;
  margin: 60px auto;
  text-align: center;
  color: $muted;

  .pub-alert {
    text-align: left;
    margin-bottom: 16px;
  }
}

/* Accueil de la documentation */
.doc-home,
.doc-article,
.doc-pager,
.doc-kicker {
  max-width: 860px;
  margin-left: auto;
  margin-right: auto;
}
.doc-kicker {
  margin-bottom: 6px;
  color: $brick;
  font-size: 0.78rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}
.doc-lead {
  font-size: 1.1rem;
  color: $muted;
  line-height: 1.65;

  kbd {
    padding: 1px 7px;
    border: 1px solid $field;
    border-radius: 6px;
    background: #fff;
    color: $ink;
    font-size: 0.85em;
  }
}
.doc-starters {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 240px), 1fr));
  gap: 14px;
}
.doc-starter {
  padding: 18px;
  border: 1px solid $line;
  border-radius: 16px;
  background: #fff;

  a {
    display: block;
    padding: 4px 0;
    color: $teal-ink;
    font-weight: 600;
    font-size: 0.92rem;
    text-decoration: none;

    &:hover {
      text-decoration: underline;
    }
  }
}
.doc-starter-title {
  margin-bottom: 8px;
  font-weight: 700;

  i {
    color: $brick;
    margin-right: 4px;
  }
}
.doc-cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 250px), 1fr));
  gap: 14px;
}
.doc-card {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 20px;
  border: 1px solid $line;
  border-radius: 16px;
  background: #fff;
  color: $ink;
  text-decoration: none;
  transition: transform 0.2s $ease, box-shadow 0.2s $ease, border-color 0.2s;

  &:hover,
  &:focus-visible {
    transform: translateY(-2px);
    border-color: $teal;
    box-shadow: 0 14px 30px rgba($night, 0.08);
  }
}
.doc-card-num {
  font-family: $display;
  font-size: 1.6rem;
  font-weight: 700;
  color: $brick;
}
.doc-card-title {
  font-family: $display;
  font-weight: 700;
  font-size: 1.1rem;
  line-height: 1.3;
}
.doc-card-text {
  color: $muted;
  font-size: 0.88rem;
  line-height: 1.5;
}
.doc-card-meta {
  margin-top: auto;
  padding-top: 6px;
  color: $teal-ink;
  font-size: 0.8rem;
  font-weight: 600;
}

/* Titres (accueil et chapitres) */
.doc-h1,
.doc-article :deep(h1) {
  font-family: $display;
  font-size: clamp(2rem, 3.4vw, 2.6rem);
  letter-spacing: -0.02em;
  line-height: 1.15;
  margin: 0 0 18px;
}
.doc-h2,
.doc-article :deep(h2) {
  font-family: $display;
  font-size: 1.6rem;
  letter-spacing: -0.01em;
  line-height: 1.25;
  margin: 48px 0 14px;
  padding-top: 18px;
  border-top: 1px solid $line;
}

/* Contenu d'un chapitre */
.doc-article {
  font-size: 1.02rem;
  line-height: 1.72;

  :deep(h1),
  :deep(h2),
  :deep(h3),
  :deep(h4) {
    scroll-margin-top: calc(#{$top-h} + 16px);
  }
  :deep(h3) {
    font-family: $display;
    font-size: 1.22rem;
    margin: 32px 0 10px;
  }
  :deep(h4) {
    font-size: 1.02rem;
    font-weight: 700;
    margin: 24px 0 8px;
  }
  :deep(p),
  :deep(ul),
  :deep(ol) {
    margin: 0 0 14px;
  }
  :deep(ul),
  :deep(ol) {
    padding-left: 1.4em;
  }
  :deep(li) {
    margin-bottom: 4px;
  }
  :deep(li > ul),
  :deep(li > ol) {
    margin: 4px 0 0;
  }
  :deep(strong) {
    color: $ink;
    font-weight: 700;
  }
  :deep(code) {
    padding: 1px 6px;
    border-radius: 6px;
    background: $sand;
    color: $teal-ink;
    font-size: 0.88em;
  }
  :deep(hr) {
    border: 0;
    border-top: 1px solid $line;
    margin: 32px 0;
  }
  :deep(blockquote) {
    margin: 0 0 16px;
    padding: 10px 18px;
    border-left: 4px solid $line;
    color: $muted;
  }

  /* Captures */
  :deep(.doc-figure) {
    margin: 22px 0 26px;

    img {
      display: block;
      max-width: 100%;
      height: auto;
      margin: 0 auto;
      border: 1px solid $line;
      border-radius: 12px;
      background: #fff;
      box-shadow: 0 12px 30px rgba($night, 0.08);
      cursor: zoom-in;
    }
    figcaption {
      margin-top: 10px;
      text-align: center;
      color: $muted;
      font-size: 0.86rem;
      line-height: 1.45;
    }
  }

  /* Encadrés */
  :deep(.doc-callout) {
    position: relative;
    margin: 18px 0;
    padding: 14px 18px 14px 50px;
    border-radius: 14px;
    border: 1px solid transparent;

    &::before {
      position: absolute;
      left: 18px;
      top: 14px;
      font-family: 'bootstrap-icons';
      font-size: 1.1rem;
      line-height: 1.6;
    }
    p:last-child {
      margin-bottom: 0;
    }
  }
  :deep(.doc-callout--astuce) {
    background: $teal-soft;
    border-color: rgba($teal, 0.25);
    &::before { content: '\F46B'; color: $teal-ink; } // lightbulb
  }
  :deep(.doc-callout--savoir) {
    background: #fff;
    border-color: $line;
    &::before { content: '\F431'; color: $teal; } // info-circle
  }
  :deep(.doc-callout--important) {
    background: $gold-soft;
    border-color: rgba($gold, 0.6);
    &::before { content: '\F333'; color: #7a5a00; } // exclamation-circle
  }
  :deep(.doc-callout--attention) {
    background: $brick-soft;
    border-color: rgba($brick, 0.3);
    &::before { content: '\F33B'; color: $brick; } // exclamation-triangle
  }

  /* Tableaux */
  :deep(.doc-table) {
    margin: 16px 0 20px;
    overflow-x: auto;
    border: 1px solid $line;
    border-radius: 12px;
    background: #fff;
  }
  :deep(table) {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.92rem;
    line-height: 1.5;
  }
  :deep(th),
  :deep(td) {
    padding: 10px 14px;
    border-bottom: 1px solid $line;
    text-align: left;
    vertical-align: top;
  }
  :deep(th) {
    background: $sand;
    font-weight: 700;
    white-space: nowrap;
  }
  :deep(tr:last-child td) {
    border-bottom: 0;
  }

  /* Renvois vers un chapitre ou une section */
  :deep(a.doc-xref) {
    color: $teal-ink;
    text-decoration: underline;
    text-decoration-color: rgba($teal, 0.35);
    text-underline-offset: 3px;

    &:hover {
      text-decoration-color: $teal;
    }
  }

  /* Mots trouvés par la recherche */
  :deep(mark.doc-hit) {
    padding: 0 2px;
    border-radius: 3px;
    background: $gold;
    color: $ink;
  }
}

/* Chapitre précédent / suivant */
.doc-pager {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
  margin-top: 56px;
}
.doc-pager-link {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 16px 18px;
  border: 1px solid $line;
  border-radius: 14px;
  background: #fff;
  color: $ink;
  text-decoration: none;

  &:hover {
    border-color: $teal;
  }
}
.doc-pager-link--next {
  text-align: right;
  grid-column: 2;
}
.doc-pager-dir {
  color: $muted;
  font-size: 0.82rem;
}
.doc-pager-title {
  font-family: $display;
  font-weight: 700;
}

/* Capture agrandie */
.doc-zoom {
  position: fixed;
  inset: 0;
  z-index: 60;
  display: grid;
  place-items: center;
  padding: 24px;
  background: rgba($night, 0.88);
  cursor: zoom-out;

  figure {
    margin: 0;
    max-width: min(1400px, 100%);
    cursor: default;
  }
  img {
    display: block;
    max-width: 100%;
    max-height: calc(100vh - 110px);
    margin: 0 auto;
    border-radius: 10px;
    background: #fff;
  }
  figcaption {
    margin-top: 12px;
    text-align: center;
    color: $cream;
    font-size: 0.9rem;
  }
}
.doc-zoom-close {
  position: absolute;
  top: 16px;
  right: 16px;
  width: 44px;
  height: 44px;
  border: 0;
  border-radius: 12px;
  background: rgba($cream, 0.12);
  color: $cream;
  font-size: 1.1rem;
}

/* ═════ Tablette et téléphone ═════ */
@media (max-width: 1024px) {
  .doc-toc-toggle {
    display: grid;
  }
  .doc-toc {
    position: fixed;
    z-index: 40;
    top: $top-h;
    left: 0;
    bottom: 0;
    width: min(320px, 86vw);
    height: auto;
    transform: translateX(-100%);
    transition: transform 0.25s $ease;
    box-shadow: 20px 0 50px rgba($night, 0.2);

    &.is-open {
      transform: none;
    }
  }
  .doc-toc-backdrop {
    position: fixed;
    inset: $top-h 0 0 0;
    z-index: 35;
    background: rgba($night, 0.4);
  }
  .doc-main {
    padding: 28px 24px 64px;
  }
}
@media (max-width: 720px) {
  .doc-top {
    gap: 10px;
    padding: 0 12px;
  }
  .doc-brand-name,
  .doc-top-link span,
  .doc-search-kbd {
    display: none;
  }
  .doc-brand-tag {
    display: none;
  }
  .doc-search-input {
    padding-right: 40px;
  }
  .doc-search-clear {
    right: 8px;
  }
  .doc-results {
    position: fixed;
    top: $top-h;
    left: 8px;
    right: 8px;
  }
  .doc-main {
    padding: 22px 16px 56px;
  }
  .doc-article {
    font-size: 0.98rem;
  }
  .doc-pager {
    grid-template-columns: 1fr;
  }
  .doc-pager-link--next {
    grid-column: 1;
  }
}

/* Impression : le chapitre seul */
@media print {
  .doc-top,
  .doc-toc,
  .doc-pager {
    display: none !important;
  }
  .doc-main {
    padding: 0;
  }
  .doc-article :deep(.doc-figure) {
    break-inside: avoid;
  }
}
</style>
