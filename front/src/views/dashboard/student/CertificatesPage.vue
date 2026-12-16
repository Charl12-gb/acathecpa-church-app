<script setup lang="ts">
import { ref, onMounted, computed } from 'vue';
import { RouterLink } from 'vue-router';
import { getMyCertificates } from '../../../services/api/course';
import { getCertificatePdf, certificateVerifyUrl } from '../../../services/api/certificates';
import { getApiErrorMessage } from '../../../services/api/errors';
import { notifyError, notifySuccess } from '../../../services/ui/feedback';
import type { CertificateDisplay } from '../../../types/api';
import { useAuthStore } from '../../../stores/auth';

const authStore = useAuthStore();
const certificates = ref<CertificateDisplay[]>([]);
const isLoading = ref(false);
const error = ref<string | null>(null);
const previewCert = ref<CertificateDisplay | null>(null);
const pdfLoading = ref<'download' | 'print' | null>(null);

const studentName = computed(() => authStore.user?.name || 'Étudiant');

const fetchCertificates = async () => {
  isLoading.value = true;
  error.value = null;
  try {
    certificates.value = await getMyCertificates();
  } catch (err) {
    error.value = getApiErrorMessage(err, 'Erreur lors du chargement des certificats.');
  } finally {
    isLoading.value = false;
  }
};

onMounted(() => {
  fetchCertificates();
});

const formatDate = (d: string) =>
  new Date(d).toLocaleDateString('fr-FR', { year: 'numeric', month: 'long', day: 'numeric' });

// Valeurs affichées : celles du serveur, avec des valeurs de repli.
const holderName = (cert: CertificateDisplay) => cert.holder_name || studentName.value;
const institution = (cert: CertificateDisplay) => cert.institution || 'ACATHECPA';
const verifyUrl = (cert: CertificateDisplay) =>
  cert.verification_url || (cert.verification_code ? certificateVerifyUrl(cert.verification_code) : '');
const signatoryTitle = (cert: CertificateDisplay) => cert.signatory_title || 'Directeur académique';

const openPreview = (cert: CertificateDisplay) => {
  previewCert.value = cert;
};
const closePreview = () => {
  previewCert.value = null;
};

// Le PDF est généré par le serveur : rien n'est écrit dans une fenêtre du site,
// un nom ou un titre contenant du code ne peut donc rien exécuter.
const handleDownloadCertificate = async (cert: CertificateDisplay) => {
  pdfLoading.value = 'download';
  try {
    const blob = await getCertificatePdf(cert.id);
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `certificat-${cert.verification_code || cert.id}.pdf`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
  } catch (err) {
    notifyError(getApiErrorMessage(err, 'Le téléchargement du certificat a échoué.'));
  } finally {
    pdfLoading.value = null;
  }
};

const handlePrintCertificate = async (cert: CertificateDisplay) => {
  // Ouverte tout de suite (sinon le navigateur bloque la fenêtre), remplie quand le PDF arrive.
  const w = window.open('', '_blank');
  pdfLoading.value = 'print';
  try {
    const blob = await getCertificatePdf(cert.id);
    const url = URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }));
    if (w) w.location.href = url;
    else window.location.href = url;
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  } catch (err) {
    w?.close();
    notifyError(getApiErrorMessage(err, "Le certificat n'a pas pu être ouvert."));
  } finally {
    pdfLoading.value = null;
  }
};

const handleShareCertificate = async (cert: CertificateDisplay) => {
  const url = verifyUrl(cert);
  if (!url) {
    notifyError("Ce certificat n'a pas de code de vérification.");
    return;
  }
  try {
    await navigator.clipboard.writeText(url);
    notifySuccess('Lien de vérification copié : vous pouvez le coller dans un message ou sur votre CV.');
  } catch {
    notifyError(`Copie impossible. Voici le lien : ${url}`);
  }
};
</script>

