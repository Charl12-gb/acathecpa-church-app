<script setup lang="ts">
// Fenêtre commune des actions de Claude : titre, progression pendant l'attente,
// boutons en bas et mentions obligatoires (brouillon à relire, données envoyées).
// Au centre (par défaut) ou en panneau à droite ; « réductible » : pendant que Claude
// travaille, fermer (croix, Échap, clic à côté) réduit le panneau sans arrêter Claude.
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import AiProgress from './AiProgress.vue'

const props = withDefaults(defineProps<{
  open: boolean
  title: string
  /** Demande en cours : fermeture et boutons bloqués. */
  busy?: boolean
  /** Phrase sous la barre de progression. */
  busyText?: string
  /** Action en cours (durée habituelle et étapes affichées). */
  busyAction?: string
  /** Change à chaque nouvelle demande d'une série : la progression repart de zéro. */
  busyKey?: string | number
  /** Début de la demande en cours (Date.now()), pour un panneau réduit puis rouvert. */
  busyStartedAt?: number
  size?: 'md' | 'lg' | 'xl'
  /** Fenêtre au centre, ou panneau sur le côté droit. */
  placement?: 'center' | 'right'
  /** Pendant que Claude travaille, la fenêtre peut être réduite (« close » est émis). */
  minimizable?: boolean
  /** Mentions sous la fenêtre : rédaction (par défaut) ou photos libres. */
  notices?: 'text' | 'photo'
}>(), {
  busy: false,
  busyText: 'Gardez cette fenêtre ouverte : cela peut prendre jusqu’à une minute.',
  busyAction: '',
  busyKey: 0,
  busyStartedAt: 0,
  size: 'lg',
  placement: 'center',
  minimizable: false,
  notices: 'text',
})

const emit = defineEmits<{ (e: 'close'): void }>()

const dialog = ref<HTMLElement | null>(null)
const titleId = `ai-dialog-${Math.random().toString(36).slice(2, 9)}`

const requestClose = () => {
  if (!props.busy || props.minimizable) emit('close')
}
/** Pendant le travail de Claude, la croix réduit le panneau au lieu de le fermer. */
const minimizing = computed(() => props.busy && props.minimizable)

// La page derrière ne défile pas pendant que la fenêtre est ouverte.
let previousOverflow = ''
watch(() => props.open, async (open) => {
  if (open) {
    previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    await nextTick()
    dialog.value?.focus()
  } else {
    document.body.style.overflow = previousOverflow
  }
}, { immediate: true })
onBeforeUnmount(() => {
  if (props.open) document.body.style.overflow = previousOverflow
})
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="ai-backdrop" :class="`ai-backdrop--${placement}`" @click.self="requestClose">
      <div
        ref="dialog"
        class="ai-dialog"
        :class="[`ai-dialog--${size}`, `ai-dialog--${placement}`]"
        role="dialog"
        aria-modal="true"
        :aria-labelledby="titleId"
        :aria-busy="busy"
        tabindex="-1"
        @keydown.esc.stop="requestClose"
      >
        <header class="ai-dialog-head">
          <span class="ai-dialog-icon" aria-hidden="true"><i class="bi bi-stars"></i></span>
          <h2 :id="titleId" class="ai-dialog-title">{{ title }}</h2>
          <button
            type="button"
            class="ai-dialog-close"
            :aria-label="minimizing ? 'Réduire : Claude continue de travailler' : 'Fermer'"
            :title="minimizing ? 'Réduire : Claude continue de travailler' : undefined"
            :disabled="busy && !minimizable"
            @click="requestClose"
          >
            <i class="bi" :class="minimizing ? 'bi-dash-lg' : 'bi-x-lg'" aria-hidden="true"></i>
          </button>
        </header>

        <div class="ai-dialog-body">
          <AiProgress v-if="busy" :action="busyAction" :hint="busyText" :run-key="busyKey" :started-at="busyStartedAt" />
          <slot />
        </div>

        <footer v-if="$slots.footer" class="ai-dialog-foot">
          <slot name="footer" />
        </footer>

        <div class="ai-notices">
          <template v-if="notices === 'photo'">
            <p><i class="bi bi-camera" aria-hidden="true"></i> Photos libres de droits fournies par Pexels : aucune image n’est créée par une IA.</p>
            <p><i class="bi bi-shield-check" aria-hidden="true"></i> Le crédit n’est débité que si la photo est bien importée.</p>
          </template>
          <template v-else>
            <p><i class="bi bi-pencil" aria-hidden="true"></i> Le texte proposé par Claude est un brouillon : relisez-le et corrigez-le avant de publier.</p>
            <p><i class="bi bi-shield-check" aria-hidden="true"></i> Ce que vous saisissez est envoyé à Claude (Anthropic) pour la rédaction. Les crédits ne sont débités que si Claude répond.</p>
          </template>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<!-- Styles communs à toutes les fenêtres de Claude (le contenu vient des composants qui les utilisent). -->
