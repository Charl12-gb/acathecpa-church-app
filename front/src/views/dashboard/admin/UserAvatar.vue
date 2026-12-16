<template>
  <span class="user-avatar" :style="{ width: `${size}px`, height: `${size}px`, fontSize: `${Math.round(size * 0.4)}px` }"
    :class="{ 'has-photo': showPhoto }">
    <img v-if="showPhoto" :src="resolveMediaUrl(url)" :alt="name ? `Photo de ${name}` : 'Photo'" @error="broken = true">
    <span v-else aria-hidden="true">{{ initials }}</span>
  </span>
</template>

<script setup lang="ts">
// Photo d'un compte, ou ses initiales (pas de photo, ou image introuvable).
import { computed, ref, watch } from 'vue'
import { resolveMediaUrl } from '../../../services/api/upload'

const props = withDefaults(defineProps<{ url?: string | null; name?: string | null; size?: number }>(), {
  url: null,
  name: null,
  size: 40,
})

const broken = ref(false)
watch(() => props.url, () => { broken.value = false })

const showPhoto = computed(() => !!props.url && !broken.value)
const initials = computed(() => {
  const words = (props.name || '').trim().split(/\s+/).filter(Boolean)
  const letters = words.slice(0, 2).map(w => w[0]?.toUpperCase() ?? '').join('')
  return letters || '?'
})
</script>

<style scoped>
.user-avatar {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  border-radius: 50%;
  overflow: hidden;
  background: #e8eef9;
  color: #2453a7;
  font-weight: 700;
  line-height: 1;
}
.user-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
</style>