<template>
  <div class="certificates-page">
    <!-- Page Header -->
    <div class="page-header mb-4">
      <h1 class="page-title mb-1">Mes Certificats</h1>
      <p class="page-subtitle mb-0">Vos réalisations et certifications obtenues</p>
    </div>

    <!-- Loading -->
    <div v-if="isLoading" class="text-center py-5">
      <div class="spinner-border text-primary" role="status">
        <span class="visually-hidden">Chargement...</span>
      </div>
      <p class="text-muted mt-3">Chargement des certificats...</p>
    </div>

    <!-- Error -->
    <div v-else-if="error" class="alert alert-danger d-flex align-items-center">
      <i class="bi bi-exclamation-triangle me-2"></i>
      {{ error }}
      <button class="btn btn-sm btn-outline-danger ms-auto" @click="fetchCertificates">Réessayer</button>
    </div>

    <!-- Certificates List -->
    <div v-else-if="certificates.length > 0" class="cert-list">
      <div v-for="cert in certificates" :key="cert.id" class="cert-list-item d-flex align-items-center gap-3">
        <div class="cert-icon-box flex-shrink-0">
          <i class="bi bi-award-fill"></i>
        </div>
        <div class="flex-grow-1 min-w-0">
          <h6 class="mb-0 text-truncate fw-semibold">{{ cert.course_title || `Cours ID ${cert.course_id}` }}</h6>
          <div class="d-flex flex-wrap gap-3 mt-1">
            <small class="text-muted"><i class="bi bi-calendar3 me-1"></i>Délivré le {{ formatDate(cert.issue_date) }}</small>
            <RouterLink v-if="cert.verification_code" :to="`/certificates/verify/${cert.verification_code}`" class="small text-success" title="Page publique de vérification"><i class="bi bi-shield-check me-1"></i>{{ cert.verification_code }}</RouterLink>
          </div>
        </div>
        <div class="d-flex gap-2 flex-shrink-0">
          <button class="btn btn-primary-custom btn-sm" @click="openPreview(cert)">
            <i class="bi bi-eye me-1"></i>Prévisualiser
          </button>
          <button class="btn btn-outline-custom btn-sm" @click="handleDownloadCertificate(cert)" :disabled="pdfLoading !== null" title="Télécharger le PDF">
            <i class="bi bi-file-earmark-pdf"></i><span class="d-none d-md-inline ms-1">PDF</span>
          </button>
          <button class="btn btn-outline-custom btn-sm" @click="handleShareCertificate(cert)" title="Copier le lien de vérification">
            <i class="bi bi-link-45deg"></i><span class="d-none d-md-inline ms-1">Partager</span>
          </button>
        </div>
      </div>
    </div>

    <!-- Empty State -->
    <div v-else class="empty-state">
      <div class="empty-icon">
        <i class="bi bi-award"></i>
      </div>
      <h3>Pas encore de certificats</h3>
      <p class="text-muted">Terminez vos cours pour obtenir vos premiers certificats</p>
      <RouterLink to="/my-courses" class="btn btn-primary-custom">
        <i class="bi bi-plus-lg me-2"></i>Voir mes cours
      </RouterLink>
    </div>

    <!-- Preview Modal -->
    <Teleport to="body">
      <div v-if="previewCert" class="cert-modal-backdrop" @click.self="closePreview">
        <div class="cert-modal">
          <div class="cert-modal-header">
            <h5 class="mb-0"><i class="bi bi-award me-2"></i>Aperçu du certificat</h5>
            <div class="d-flex gap-2">
              <button class="btn btn-sm btn-success" @click="handleDownloadCertificate(previewCert)" :disabled="pdfLoading !== null">
                <span v-if="pdfLoading === 'download'" class="spinner-border spinner-border-sm me-1"></span>
                <i v-else class="bi bi-file-earmark-pdf me-1"></i>Télécharger le PDF
              </button>
              <button class="btn btn-sm btn-outline-light" @click="handlePrintCertificate(previewCert)" :disabled="pdfLoading !== null">
                <span v-if="pdfLoading === 'print'" class="spinner-border spinner-border-sm me-1"></span>
                <i v-else class="bi bi-printer me-1"></i>Imprimer
              </button>
              <button class="btn btn-sm btn-outline-light" @click="handleShareCertificate(previewCert)" title="Copier le lien de vérification">
                <i class="bi bi-link-45deg"></i>
              </button>
              <button class="btn btn-sm btn-outline-light" @click="closePreview" title="Fermer">
                <i class="bi bi-x-lg"></i>
              </button>
            </div>
          </div>
          <div class="cert-modal-body">
            <div class="cert-full-preview">
              <div class="cert-full-border"></div>
              <div class="cert-full-border-inner"></div>
              <!-- Corners -->
              <svg class="cert-corner-svg corner-tl" viewBox="0 0 60 60"><path d="M0,60 Q0,0 60,0" fill="none" stroke="#b8860b" stroke-width="1.5"/><path d="M10,60 Q10,10 60,10" fill="none" stroke="#d4a843" stroke-width="0.8"/></svg>
              <svg class="cert-corner-svg corner-tr" viewBox="0 0 60 60"><path d="M0,60 Q0,0 60,0" fill="none" stroke="#b8860b" stroke-width="1.5"/><path d="M10,60 Q10,10 60,10" fill="none" stroke="#d4a843" stroke-width="0.8"/></svg>
              <svg class="cert-corner-svg corner-bl" viewBox="0 0 60 60"><path d="M0,60 Q0,0 60,0" fill="none" stroke="#b8860b" stroke-width="1.5"/><path d="M10,60 Q10,10 60,10" fill="none" stroke="#d4a843" stroke-width="0.8"/></svg>
              <svg class="cert-corner-svg corner-br" viewBox="0 0 60 60"><path d="M0,60 Q0,0 60,0" fill="none" stroke="#b8860b" stroke-width="1.5"/><path d="M10,60 Q10,10 60,10" fill="none" stroke="#d4a843" stroke-width="0.8"/></svg>
              <!-- Watermark -->
              <div class="cert-full-watermark">CERTIFICAT</div>
              <!-- Content -->
              <div class="cert-full-content">
                <div class="cert-full-institution">{{ institution(previewCert) }}</div>
                <h2 class="cert-full-title">Certificat de réussite</h2>
                <div class="cert-full-divider"></div>
                <div class="cert-full-label">Ce certificat est décerné à</div>
                <div class="cert-full-name">{{ holderName(previewCert) }}</div>
                <div class="cert-full-for">pour avoir suivi avec succès le cours</div>
                <div class="cert-full-course">{{ previewCert.course_title }}</div>
                <div class="cert-full-date">Délivré le {{ formatDate(previewCert.issue_date) }}</div>
              </div>
              <!-- Footer -->
              <div class="cert-full-footer">
                <div class="cert-full-sig">
                  <div class="cert-full-sig-line"></div>
                  <div v-if="previewCert.signatory_name" class="cert-full-sig-name">{{ previewCert.signatory_name }}</div>
                  <div class="cert-full-sig-label">{{ signatoryTitle(previewCert) }}, {{ institution(previewCert) }}</div>
                </div>
                <div class="cert-full-code" v-if="previewCert.verification_code">
                  <div>Code de vérification : {{ previewCert.verification_code }}</div>
                  <a :href="verifyUrl(previewCert)" target="_blank" rel="noopener">{{ verifyUrl(previewCert) }}</a>
                </div>
                <div class="cert-full-seal" title="Le PDF contient un QR code de vérification"><i class="bi bi-qr-code"></i></div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<style scoped lang="scss">
