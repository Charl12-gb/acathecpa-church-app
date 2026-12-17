<script lang="ts">
import { ref } from 'vue'

// Une seule infobulle ouverte à la fois sur la page.
const openedId = ref<number | null>(null)
let nextId = 0
</script>

<script setup lang="ts">
// Infobulle de biographie : s'ouvre au survol de l'élément (souris), quand il reçoit le
// focus au clavier, et au toucher sur téléphone (toucher à nouveau ou à côté la ferme).
// Elle reste toujours dans l'écran (bords gauche, droit, haut et bas).
import { computed, nextTick, onBeforeUnmount, watch } from 'vue'

// Les classes données par la page vont sur l'élément survolé (pas sur l'infobulle).
defineOptions({ inheritAttrs: false })

const props = withDefaults(defineProps<{
  /** Texte de la biographie ; vide : pas d'infobulle. */
  text?: string | null
  /** Titre de l'infobulle (nom de la personne). */
  title?: string
  /** Balise de l'élément survolé. */
  tag?: string
}>(), {
  text: '',
  title: '',
  tag: 'div',
})

const id = (nextId += 1)
const tipId = `bio-tooltip-${id}`
const enabled = computed(() => !!props.text?.trim())
const isOpen = computed(() => enabled.value && openedId.value === id)

const trigger = ref<HTMLElement | null>(null)
const tip = ref<HTMLElement | null>(null)
const placement = ref<'top' | 'bottom'>('top')
const position = ref({ top: 0, left: 0, width: 320, arrow: 160, maxHeight: 0 })

const MARGIN = 8 // distance minimale aux bords de l'écran
const GAP = 12 // distance entre l'élément et l'infobulle (la flèche y loge)
const MAX_WIDTH = 360

let hideTimer: ReturnType<typeof setTimeout> | undefined
let lastPointer = ''

const open = () => {
  if (!enabled.value) return
  clearTimeout(hideTimer)
  openedId.value = id
}
const close = () => {
  clearTimeout(hideTimer)
  if (openedId.value === id) openedId.value = null
}
const closeSoon = () => {
  clearTimeout(hideTimer)
  hideTimer = setTimeout(close, 150)
}

const clamp = (value: number, min: number, max: number) => Math.min(Math.max(value, min), max)

/** Bas de la barre de navigation collée en haut de l'écran (l'infobulle ne passe pas dessous). */
const stickyHeaderBottom = (box: HTMLElement, vw: number): number => {
  if (typeof document.elementFromPoint !== 'function') return 0
  box.style.pointerEvents = 'none'
  let el = document.elementFromPoint(vw / 2, 1) as HTMLElement | null
  box.style.pointerEvents = ''
  while (el && el !== document.body) {
    const pos = getComputedStyle(el).position
    if (pos === 'fixed' || pos === 'sticky') {
      const r = el.getBoundingClientRect()
      return r.top <= 1 && r.bottom < window.innerHeight / 2 ? r.bottom : 0
    }
    el = el.parentElement
  }
  return 0
}

/** Place l'infobulle au-dessus (ou au-dessous) de l'élément, sans sortir de l'écran. */
const place = () => {
  const el = trigger.value
  const box = tip.value
  if (!el || !box) return
  const rect = el.getBoundingClientRect()
  const vw = document.documentElement.clientWidth || window.innerWidth
  const vh = window.innerHeight
  if (rect.bottom < 0 || rect.top > vh) return close() // élément sorti de l'écran

  const width = Math.min(MAX_WIDTH, vw - 2 * MARGIN)
  box.style.width = `${width}px`
  box.style.maxHeight = 'none'
  const naturalHeight = box.offsetHeight

  const topLimit = stickyHeaderBottom(box, vw) + MARGIN
  const above = rect.top - GAP - topLimit
  const below = vh - rect.bottom - GAP - MARGIN
  const side = above >= naturalHeight ? 'top' : below >= naturalHeight ? 'bottom' : above > below ? 'top' : 'bottom'
  const room = Math.max(120, side === 'top' ? above : below)
  const height = Math.min(naturalHeight, room)
  const top = side === 'top' ? Math.max(topLimit, rect.top - GAP - height) : Math.min(rect.bottom + GAP, vh - MARGIN - height)
  const left = clamp(rect.left + rect.width / 2 - width / 2, MARGIN, vw - MARGIN - width)

  placement.value = side
  position.value = {
    top,
    left,
    width,
    arrow: clamp(rect.left + rect.width / 2 - left, 18, width - 18),
    maxHeight: naturalHeight > room ? room : 0,
  }
}

let frame = 0
const placeSoon = () => {
  cancelAnimationFrame(frame)
  frame = requestAnimationFrame(place)
}

const onOutsidePointer = (event: PointerEvent) => {
  const target = event.target as Node | null
  if (target && (trigger.value?.contains(target) || tip.value?.contains(target))) return
  close()
}
const onKeydown = (event: KeyboardEvent) => {
  if (event.key === 'Escape') close()
}

watch(isOpen, async opened => {
  if (opened) {
    await nextTick()
    place()
    // La carte se soulève au survol (0,35 s) : position recalée à la fin du mouvement.
    setTimeout(placeSoon, 380)
    window.addEventListener('scroll', placeSoon, { passive: true, capture: true })
    window.addEventListener('resize', placeSoon)
    document.addEventListener('pointerdown', onOutsidePointer)
    document.addEventListener('keydown', onKeydown)
  } else {
    window.removeEventListener('scroll', placeSoon, { capture: true })
    window.removeEventListener('resize', placeSoon)
    document.removeEventListener('pointerdown', onOutsidePointer)
    document.removeEventListener('keydown', onKeydown)
  }
})