<style lang="scss">
@use "sass:color";

$ai: #6d28d9;
$ai-soft: #f3f0ff;
$primary: #2453a7;
$dark: #1a2332;
$gray: #6b7280;
$border: #dfe8f6;
$red: #dc2626;
$red-soft: #fef2f2;
$green: #16a34a;
$green-soft: #ecfdf5;

.ai-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1070;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  background: rgba(15, 23, 42, 0.55);
}
.ai-dialog {
  display: flex;
  flex-direction: column;
  width: 100%;
  max-height: calc(100vh - 32px);
  max-height: calc(100dvh - 32px);
  background: #fff;
  border-radius: 16px;
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.25);
  overflow: hidden;
  outline: none;
  &--md { max-width: 560px; }
  &--lg { max-width: 760px; }
  &--xl { max-width: 1040px; }
}

/* ── Panneau sur le côté droit ── */
.ai-backdrop--right {
  justify-content: flex-end;
  align-items: stretch;
  padding: 0;
  background: rgba(15, 23, 42, 0.4);
}
.ai-dialog--right {
  height: 100%;
  max-height: none;
  border-radius: 16px 0 0 16px;
  animation: ai-panel-in 0.25s ease-out;
  &.ai-dialog--md { max-width: 460px; }
  &.ai-dialog--lg { max-width: 540px; }
  &.ai-dialog--xl { max-width: 760px; }
}
@keyframes ai-panel-in {
  from { transform: translateX(40px); opacity: 0; }
}
.ai-dialog-head {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 16px 20px;
  border-bottom: 1px solid #eef2f7;
}
.ai-dialog-icon {
  flex-shrink: 0;
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: $ai-soft;
  color: $ai;
  font-size: 1.1rem;
}
.ai-dialog-title {
  flex: 1;
  margin: 0;
  font-size: 1.1rem;
  font-weight: 700;
  color: $dark;
  line-height: 1.3;
}
.ai-dialog-close {
  flex-shrink: 0;
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: $gray;
  cursor: pointer;
  &:hover:not(:disabled) { background: #f3f4f6; color: $dark; }
  &:disabled { opacity: 0.4; cursor: not-allowed; }
}
.ai-dialog-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 20px;
}
.ai-dialog-foot {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  align-items: center;
  gap: 8px;
  padding: 14px 20px;
  border-top: 1px solid #eef2f7;
  background: #fafbfd;
}
.ai-notices {
  padding: 10px 20px 14px;
  background: #fafbfd;
  border-top: 1px solid #eef2f7;
  p {
    display: flex;
    gap: 8px;
    margin: 4px 0 0;
    font-size: 0.78rem;
    color: $gray;
    line-height: 1.4;
  }
  i { flex-shrink: 0; margin-top: 1px; }
}

/* ── Petite roue d’attente (recherche de photos) ── */
.ai-spinner {
  flex-shrink: 0;
  width: 20px;
  height: 20px;
  border: 3px solid rgba($ai, 0.25);
  border-top-color: $ai;
  border-radius: 50%;
  animation: ai-spin 0.8s linear infinite;
  &--sm { width: 14px; height: 14px; border-width: 2px; }
}
@keyframes ai-spin { to { transform: rotate(360deg); } }