/* Pas de police chargée depuis un site extérieur : serif du système pour l'aperçu. */

.certificates-page {
  max-width: 1100px;
  margin: 0 auto;
}
.page-title { font-size: 1.75rem; font-weight: 700; color: #1a2332; }
.page-subtitle { color: #6b7280; font-size: 0.95rem; }

/* Buttons */
.btn-primary-custom {
  background: #2453a7; color: #fff; border: none; border-radius: 8px;
  font-weight: 500; font-size: 0.8rem;
  &:hover { background: #1a3f8a; color: #fff; }
}
.btn-outline-custom {
  background: transparent; border: 1px solid #e7edf5; color: #4b5563; border-radius: 6px; font-size: 0.8rem;
  &:hover { background: #f6f8fc; border-color: #2453a7; color: #2453a7; }
}

/* Card reduced / list */
.cert-list {
  display: flex; flex-direction: column; gap: 0.75rem;
}
.cert-list-item {
  background: #fff; border: 1px solid #e7edf5; border-radius: 12px;
  padding: 1rem 1.25rem; transition: border-color 0.2s, box-shadow 0.2s;
  &:hover { border-color: #d7e3f4; box-shadow: 0 2px 10px rgba(36,83,167,0.07); }
}
.cert-icon-box {
  width: 48px; height: 48px; border-radius: 12px;
  background: linear-gradient(135deg, #b8860b22, #d4a84322);
  display: flex; align-items: center; justify-content: center; flex-shrink: 0;
  .bi { font-size: 1.4rem; color: #b8860b; }
}

/* ====== Full Preview Modal ====== */
.cert-modal-backdrop {
  position: fixed; inset: 0; background: rgba(0,0,0,0.7);
  z-index: 9999; display: flex; align-items: center; justify-content: center;
  padding: 1rem; animation: fadeIn 0.2s;
}
@keyframes fadeIn { from { opacity: 0; } to { opacity: 1; } }

.cert-modal {
  width: 100%; max-width: 960px; background: #1a2332; border-radius: 12px;
  overflow: hidden; box-shadow: 0 20px 60px rgba(0,0,0,0.4);
}
.cert-modal-header {
  display: flex; align-items: center; justify-content: space-between;
  padding: 0.75rem 1.25rem; background: #1a2332; color: #fff;
}
.cert-modal-body {
  padding: 1.5rem; background: #2c3444; display: flex; justify-content: center;
}

.cert-full-preview {
  width: 100%; aspect-ratio: 297 / 210; background: #fff; position: relative;
  border-radius: 4px; overflow: hidden; box-shadow: 0 8px 30px rgba(0,0,0,0.3);
}
.cert-full-border { position: absolute; inset: 3%; border: 2px solid #b8860b; }
.cert-full-border-inner { position: absolute; inset: 4%; border: 1px solid #d4a843; }

.cert-corner-svg { position: absolute; width: 40px; height: 40px; }
.corner-tl { top: 4.5%; left: 4.5%; }
.corner-tr { top: 4.5%; right: 4.5%; transform: scaleX(-1); }
.corner-bl { bottom: 4.5%; left: 4.5%; transform: scaleY(-1); }
.corner-br { bottom: 4.5%; right: 4.5%; transform: scale(-1); }

.cert-full-watermark {
  position: absolute; top: 50%; left: 50%; transform: translate(-50%,-50%);
  font-size: 6rem; font-family: 'Playfair Display', Georgia, 'Times New Roman', serif; color: rgba(180,160,100,0.04);
  font-weight: 700; pointer-events: none; white-space: nowrap;
}
.cert-full-content {
  position: absolute; top: 10%; left: 8%; right: 8%; bottom: 22%; display: flex; flex-direction: column;
  align-items: center; justify-content: center; text-align: center; z-index: 2;
}
.cert-full-institution { font-size: 0.7rem; text-transform: uppercase; letter-spacing: 5px; color: #b8860b; font-weight: 700; margin-bottom: 4px; }
.cert-full-title { font-family: 'Playfair Display', Georgia, 'Times New Roman', serif; font-size: 2rem; font-weight: 700; color: #1a2332; margin-bottom: 12px; }
.cert-full-divider { width: 60px; height: 2px; background: linear-gradient(90deg, transparent, #b8860b, transparent); margin: 0 auto 14px; }
.cert-full-label { font-size: 0.65rem; color: #9ca3af; margin-bottom: 4px; }
.cert-full-name { font-family: 'Playfair Display', Georgia, 'Times New Roman', serif; font-size: 1.6rem; color: #1a2332; font-weight: 700; margin-bottom: 14px; }
.cert-full-for { font-size: 0.65rem; color: #9ca3af; margin-bottom: 4px; }
.cert-full-course { font-size: 1.05rem; font-weight: 700; color: #2453a7; margin-bottom: 16px; }
.cert-full-date { font-size: 0.65rem; color: #6b7280; }

.cert-full-footer {
  position: absolute; bottom: 5%; left: 8%; right: 8%;
  display: flex; justify-content: space-between; align-items: flex-end; z-index: 2;
}
.cert-full-sig { text-align: center; }
.cert-full-sig-line { width: 100px; border-top: 1px solid #ccc; margin-bottom: 2px; }
.cert-full-sig-name { font-size: 0.65rem; color: #1a2332; font-weight: 700; }
.cert-full-sig-label { font-size: 0.55rem; color: #6b7280; }
.cert-full-code {
  font-size: 0.55rem; color: #6b7280; text-align: center;
  a { color: #2453a7; text-decoration: none; word-break: break-all; }
}
.cert-full-seal {
  width: 40px; height: 40px; border-radius: 50%; border: 2px solid #b8860b;
  display: flex; align-items: center; justify-content: center;
  font-size: 1.2rem; color: #b8860b; background: rgba(184,134,11,0.05);
}

/* Empty State */
.empty-state { text-align: center; padding: 4rem 2rem; }
.empty-icon {
  width: 80px; height: 80px; border-radius: 50%; background: rgba(36,83,167,0.08);
  display: flex; align-items: center; justify-content: center; margin: 0 auto 1.5rem;
  .bi { font-size: 2rem; color: #2453a7; }
}
.empty-state h3 { font-size: 1.2rem; font-weight: 600; color: #1a2332; margin-bottom: 0.5rem; }
</style>