<template>
  <div class="del-backdrop" @click.self="close">
    <div class="del-dialog" role="dialog" aria-modal="true" aria-labelledby="del-title">
      <h5 id="del-title">Supprimer {{ who }}</h5>

      <div v-if="!impact" class="text-center py-3">
        <div class="spinner-border spinner-border-sm" role="status"><span class="visually-hidden">Chargement</span></div>
      </div>

      <!-- Suppression refusée : la raison, et la désactivation à la place si elle est possible. -->
      <template v-else-if="!impact.can_delete">
        <p v-if="impact.has_history">Ce compte a un historique : <strong>{{ historySummary }}</strong>.</p>
        <p class="refusal">{{ impact.reason }}</p>
        <p v-if="impact.can_deactivate && !teaches" class="text-muted small">
          Désactivé, le compte garde son historique et la personne ne peut plus se connecter.
        </p>
        <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>
        <div class="del-actions">
          <button type="button" class="btn btn-cancel" @click="close">{{ impact.can_deactivate || teaches ? 'Annuler' : 'Fermer' }}</button>
          <RouterLink v-if="teaches" class="btn btn-main" :to="{ name: 'admin-courses', query: { formateur: String(user.id) } }">
            Voir ses cours
          </RouterLink>
          <button v-else-if="impact.can_deactivate" type="button" class="btn btn-main" :disabled="busy" @click="deactivate">
            Désactiver à la place
          </button>
        </div>
      </template>

      <!-- Suppression définitive (super administrateur) : taper l'email pour confirmer. -->
      <template v-else>
        <template v-if="impact.has_history">
          <p class="text-danger fw-semibold mb-2">Suppression définitive, avec toutes les données de ce compte :</p>
          <p>{{ historySummary }}.</p>
          <p class="text-muted small">
            Les données des autres personnes (étudiants de ses anciens cours, achats) sont conservées.
            <template v-if="impact.history?.live_sessions">
              Ses sessions en direct suivies par d’autres personnes sont gardées : celles d’un cours passent
              au formateur du cours, les autres vous sont confiées.
            </template>
          </p>
          <label for="del-confirm" class="form-label small">Tapez <strong class="text-break">{{ user.email }}</strong> pour confirmer</label>
          <input id="del-confirm" v-model.trim="typed" class="form-control mb-3" autocomplete="off" :placeholder="user.email">
        </template>
        <p v-else>Ce compte n’a aucun historique. Il sera supprimé.</p>
        <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>
        <div class="del-actions">
          <button type="button" class="btn btn-cancel" @click="close">Annuler</button>
          <button type="button" class="btn btn-danger-solid" :disabled="busy || (impact.has_history && typed !== user.email)"
            @click="confirmDelete">
            <span v-if="busy" class="spinner-border spinner-border-sm me-2"></span>
            {{ impact.has_history ? 'Supprimer définitivement' : 'Supprimer' }}
          </button>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
// Fenêtre de suppression d'un compte, commune aux pages Utilisateurs et
// Professeurs : mêmes règles que l'API (voir /users/<id>/deletion-impact).
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import {
  deleteUser, getUserDeletionImpact, updateUser, type UserDeletionImpact,
} from '../../../services/api/user'
import { getApiErrorMessage } from '../../../services/api/errors'
import { notifySuccess } from '../../../services/ui/feedback'
import { plural } from '../../../services/ui/plural'

const props = defineProps<{ user: { id: number; name?: string | null; email: string } }>()
const emit = defineEmits<{
  (e: 'close'): void
  (e: 'deleted', id: number): void
  (e: 'deactivated', id: number): void
  (e: 'load-error', message: string): void
}>()

const impact = ref<UserDeletionImpact | null>(null)
const typed = ref('')
const busy = ref(false)
const error = ref('')

const who = computed(() => props.user.name || props.user.email)
// Le compte enseigne encore : on mène à ses cours pour les confier à un autre professeur.
const teaches = computed(() => impact.value?.reason_code === 'teaches_courses')

const HISTORY_WORDS: Record<string, [string, string]> = {
  enrollments: ['inscription', 'inscriptions'],
  payments: ['paiement', 'paiements'],
  certificates: ['certificat', 'certificats'],
  courses: ['cours donné', 'cours donnés'],
  course_enrollments: ['étudiant inscrit à ses cours', 'étudiants inscrits à ses cours'],
  contents: ['article ou podcast', 'articles ou podcasts'],
  live_sessions: ['session en direct', 'sessions en direct'],
}
const historySummary = computed(() => Object.entries(impact.value?.history ?? {})
  .filter(([, n]) => n)
  .map(([key, n]) => {
    const [one, many] = HISTORY_WORDS[key] ?? [key, key]
    return plural(n, one, many)
  })
  .join(', '))

const close = () => { if (!busy.value) emit('close') }

onMounted(async () => {
  try {
    impact.value = await getUserDeletionImpact(props.user.id)
  } catch (err) {
    emit('load-error', getApiErrorMessage(err, 'Impossible de vérifier ce compte.'))
    emit('close')
  }
})

const confirmDelete = async () => {
  busy.value = true
  error.value = ''
  try {
    await deleteUser(props.user.id)
    notifySuccess('Compte supprimé.')
    busy.value = false
    emit('deleted', props.user.id)
  } catch (err) {
    error.value = getApiErrorMessage(err, 'Le compte n’a pas pu être supprimé.')
    busy.value = false
  }
}

const deactivate = async () => {
  busy.value = true
  error.value = ''
  try {
    await updateUser(props.user.id, { is_active: false })
    notifySuccess('Compte désactivé : la personne ne peut plus se connecter.')
    busy.value = false
    emit('deactivated', props.user.id)
  } catch (err) {
    error.value = getApiErrorMessage(err, 'Le compte n’a pas pu être désactivé.')
    busy.value = false
  }
}
</script>

<style scoped lang="scss">
@use './admin-buttons';

.del-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, .45);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  z-index: 1050;
}

.del-dialog {
  background: #fff;
  border-radius: 12px;
  padding: 24px;
  width: 100%;
  max-width: 480px;
  max-height: calc(100vh - 32px);
  overflow-y: auto;
  box-shadow: 0 20px 40px rgba(0, 0, 0, .2);

  h5 { font-weight: 700; margin-bottom: 1rem; overflow-wrap: anywhere; }
}

.refusal {
  background: #fff7ed;
  border: 1px solid #fed7aa;
  color: #9a3412;
  border-radius: 8px;
  padding: 0.6rem 0.8rem;
}

.del-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
}

@media (max-width: 575.98px) {
  .del-actions .btn { flex: 1 1 auto; }
}
</style>
