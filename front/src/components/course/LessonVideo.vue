<script setup lang="ts">
// Vidéo d'une leçon ou d'une section : YouTube / Vimeo intégrés, fichier
// téléversé lu directement, sinon un message (jamais l'application elle-même).
import { computed } from 'vue'
import { videoSource } from '../../services/ui/video'

const props = defineProps<{ url: string | null | undefined; title?: string }>()
const source = computed(() => videoSource(props.url))
</script>

<template>
  <div v-if="source.kind === 'embed'" class="ratio ratio-16x9 mb-4">
    <iframe
      :src="source.src"
      :title="title || 'Vidéo'"
      allowfullscreen
      allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
      referrerpolicy="strict-origin-when-cross-origin"
    ></iframe>
  </div>
  <div v-else-if="source.kind === 'file'" class="ratio ratio-16x9 mb-4">
    <video :src="source.src" controls preload="metadata" class="rounded bg-dark">
      Votre navigateur ne peut pas lire cette vidéo.
    </video>
  </div>
  <div v-else class="alert alert-secondary mb-4" role="status">
    <i class="bi bi-camera-video-off me-2"></i>Vidéo indisponible pour le moment.
  </div>
</template>
