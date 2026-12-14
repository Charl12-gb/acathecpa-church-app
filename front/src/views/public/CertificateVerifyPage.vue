<template>
  <div class="pub-page">
    <PageHero
      eyebrow="Certificats"
      title="Vérifier un certificat"
      lead="Saisissez le code inscrit sur le certificat (par exemple CERT-3F9A2C71B0) pour confirmer son authenticité."
      center
    >
      <form class="verify-form" @submit.prevent="submit">
        <label for="cert-code" class="visually-hidden">Code de vérification</label>
        <div class="pub-search">
          <i class="bi bi-qr-code-scan" aria-hidden="true"></i>
          <input id="cert-code" v-model.trim="code" class="pub-input" placeholder="CERT-…" autocomplete="off" />
        </div>
        <button class="pub-btn pub-btn--gold" type="submit" :disabled="!code || loading">Vérifier</button>
      </form>
    </PageHero>

    <section class="pub-section pub-section--tight">
      <div class="pub-wrap pub-wrap--narrow" aria-live="polite">
        <div v-if="loading" class="pub-empty">
          <div class="spinner-border" role="status" style="color: #1b7a78"><span class="visually-hidden">Vérification...</span></div>
        </div>

        <div v-else-if="result" class="verify-result pub-rise">
          <div class="verify-result-head">
            <span class="verify-result-icon"><i class="bi bi-patch-check-fill" aria-hidden="true"></i></span>
            <div>
              <p class="verify-result-title pub-display">Certificat authentique</p>
              <p class="verify-result-sub">Ce certificat a bien été délivré par ACATHECPA.</p>
            </div>
          </div>
          <dl class="verify-details">
            <div><dt>Titulaire</dt><dd>{{ result.holder_name }}</dd></div>
            <div><dt>Formation</dt><dd>{{ result.course_title }}</dd></div>
            <div><dt>Délivré le</dt><dd>{{ formatDate(result.issue_date) }}</dd></div>
            <div><dt>Code</dt><dd><code>{{ result.verification_code }}</code></dd></div>
          </dl>
        </div>

        <div v-else-if="notFound" class="pub-alert pub-alert--error">
          <i class="bi bi-x-circle-fill" aria-hidden="true"></i>
          <span>Aucun certificat ne correspond au code « {{ checkedCode }} ». Vérifiez la saisie.</span>
        </div>
        <div v-else-if="error" class="pub-alert pub-alert--info">
          <i class="bi bi-exclamation-triangle-fill" aria-hidden="true"></i>
          <span>{{ error }}</span>
        </div>
        <div v-else class="verify-help">
          <i class="bi bi-shield-check" aria-hidden="true"></i>
          <p>
            Chaque certificat ACATHECPA porte un code unique et un QR code. Scannez le QR code ou saisissez le code
            ci-dessus : le nom du titulaire, la formation et la date de délivrance s'affichent.
          </p>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { verifyCertificate } from '../../services/api/course';
import PageHero from '../../components/layout/PageHero.vue';
import type { CertificateVerification } from '../../types/api';

const route = useRoute();
const router = useRouter();

const code = ref((route.params.code as string) || '');
const checkedCode = ref('');
const result = ref<CertificateVerification | null>(null);
const loading = ref(false);
const notFound = ref(false);
const error = ref<string | null>(null);

const formatDate = (iso: string) => new Date(iso).toLocaleDateString('fr-FR', { dateStyle: 'long' });

const check = async (value: string) => {
  result.value = null;
  notFound.value = false;
  error.value = null;
  if (!value) return;
  checkedCode.value = value;
  loading.value = true;
  try {
    result.value = await verifyCertificate(value);
  } catch (err: any) {
    if (err.response?.status === 404) notFound.value = true;
    else error.value = 'La vérification est momentanément indisponible. Réessayez plus tard.';
  } finally {
    loading.value = false;
  }
};

// Keep the code in the URL so a verification link can be shared.
const submit = () => router.push({ name: 'certificate-verify', params: { code: code.value } });

watch(() => route.params.code, (value) => {
  code.value = (value as string) || '';
  check(code.value);
});

onMounted(() => check(code.value));
</script>

<style scoped lang="scss">
@use '../../styles/brand' as *;

.verify-form {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 12px;
  width: 100%;
  .pub-search {
    flex: 1 1 320px;
  }
  .pub-btn {
    min-height: 56px;
    padding: 0 32px;
  }
}
.verify-result {
  position: relative;
  overflow: hidden;
  padding: 32px;
  border: 2px solid #e9c766;
  border-radius: 24px;
  background: #fffbf1;
}
.verify-result-head {
  display: flex;
  align-items: center;
  gap: 16px;
}
.verify-result-icon {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 56px;
  height: 56px;
  border-radius: 16px;
  background: $teal;
  color: #fff;
  font-size: 26px;
}
.verify-result-title {
  margin: 0;
  font-size: 24px;
  font-weight: 700;
  color: $ink;
}
.verify-result-sub {
  margin: 4px 0 0;
  color: $muted;
}
.verify-details {
  margin: 28px 0 0;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 20px 32px;
  dt {
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: #8a6a10;
  }
  dd {
    margin: 6px 0 0;
    font-size: 17px;
    font-weight: 600;
    color: $ink;
  }
  code {
    color: $teal-ink;
    font-size: 15px;
  }
}
.verify-help {
  display: flex;
  align-items: flex-start;
  gap: 16px;
  padding: 24px 28px;
  border-radius: 20px;
  background: $sand;
  color: $muted;
  > i {
    font-size: 28px;
    color: $teal;
  }
  p {
    margin: 0;
    line-height: 1.65;
  }
}
</style>