/* ── Formulaire ── */
.ai-field {
  margin-bottom: 16px;
  label, .ai-label {
    display: block;
    margin-bottom: 6px;
    font-size: 0.85rem;
    font-weight: 600;
    color: $dark;
  }
  input[type='text'], input[type='number'], input[type='search'], textarea, select {
    width: 100%;
    padding: 9px 12px;
    border: 1px solid #d1d9e6;
    border-radius: 10px;
    font-size: 0.9rem;
    color: $dark;
    background: #fff;
    &:focus { outline: none; border-color: $ai; box-shadow: 0 0 0 3px rgba($ai, 0.12); }
    &:disabled { background: #f6f7fb; }
  }
  textarea { resize: vertical; min-height: 70px; }
  .ai-hint { display: block; margin-top: 4px; font-size: 0.78rem; color: $gray; }
  .ai-field-error { display: block; margin-top: 4px; font-size: 0.8rem; color: $red; }
}
.ai-field-row {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 0 14px;
}
.ai-req { color: $red; }
.ai-checks {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 18px;
  label { display: inline-flex; align-items: center; gap: 6px; margin: 0; font-weight: 500; cursor: pointer; }
  input { accent-color: $ai; width: 16px; height: 16px; }
}
.ai-context {
  margin: 0 0 16px;
  padding: 10px 14px;
  border-radius: 10px;
  background: #f6f8fc;
  color: #374151;
  font-size: 0.86rem;
  overflow-wrap: anywhere;
}

/* ── Boutons ── */
.ai-btn-main, .ai-btn-light {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 9px 16px;
  border-radius: 10px;
  font-size: 0.86rem;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.15s, border-color 0.15s;
  &:disabled { opacity: 0.5; cursor: not-allowed; }
}
.ai-btn-main {
  border: 1px solid $ai;
  background: $ai;
  color: #fff;
  &:hover:not(:disabled) { background: color.adjust($ai, $lightness: -6%); }
}
.ai-btn-light {
  border: 1px solid #d1d5db;
  background: #fff;
  color: #374151;
  &:hover:not(:disabled) { background: #f3f4f6; }
}
.ai-btn-cost {
  padding: 1px 8px;
  border-radius: 20px;
  background: rgba(255, 255, 255, 0.22);
  font-size: 0.75rem;
  font-weight: 700;
  white-space: nowrap;
}

/* ── Aperçu ── */
.ai-preview-note {
  display: flex;
  gap: 8px;
  margin: 0 0 14px;
  padding: 10px 14px;
  border-radius: 10px;
  background: #eff6ff;
  color: #1e40af;
  font-size: 0.86rem;
  i { flex-shrink: 0; margin-top: 2px; }
}
.ai-preview {
  padding: 14px 16px;
  border: 1px solid $border;
  border-radius: 12px;
  background: #fff;
  color: $dark;
  font-size: 0.92rem;
  line-height: 1.6;
  overflow-wrap: anywhere;
  h2, h3, h4 { margin: 14px 0 6px; font-weight: 700; line-height: 1.3; }
  h2 { font-size: 1.15rem; }
  h3 { font-size: 1.02rem; }
  h4 { font-size: 0.95rem; }
  p { margin: 0 0 10px; }
  ul, ol { margin: 0 0 10px; padding-left: 22px; }
  blockquote { margin: 0 0 10px; padding-left: 12px; border-left: 3px solid $border; color: #4b5563; }
  > :first-child { margin-top: 0; }
  > :last-child { margin-bottom: 0; }
  &.is-text { white-space: pre-wrap; }
  &.is-empty { color: $gray; font-style: italic; }
}
.ai-compare {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
  margin-bottom: 14px;
  @media (max-width: 640px) { grid-template-columns: 1fr; }
}
.ai-compare-col h3 {
  margin: 0 0 6px;
  font-size: 0.78rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: $gray;
}
.ai-compare-col.is-after h3 { color: $ai; }
.ai-compare-col.is-after .ai-preview { border-color: rgba($ai, 0.35); background: #fdfcff; }
.ai-preview-scroll { max-height: 340px; overflow-y: auto; }

/* ── Erreurs ── */
.ai-alert {
  display: flex;
  gap: 10px;
  margin: 0 0 16px;
  padding: 12px 14px;
  border-radius: 10px;
  background: $red-soft;
  color: #991b1b;
  font-size: 0.88rem;
  i { flex-shrink: 0; margin-top: 2px; }
  a { color: #991b1b; font-weight: 700; }
  &--info { background: #eff6ff; color: #1e40af; a { color: #1e40af; } }
  &--success { background: $green-soft; color: #166534; }
}

@media (max-width: 575.98px) {
  .ai-backdrop { padding: 0; align-items: flex-end; }
  .ai-dialog { max-height: 100dvh; border-radius: 16px 16px 0 0; }
  // Panneau de droite : tout l'écran du téléphone.
  .ai-backdrop--right { align-items: stretch; }
  .ai-dialog--right { max-height: none; border-radius: 0; }
  .ai-dialog-body { padding: 16px; }
  .ai-dialog-foot { padding: 10px 16px; }
  // Boutons secondaires côte à côte, l'action principale en dessous, sur toute la largeur.
  .ai-dialog-foot > button { flex: 1 1 40%; padding: 9px 10px; }
  .ai-dialog-foot > .ai-btn-main { flex-basis: 100%; }
  .ai-notices { padding: 6px 16px 10px; }
  .ai-notices p { font-size: 0.72rem; margin-top: 2px; }
}

@media (prefers-reduced-motion: reduce) {
  .ai-spinner { animation-duration: 2s; }
  .ai-dialog--right { animation: none; }
}
</style>
