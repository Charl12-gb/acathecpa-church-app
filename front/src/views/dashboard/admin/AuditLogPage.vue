<template>
  <div class="container-fluid py-4" style="max-width: 1100px">
    <h1 class="h3 mb-1">Journal d'audit</h1>
    <p class="text-muted mb-4">
      Comptes créés, modifiés ou supprimés, changements de rôle, profils des professeurs, membres de l’équipe,
      modération des cours et des contenus, réglages des permissions, exports des abonnés,
      du plus récent au plus ancien. Le journal se consulte ; il ne se modifie pas.
    </p>

    <form class="d-flex flex-wrap gap-2 mb-3" @submit.prevent="load">
      <label for="audit-action" class="visually-hidden">Type d'action</label>
      <select id="audit-action" v-model="action" class="form-select" style="max-width: 320px" @change="load">
        <option value="">Toutes les actions</option>
        <option v-for="(label, value) in AUDIT_ACTION_LABELS" :key="value" :value="value">{{ label }}</option>
      </select>
      <label for="audit-search" class="visually-hidden">Rechercher</label>
      <input id="audit-search" v-model.trim="q" class="form-control" style="max-width: 260px" placeholder="Auteur ou compte visé">
      <button type="submit" class="btn btn-outline-primary">Rechercher</button>
    </form>

    <div v-if="error" class="alert alert-danger">{{ error }}</div>
    <div v-else-if="loading" class="text-center py-5">
      <div class="spinner-border text-primary" role="status"><span class="visually-hidden">Chargement...</span></div>
    </div>
    <p v-else-if="!entries.length" class="text-muted">Aucune action enregistrée.</p>

    <div v-else class="table-responsive card border-0 shadow-sm">
      <table class="table align-middle mb-0 audit-table">
        <thead class="table-light">
          <tr>
            <th scope="col">Date</th>
            <th scope="col">Auteur</th>
            <th scope="col">Action</th>
            <th scope="col">Élément visé</th>
            <th scope="col">Détails</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="e in entries" :key="e.id">
            <td class="text-nowrap small">{{ formatDate(e.created_at) }}</td>
            <td class="small text-break">{{ e.actor_email || '—' }}</td>
            <td>{{ actionLabel(e) }}</td>
            <td class="small text-break">{{ targetLabel(e) }}</td>
            <td class="small text-muted text-break">{{ describe(e) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { AUDIT_ACTION_LABELS, getAuditLogs, type AuditEntry } from '../../../services/api/audit';
import { courseStatusLabel } from '../../../services/api/adminCourses';
import { getApiErrorMessage } from '../../../services/api/errors';
import { ROLE_LABELS } from '../../../types/api/userTypes';
import { plural } from '../../../services/ui/plural';
import { fcfa } from '../../../services/api/ai';

/** Historique d'un compte supprimé : [singulier, pluriel]. */
const HISTORY: Record<string, [string, string]> = {
  enrollments: ['inscription', 'inscriptions'], payments: ['paiement', 'paiements'],
  certificates: ['certificat', 'certificats'], courses: ['cours', 'cours'],
  course_enrollments: ['inscription à ses cours', 'inscriptions à ses cours'],
  contents: ['contenu', 'contenus'], live_sessions: ['session en direct', 'sessions en direct'],
};
const historyPart = (key: string, n: number) => {
  const words = HISTORY[key];
  return words ? plural(n, words[0], words[1]) : `${n} ${key}`;
};

/** Élément visé : un rôle s'affiche par son nom en français (« Étudiant », pas « student »). */
const targetLabel = (e: AuditEntry) =>
  e.target_type === 'role' ? `Rôle ${ROLE_LABELS[e.target_label] ?? e.target_label}` : e.target_label;

const actionLabel = (e: AuditEntry) => AUDIT_ACTION_LABELS[e.action] ?? e.action_label ?? e.action;

/** Readable value of an "old → new" change (role, status or email). */
const readable = (e: AuditEntry, value: unknown): string => {
  if (value === null || value === undefined || value === '') return 'aucun';
  const text = String(value);
  if (e.action === 'user.role_changed') return ROLE_LABELS[text] ?? text;
  if (e.action.endsWith('status_changed')) return courseStatusLabel(text);
  return text;
};

const entries = ref<AuditEntry[]>([]);
const loading = ref(true);
const error = ref('');
const action = ref('');
const q = ref('');

const formatDate = (iso: string) => new Date(iso).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' });

const SETTING_LABELS: Record<string, string> = { signatory_name: 'Nom', signatory_title: 'Fonction' };

const describe = (e: AuditEntry) => {
  const d = e.details || {};
  if (d.old !== undefined) return `${readable(e, d.old)} → ${readable(e, d.new)}`;
  if (d.history) {
    const parts = Object.entries(d.history as Record<string, number>).filter(([, n]) => n).map(([k, n]) => historyPart(k, n));
    return parts.length ? parts.join(', ') : 'aucun historique';
  }
  if (d.permission) {
    // Libellé français (« Créer un contenu »), jamais le code interne.
    const title = d.permission_title || d.permission;
    return d.type ? `« ${title} » (${d.type === 'Add' ? 'accordée' : 'retirée'})` : `« ${title} »`;
  }
  if (e.action === 'users.newsletter_exported' && typeof d.count === 'number') {
    return plural(d.count, 'abonné exporté', 'abonnés exportés');
  }
  if (e.action === 'course.quiz_attempt_granted' && typeof d.attempts_allowed === 'number') {
    return `${plural(d.attempts_allowed, 'tentative autorisée', 'tentatives autorisées')} en tout`;
  }
  if (e.action === 'ai.plan_created' && typeof d.price === 'number') {
    // « 5 000 FCFA, 60 crédits, valable 90 jours »
    return `${fcfa(d.price)}, ${plural(Number(d.credits), 'crédit', 'crédits')}, valable ${plural(Number(d.validity_days), 'jour', 'jours')}`;
  }
  if (d.instructor) return `Formateur : ${d.instructor}`;
  if (d.author) return `Auteur : ${d.author}`;
  if (d.role) return `Rôle : ${ROLE_LABELS[d.role] ?? d.role}`;
  if (Array.isArray(d.fields) && d.fields.length) return `Champs modifiés : ${d.fields.join(', ')}`;
  if (d.changes && typeof d.changes === 'object') {
    // Paramètres : { signatory_name: { old, new } } → « Nom : (vide) → Pr Jean Dossou »
    return Object.entries(d.changes as Record<string, { old?: string; new?: string }>)
      .map(([key, c]) => `${SETTING_LABELS[key] ?? key} : ${c.old || '(vide)'} → ${c.new || '(vide)'}`)
      .join(' ; ');
  }
  return '';
};

const load = async () => {
  loading.value = true;
  error.value = '';
  try {
    entries.value = await getAuditLogs({ action: action.value || undefined, q: q.value || undefined });
  } catch (err) {
    error.value = getApiErrorMessage(err, 'Impossible de charger le journal.');
  } finally {
    loading.value = false;
  }
};

onMounted(load);
</script>
