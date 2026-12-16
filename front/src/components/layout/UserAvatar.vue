<script setup lang="ts">
// Photo du compte, ou ses initiales quand il n'y en a pas (ou si l'image ne se charge pas).
import { computed, ref, watch } from 'vue'
import { resolveMediaUrl } from '../../services/api/upload'

const props = withDefaults(defineProps<{
  name?: string | null
  avatarUrl?: string | null
  /** Diamètre en pixels. */
  size?: number
}>(), {
  name: '',
  avatarUrl: null,
  size: 32,
})

const broken = ref(false)
watch(() => props.avatarUrl, () => { broken.value = false })

const src = computed(() => (props.avatarUrl && !broken.value ? resolveMediaUrl(props.avatarUrl) : ''))
const initials = computed(() =>
  (props.name || '').split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0]?.toUpperCase()).join('') || '?',
)
const style = computed(() => ({
  width: `${props.size}px`,
  height: `${props.size}px`,
  fontSize: `${Math.max(11, Math.round(props.size * 0.4))}px`,
}))
</script>

<template>
  <span class="user-avatar-img" :style="style" aria-hidden="true">
    <img v-if="src" :src="src" alt="" @error="broken = true" />
    <template v-else>{{ initials }}</template>
  </span>
</template>

<style scoped>
.user-avatar-img {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  overflow: hidden;
  border-radius: 50%;
  background: linear-gradient(135deg, #2453a7, #2f6ed8);
  color: #fff;
  font-weight: 600;
  line-height: 1;
  user-select: none;
}
.user-avatar-img img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
</style>