// Souris : survol. Toucher : géré par le clic (pas de survol sur téléphone).
const onPointerEnter = (event: PointerEvent) => {
  if (event.pointerType === 'mouse') open()
}
const onPointerLeave = (event: PointerEvent) => {
  if (event.pointerType === 'mouse') closeSoon()
}
const onPointerDown = (event: PointerEvent) => {
  lastPointer = event.pointerType
}
const onClick = (event: MouseEvent) => {
  if (!enabled.value || lastPointer === 'mouse') return
  // Un lien de la carte (réseaux sociaux) garde son rôle.
  if ((event.target as HTMLElement | null)?.closest('a, button')) return
  if (isOpen.value) close()
  else open()
}

// Clavier : le focus ouvre l'infobulle (pas le focus donné par un toucher, géré au clic).
const focusFromKeyboard = (el: HTMLElement) => {
  try {
    return el.matches(':focus-visible')
  } catch {
    return lastPointer === ''
  }
}
const onFocusIn = () => {
  if (trigger.value && focusFromKeyboard(trigger.value)) open()
}
const onFocusOut = (event: FocusEvent) => {
  const next = event.relatedTarget as Node | null
  if (next && trigger.value?.contains(next)) return // focus sur un lien de la carte
  close()
}

onBeforeUnmount(() => {
  close()
  clearTimeout(hideTimer)
  cancelAnimationFrame(frame)
  window.removeEventListener('scroll', placeSoon, { capture: true })
  window.removeEventListener('resize', placeSoon)
  document.removeEventListener('pointerdown', onOutsidePointer)
  document.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <component
    :is="tag"
    v-bind="$attrs"
    ref="trigger"
    :class="{ 'bio-trigger': enabled, 'bio-trigger--open': isOpen }"
    :tabindex="enabled ? 0 : undefined"
    :aria-describedby="isOpen ? tipId : undefined"
    @pointerenter="onPointerEnter"
    @pointerleave="onPointerLeave"
    @pointerdown="onPointerDown"
    @click="onClick"
    @focusin="onFocusIn"
    @focusout="onFocusOut"
  >
    <slot :open="isOpen" :has-bio="enabled" />

    <!-- L'infobulle reste DANS l'élément survolé (un seul élément racine) : ainsi les
         styles « scoped » de la page (ex. .team-card) s'appliquent à cet élément.
         Teleport l'affiche quand même dans <body>, hors de la carte. -->
    <Teleport to="body">
      <Transition name="bio-fade">
        <div
          v-if="isOpen"
          :id="tipId"
          ref="tip"
          class="bio-tooltip"
          :class="`bio-tooltip--${placement}`"
          role="tooltip"
          :style="{
            top: `${position.top}px`,
            left: `${position.left}px`,
            width: `${position.width}px`,
            maxHeight: position.maxHeight ? `${position.maxHeight}px` : undefined,
            '--bio-arrow': `${position.arrow}px`,
          }"
          @pointerenter="open"
          @pointerleave="closeSoon"
        >
          <div class="bio-tooltip-body">
            <p v-if="title" class="bio-tooltip-title">{{ title }}</p>
            <p class="bio-tooltip-text">{{ text }}</p>
          </div>
          <span class="bio-tooltip-arrow" aria-hidden="true"></span>
        </div>
      </Transition>
    </Teleport>
  </component>
</template>

<style scoped lang="scss">
@use '../../styles/brand' as *;

.bio-trigger {
  cursor: help;
  &:focus-visible {
    outline: 3px solid rgba($teal, 0.55);
    outline-offset: 4px;
  }
}

.bio-tooltip {
  position: fixed;
  z-index: 1080;
  display: flex;
  flex-direction: column;
  border-radius: 16px;
  background: $night;
  color: $cream;
  box-shadow: 0 22px 48px -18px rgba($deep, 0.55), 0 6px 16px -8px rgba($deep, 0.35);
  text-align: left;
}
.bio-tooltip-body {
  min-height: 0;
  overflow-y: auto; // biographie très longue sur un petit écran
  padding: 18px 20px;
  overscroll-behavior: contain;
}
.bio-tooltip-title {
  margin: 0 0 8px;
  font-family: $display;
  font-size: 15px;
  font-weight: 700;
  color: $gold;
}
.bio-tooltip-text {
  margin: 0;
  font-size: 15px;
  line-height: 1.65;
  white-space: pre-line;
  overflow-wrap: anywhere;
}
.bio-tooltip-arrow {
  position: absolute;
  left: var(--bio-arrow);
  width: 14px;
  height: 14px;
  background: $night;
  transform: translateX(-50%) rotate(45deg);
}
.bio-tooltip--top .bio-tooltip-arrow {
  bottom: -6px;
  border-bottom-right-radius: 3px;
}
.bio-tooltip--bottom .bio-tooltip-arrow {
  top: -6px;
  border-top-left-radius: 3px;
}

.bio-fade-enter-active,
.bio-fade-leave-active {
  transition: opacity 0.2s ease, transform 0.2s $ease;
}
.bio-fade-enter-from,
.bio-fade-leave-to {
  opacity: 0;
}
.bio-tooltip--top.bio-fade-enter-from {
  transform: translateY(6px);
}
.bio-tooltip--bottom.bio-fade-enter-from {
  transform: translateY(-6px);
}
@media (prefers-reduced-motion: reduce) {
  .bio-fade-enter-active,
  .bio-fade-leave-active {
    transition: none;
  }
}
</style>
