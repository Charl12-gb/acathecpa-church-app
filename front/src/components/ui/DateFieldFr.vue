<script setup lang="ts">
// Saisie d'une date à la française (jour / mois / année), identique quelle que soit la
// langue du navigateur (un <input type="date"> s'affiche en mm/jj/aaaa en anglais).
// v-model : « AAAA-MM-JJ » quand la date est complète et réelle, sinon chaîne vide ;
// v-model:incomplete : vrai si la date est commencée mais incomplète ou impossible
// (31 février…), pour que le formulaire le signale.
import { computed, ref, watch } from 'vue'

const props = withDefaults(defineProps<{
  modelValue?: string | null
  /** id du premier menu (jour), pour <label for="…">. */
  id?: string
  minYear?: number
  maxYear?: number
  invalid?: boolean
  /** Classe des menus : « form-select » (espace connecté), « pub-input » (pages publiques). */
  selectClass?: string
  describedby?: string
}>(), {
  modelValue: '',
  id: undefined,
  minYear: 1900,
  maxYear: () => new Date().getFullYear(),
  invalid: false,
  selectClass: 'form-select',
  describedby: undefined,
})

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void
  (e: 'update:incomplete', value: boolean): void
}>()

const MONTHS = [
  'janvier', 'février', 'mars', 'avril', 'mai', 'juin',
  'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre',
]
const days = Array.from({ length: 31 }, (_, i) => i + 1)
const years = computed(() => {
  const list: number[] = []
  for (let y = props.maxYear; y >= props.minYear; y -= 1) list.push(y)
  return list
})

const day = ref('')
const month = ref('')
const year = ref('')

const pad = (n: string | number) => String(n).padStart(2, '0')

/** Date réelle (pas de 31 avril) → « AAAA-MM-JJ », sinon ''. */
const isoOf = (d: string, m: string, y: string) => {
  if (!d || !m || !y) return ''
  const date = new Date(Number(y), Number(m) - 1, Number(d))
  if (date.getFullYear() !== Number(y) || date.getMonth() !== Number(m) - 1 || date.getDate() !== Number(d)) return ''
  return `${y}-${pad(m)}-${pad(d)}`
}

const current = computed(() => isoOf(day.value, month.value, year.value))
const started = computed(() => !!(day.value || month.value || year.value))

// Valeur reçue (date enregistrée du profil, remise à zéro du formulaire…).
watch(
  () => props.modelValue,
  value => {
    if ((value || '') === current.value) return
    const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value || '')
    day.value = match ? String(Number(match[3])) : ''
    month.value = match ? String(Number(match[2])) : ''
    year.value = match ? match[1] : ''
  },
  { immediate: true },
)

const changed = () => {
  emit('update:modelValue', current.value)
  emit('update:incomplete', started.value && !current.value)
}
</script>

<template>
  <div class="date-fr" role="group" :aria-describedby="describedby">
    <select
      :id="id"
      v-model="day"
      :class="[selectClass, 'date-fr-day', { 'is-invalid': invalid }]"
      aria-label="Jour"
      :aria-invalid="invalid || undefined"
      @change="changed"
    >
      <option value="">Jour</option>
      <option v-for="d in days" :key="d" :value="String(d)">{{ d }}</option>
    </select>
    <select
      v-model="month"
      :class="[selectClass, 'date-fr-month', { 'is-invalid': invalid }]"
      aria-label="Mois"
      :aria-invalid="invalid || undefined"
      @change="changed"
    >
      <option value="">Mois</option>
      <option v-for="(name, i) in MONTHS" :key="name" :value="String(i + 1)">{{ name }}</option>
    </select>
    <select
      v-model="year"
      :class="[selectClass, 'date-fr-year', { 'is-invalid': invalid }]"
      aria-label="Année"
      :aria-invalid="invalid || undefined"
      @change="changed"
    >
      <option value="">Année</option>
      <option v-for="y in years" :key="y" :value="String(y)">{{ y }}</option>
    </select>
  </div>
</template>

<style scoped>
.date-fr {
  display: grid;
  grid-template-columns: minmax(0, 0.8fr) minmax(0, 1.4fr) minmax(0, 1fr);
  gap: 8px;
}
.date-fr select {
  min-width: 0;
  padding-left: 10px;
  padding-right: 28px;
  background-position: right 9px center;
  text-overflow: ellipsis;
  cursor: pointer;
}
/* En erreur : pas d'icône rouge de Bootstrap dans chaque liste (elle cachait le jour
   et coupait l'année) ; la bordure rouge et le message sous le champ suffisent. */
.date-fr select.is-invalid:not([multiple]):not([size]) {
  --bs-form-select-bg-icon: none;
  padding-right: 28px;
  background-position: right 9px center;
  background-size: 16px 12px;
}
</style>
