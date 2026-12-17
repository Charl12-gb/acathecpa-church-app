<script setup lang="ts">
// « Modifier la section avec Claude » : la consigne s'applique au texte de la
// section et à ses leçons (même nombre de leçons, même ordre). Aperçu Avant /
// Après, puis « Remplacer » met les textes dans l'éditeur (sans enregistrer).
import { computed, ref, watch } from 'vue'
import AiDialog from './AiDialog.vue'
import AiErrorAlert from './AiErrorAlert.vue'
import AiInsufficientNotice from './AiInsufficientNotice.vue'
import AiLanguageField from './AiLanguageField.vue'
import { useAiRequest } from './useAiRequest'
import { useAiStore } from '../../stores/aiAssistant'
import { safeLessonHtml } from '../../services/course/lessonHtml'
import { plural } from '../../services/ui/plural'
import type { AiLanguage, SectionEditInput, SectionEditResult } from '../../services/api/ai'

const MAX_TOTAL = 60_000

const props = defineProps<{
  open: boolean
  course: SectionEditInput['course']
  section: SectionEditInput['section']
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'apply', value: SectionEditResult['section']): void
}>()

const ai = useAiStore()
const { running, error, generate, clearError } = useAiRequest()

const step = ref<'ask' | 'preview'>('ask')
const instruction = ref('')
const language = ref<AiLanguage>('fr')
const localError = ref('')
const proposal = ref<SectionEditResult['section'] | null>(null)

watch(() => props.open, (open) => {
  if (!open) return
  clearError()
  localError.value = ''
  step.value = 'ask'
  proposal.value = null
})

const totalLength = computed(() => {
  const s = props.section
  return JSON.stringify(props.course).length + s.title.length + (s.text_content?.length ?? 0)
    + s.lessons.reduce((n, l) => n + l.title.length + (l.content_body?.length ?? 0), 0) + instruction.value.length
})
const tooLong = computed(() => totalLength.value > MAX_TOTAL)

const send = async () => {
  clearError()
  localError.value = ''
  if (!instruction.value.trim()) {
    localError.value = 'Dites à Claude ce qu’il faut changer dans cette section.'
    return
  }
  if (tooLong.value) return
  const result = await generate('section_edit', {
    course: props.course,
    section: props.section,
    instruction: instruction.value.trim(),
    language: language.value,
  })
  if (!result) return
  if ((result.section?.lessons?.length ?? -1) !== props.section.lessons.length) {
    localError.value = 'La réponse de Claude ne garde pas les mêmes leçons : elle n’est pas utilisée. Réessayez.'
    return
  }
  proposal.value = result.section
  step.value = 'preview'
}

const replace = () => {
  if (!proposal.value) return
  emit('apply', proposal.value)
  emit('close')
}
const close = () => {
  if (!running.value) emit('close')
}
const html = (value: string | undefined) => safeLessonHtml(value || '')
</script>

<template>
  <AiDialog :open="open" title="Modifier la section avec Claude" :busy="running" busy-action="section_edit" size="xl" @close="close">
    <AiErrorAlert :error="error" />
    <p class="ai-context">
      <strong>Section :</strong> « {{ section.title }} » · {{ plural(section.lessons.length, 'leçon') }}
      <template v-if="course.title"> · <strong>Cours :</strong> « {{ course.title }} »</template>
    </p>

    <template v-if="step === 'ask'">
      <AiInsufficientNotice v-if="!error" action="section_edit" />
      <p v-if="tooLong" class="ai-alert" role="alert">
        <i class="bi bi-exclamation-triangle-fill" aria-hidden="true"></i>
        <span>Cette section est trop longue pour être modifiée en une fois (60 000 caractères au plus). Modifiez plutôt ses leçons une par une.</span>
      </p>
      <div class="ai-field">
        <label for="ai-section-instruction">Que faut-il changer dans cette section ? <span class="ai-req">*</span></label>
        <textarea id="ai-section-instruction" v-model="instruction" rows="3" maxlength="2000" :disabled="running"
          placeholder="Ex : Rendre le vocabulaire plus simple et ajouter un exemple concret dans chaque leçon."></textarea>
        <span v-if="localError" class="ai-field-error" role="alert">{{ localError }}</span>
        <span v-else class="ai-hint">Claude garde les mêmes leçons, dans le même ordre. Les leçons vidéo gardent leur lien.</span>
      </div>
      <AiLanguageField id="ai-section-language" v-model="language" :disabled="running" />
    </template>

    <template v-else-if="proposal">
      <p class="ai-preview-note">
        <i class="bi bi-info-circle" aria-hidden="true"></i>
        <span>« Remplacer » met ces textes dans l’éditeur. Les étudiants n’en verront rien avant votre clic sur « Enregistrer le cours ».</span>
      </p>

      <h3 class="ai-section-part">Titre de la section</h3>
      <div class="ai-compare">
        <div class="ai-compare-col"><h3>Avant</h3><div class="ai-preview is-text">{{ section.title }}</div></div>
        <div class="ai-compare-col is-after"><h3>Après</h3><div class="ai-preview is-text">{{ proposal.title }}</div></div>
      </div>

      <template v-if="section.text_content !== undefined">
        <h3 class="ai-section-part">Texte de la section</h3>
        <div class="ai-compare">
          <div class="ai-compare-col"><h3>Avant</h3><div class="ai-preview ai-preview-scroll" v-html="html(section.text_content)"></div></div>
          <div class="ai-compare-col is-after"><h3>Après</h3><div class="ai-preview ai-preview-scroll" v-html="html(proposal.text_content)"></div></div>
        </div>
      </template>

      <template v-for="(lesson, i) in section.lessons" :key="i">
        <h3 class="ai-section-part">Leçon {{ i + 1 }}</h3>
        <div class="ai-compare">
          <div class="ai-compare-col">
            <h3>Avant</h3>
            <div class="ai-preview ai-preview-scroll">
              <p><strong>{{ lesson.title }}</strong></p>
              <div v-if="lesson.content_body !== undefined" v-html="html(lesson.content_body)"></div>
            </div>
          </div>
          <div class="ai-compare-col is-after">
            <h3>Après</h3>
            <div class="ai-preview ai-preview-scroll">
              <p><strong>{{ proposal.lessons[i]?.title }}</strong></p>
              <div v-if="lesson.content_body !== undefined" v-html="html(proposal.lessons[i]?.content_body)"></div>
            </div>
          </div>
        </div>
      </template>
    </template>

    <template #footer>
      <template v-if="step === 'ask'">
        <button type="button" class="ai-btn-light" :disabled="running" @click="close">Annuler</button>
        <button type="button" class="ai-btn-main" :disabled="running || tooLong || !ai.canAfford('section_edit')" @click="send">
          <i class="bi bi-send" aria-hidden="true"></i> Envoyer à Claude
          <span class="ai-btn-cost">{{ plural(ai.cost('section_edit'), 'crédit') }}</span>
        </button>
      </template>
      <template v-else>
        <button type="button" class="ai-btn-light" @click="close">Garder l’ancien</button>
        <button type="button" class="ai-btn-light" @click="step = 'ask'">Demander autre chose</button>
        <button type="button" class="ai-btn-main" @click="replace">
          <i class="bi bi-check2" aria-hidden="true"></i> Remplacer
        </button>
      </template>
    </template>
  </AiDialog>
</template>

<style scoped>
.ai-section-part {
  margin: 4px 0 8px;
  font-size: 0.92rem;
  font-weight: 700;
  color: #1a2332;
}
</style>
