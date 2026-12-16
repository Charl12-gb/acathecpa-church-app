<template>
  <div class="categories-page">
    <!-- Header -->
    <div class="page-header mb-4">
      <div class="d-flex flex-wrap justify-content-between align-items-start gap-2">
        <div>
          <h1 class="page-title mb-1">Catégories de cours</h1>
          <p class="page-subtitle mb-0">Gérez les catégories disponibles pour les cours</p>
        </div>
        <button type="button" class="btn btn-primary-custom" @click="openCreate">
          <i class="bi bi-plus-lg me-2"></i>Nouvelle catégorie
        </button>
      </div>
    </div>

    <!-- Filters -->
    <div class="card app-card filter-card mb-4">
      <div class="card-body">
        <div class="input-group">
          <span class="input-group-text bg-transparent"><i class="bi bi-search"></i></span>
          <input type="text" class="form-control" v-model="search" placeholder="Rechercher une catégorie…"
            aria-label="Rechercher une catégorie">
        </div>
      </div>
    </div>

    <!-- Table -->
    <div class="card app-card table-card">
      <div class="card-body">
        <div v-if="isLoading" class="text-center py-5 text-muted">
          <div class="spinner-border spinner-border-sm me-2"></div> Chargement…
        </div>
        <div v-else class="table-responsive">
          <div v-if="loadError" class="alert alert-danger">{{ loadError }}</div>
          <table v-if="filtered.length" class="table table-hover align-middle">
            <thead>
              <tr>
                <th scope="col">Nom</th>
                <th scope="col" class="d-none d-md-table-cell">Description</th>
                <th scope="col">Statut</th>
                <th scope="col" class="text-end">Actions</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="cat in filtered" :key="cat.id">
                <td class="fw-semibold text-break">
                  {{ cat.name }}
                  <small v-if="cat.description" class="d-block d-md-none fw-normal text-muted">{{ cat.description }}</small>
                </td>
                <td class="text-muted d-none d-md-table-cell">{{ cat.description || '—' }}</td>
                <td class="text-nowrap">
                  <span class="badge" :class="cat.is_active ? 'bg-success' : 'bg-secondary'">
                    {{ cat.is_active ? 'Active' : 'Inactive' }}
                  </span>
                </td>
                <td class="text-end text-nowrap">
                  <div class="action-group">
                    <button type="button" class="btn btn-sm btn-outline-custom" @click="openEdit(cat)" title="Modifier"
                      :aria-label="`Modifier la catégorie ${cat.name}`">
                      <i class="bi bi-pencil"></i>
                    </button>
                    <button type="button" class="btn btn-sm btn-outline-danger-custom" @click="removeCategory(cat)" title="Supprimer"
                      :aria-label="`Supprimer la catégorie ${cat.name}`">
                      <i class="bi bi-trash"></i>
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
          <!-- Recherche sans résultat : on ne propose pas de créer une « première » catégorie. -->
          <div v-else-if="categories.length && search.trim()" class="empty-state empty-search">
            <div class="empty-icon"><i class="bi bi-search"></i></div>
            <p class="mb-3">Aucune catégorie ne correspond à « {{ search.trim() }} ».</p>
            <button type="button" class="btn btn-cancel" @click="search = ''">Effacer la recherche</button>
          </div>
          <div v-else-if="!loadError" class="empty-state">
            <div class="empty-icon"><i class="bi bi-tags"></i></div>
            <h3>Aucune catégorie</h3>
            <p class="text-muted">Créez votre première catégorie.</p>
          </div>
        </div>
      </div>
    </div>

    <!-- Modal -->
    <div v-if="showModal" class="modal-backdrop-custom" @click.self="closeModal">
      <div class="modal-card" role="dialog" aria-modal="true" aria-labelledby="category-modal-title">
        <div class="modal-head">
          <h5 id="category-modal-title">{{ editing ? 'Modifier la catégorie' : 'Nouvelle catégorie' }}</h5>
          <button type="button" class="btn-close" aria-label="Fermer" @click="closeModal"></button>
        </div>
        <div class="modal-body-custom">
          <div v-if="formError" class="alert alert-danger py-2">{{ formError }}</div>
          <div class="mb-3">
            <label class="form-label" for="cat_name">Nom <span class="text-danger">*</span></label>
            <input id="cat_name" type="text" class="form-control" v-model="form.name" placeholder="Ex : Théologie & Doctrine"
              :class="{ 'is-invalid': fieldErrors.name }" @input="fieldErrors.name = ''">
            <div v-if="fieldErrors.name" class="invalid-feedback">{{ fieldErrors.name }}</div>
          </div>
          <div class="mb-3">
            <label class="form-label" for="cat_description">Description</label>
            <textarea id="cat_description" class="form-control" rows="2" v-model="form.description" placeholder="Optionnelle"
              :class="{ 'is-invalid': fieldErrors.description }"></textarea>
            <div v-if="fieldErrors.description" class="invalid-feedback">{{ fieldErrors.description }}</div>
          </div>
          <div class="form-check form-switch">
            <input class="form-check-input" type="checkbox" id="cat_active" v-model="form.is_active">
            <label class="form-check-label" for="cat_active">Catégorie active</label>
          </div>
        </div>
        <div class="modal-foot">
          <button type="button" class="btn btn-cancel" @click="closeModal">Annuler</button>
          <button type="button" class="btn btn-main" @click="save" :disabled="saving">
            <span v-if="saving" class="spinner-border spinner-border-sm me-2"></span>
            {{ editing ? 'Enregistrer' : 'Créer' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { getCategories, createCategory, updateCategory, deleteCategory } from '../../../services/api/category'
import type { Category } from '../../../types/api'
import { getApiErrorMessage, getApiFieldErrors } from '../../../services/api/errors'
import { confirmAction, notifyError, notifySuccess } from '../../../services/ui/feedback'

const categories = ref<Category[]>([])
const isLoading = ref(false)
const search = ref('')

const showModal = ref(false)
const editing = ref<Category | null>(null)
const saving = ref(false)
const formError = ref('')
const fieldErrors = ref<Record<string, string>>({})
const loadError = ref('')
const form = ref<{ name: string; description: string; is_active: boolean }>({
  name: '', description: '', is_active: true,
})

const filtered = computed(() => {
  const q = search.value.trim().toLowerCase()
  if (!q) return categories.value
  return categories.value.filter(c => c.name.toLowerCase().includes(q))
})

const fetchCategories = async () => {
  isLoading.value = true
  loadError.value = ''
  try {
    categories.value = await getCategories()
  } catch (err) {
    loadError.value = getApiErrorMessage(err, 'Impossible de charger les catégories.')
  } finally {
    isLoading.value = false
  }
}
onMounted(fetchCategories)

const openCreate = () => {
  editing.value = null
  form.value = { name: '', description: '', is_active: true }
  formError.value = ''
  fieldErrors.value = {}
  showModal.value = true
}

const openEdit = (cat: Category) => {
  editing.value = cat
  form.value = { name: cat.name, description: cat.description || '', is_active: cat.is_active }
  formError.value = ''
  fieldErrors.value = {}
  showModal.value = true
}

const closeModal = () => { showModal.value = false }

const save = async () => {
  formError.value = ''
  fieldErrors.value = {}
  if (!form.value.name.trim()) {
    fieldErrors.value = { name: 'Le nom est requis.' }
    return
  }
  saving.value = true
  try {
    if (editing.value) {
      const updated = await updateCategory(editing.value.id, { ...form.value, name: form.value.name.trim() })
      const idx = categories.value.findIndex(c => c.id === editing.value!.id)
      if (idx !== -1) categories.value[idx] = updated
      notifySuccess('Catégorie enregistrée.')
    } else {
      const created = await createCategory({ ...form.value, name: form.value.name.trim() })
      categories.value.push(created)
      categories.value.sort((a, b) => a.name.localeCompare(b.name, 'fr'))
      notifySuccess('Catégorie créée.')
    }
    showModal.value = false
  } catch (err) {
    // "Un objet category avec ce champ name existe déjà." → « Cette catégorie existe déjà. »
    fieldErrors.value = getApiFieldErrors(err)
    if (!Object.keys(fieldErrors.value).length) {
      formError.value = getApiErrorMessage(err, 'La catégorie n’a pas pu être enregistrée.')
    }
  } finally {
    saving.value = false
  }
}

const removeCategory = async (cat: Category) => {
  const confirmed = await confirmAction({
    title: `Supprimer la catégorie « ${cat.name} » ?`,
    text: 'Une catégorie utilisée par des cours ne peut pas être supprimée : désactivez-la plutôt.',
    confirmText: 'Supprimer',
    danger: true,
  })
  if (!confirmed) return
  try {
    await deleteCategory(cat.id)
    categories.value = categories.value.filter(c => c.id !== cat.id)
    notifySuccess('Catégorie supprimée.')
  } catch (err) {
    notifyError(getApiErrorMessage(err, 'La catégorie n’a pas pu être supprimée.'))
  }
}
</script>

<style scoped lang="scss">
@use './admin-buttons';

.categories-page { max-width: 1000px; margin: 0 auto; }
.page-title { font-size: 1.75rem; font-weight: 700; color: #1a2332; }
.page-subtitle { color: #6b7280; font-size: 0.95rem; }
.btn-primary-custom {
  background: #2453a7; color: #fff; border: none; border-radius: 8px;
  padding: 0.5rem 1.2rem; font-weight: 500; font-size: 0.875rem;
  &:hover { background: #1a3f8a; color: #fff; }
}
.btn-outline-custom {
  background: #fff; border: 1px solid #e7edf5; color: #4b5563; border-radius: 6px; font-size: 0.8rem;
  &:hover { background: #f6f8fc; border-color: #2453a7; color: #2453a7; }
}
.btn-outline-danger-custom {
  background: #fff; border: 1px solid #fecaca; color: #dc2626; border-radius: 6px; font-size: 0.8rem;
  &:hover { background: #fef2f2; color: #dc2626; }
}
/* Compact icon buttons (the global .btn style is too large for a table). */
.action-group { display: inline-flex; gap: 4px; }
.btn.btn-outline-custom,
.btn.btn-outline-danger-custom {
  width: 32px; height: 32px; padding: 0;
  display: inline-flex; align-items: center; justify-content: center;
  font-size: 0.85rem; box-shadow: none; transform: none;
}
.app-card { border: 1px solid #e7edf5; border-radius: 12px; box-shadow: none; }
.table { margin-bottom: 0; }
.table thead th { background: #f8fafc; color: #4b5563; font-size: 0.8rem; font-weight: 600; border-bottom: 1px solid #e7edf5; }
.badge { padding: 0.4rem 0.75rem; }
.empty-state { text-align: center; padding: 3rem 2rem; }
.empty-icon {
  width: 80px; height: 80px; border-radius: 50%; background: rgba(36,83,167,0.08);
  display: flex; align-items: center; justify-content: center; margin: 0 auto 1.5rem;
  .bi { font-size: 2rem; color: #2453a7; }
}
.empty-state h3 { font-size: 1.2rem; font-weight: 600; color: #1a2332; margin-bottom: 0.5rem; }

/* Modal */
.modal-backdrop-custom {
  position: fixed; inset: 0; background: rgba(15,23,42,0.5); z-index: 1050;
  display: flex; align-items: center; justify-content: center; padding: 1rem;
}
.modal-card {
  background: #fff; border-radius: 14px; width: 100%; max-width: 480px;
  box-shadow: 0 20px 60px rgba(0,0,0,0.2); overflow: hidden;
}
.modal-head {
  display: flex; align-items: center; justify-content: space-between;
  padding: 1rem 1.25rem; border-bottom: 1px solid #eef2f7;
  h5 { margin: 0; font-weight: 700; color: #1a2332; }
}
.modal-body-custom { padding: 1.25rem; }
.modal-foot {
  display: flex; justify-content: flex-end; gap: 0.5rem;
  padding: 1rem 1.25rem; border-top: 1px solid #eef2f7;
}
.form-check-input:checked { background-color: #2453a7; border-color: #2453a7; }
</style>
