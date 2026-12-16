import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import apiClient from '../services/api'
import { getApiErrorMessage } from '../services/api/errors'
import { SESSION_ENDED_MESSAGE } from '../services/api/liveSession'

/** Vérification de l'état de la session pendant la réunion (fin par l'animateur). */
export const END_CHECK_INTERVAL_MS = 15_000

export interface Participant {
  uid: number
  name: string
  hasAudio: boolean
  hasVideo: boolean
  isHost: boolean
  videoTrack?: any
  audioTrack?: any
}

export interface ChatMessage {
  userId: number
  userName: string
  message: string
  timestamp: string
}

interface LocalTrackLike {
  play: (container: HTMLElement) => void
  setEnabled: (enabled: boolean) => void
  stop: () => void
  close: () => void
}

class BrowserMediaTrack implements LocalTrackLike {
  private mediaTrack: MediaStreamTrack
  private kind: 'audio' | 'video'

  constructor(track: MediaStreamTrack, kind: 'audio' | 'video') {
    this.mediaTrack = track
    this.kind = kind
  }

  play(container: HTMLElement) {
    const stream = new MediaStream([this.mediaTrack])
    const element = document.createElement(this.kind === 'video' ? 'video' : 'audio') as HTMLVideoElement | HTMLAudioElement
    element.autoplay = true
    if (this.kind === 'video') {
      ;(element as HTMLVideoElement).playsInline = true
      ;(element as HTMLVideoElement).muted = true
    }
    element.srcObject = stream
    container.innerHTML = ''
    container.appendChild(element)
  }

  setEnabled(enabled: boolean) {
    this.mediaTrack.enabled = enabled
  }

  stop() {
    this.mediaTrack.stop()
  }

  close() {
    this.stop()
  }
}

export const useVideoConferenceStore = defineStore('videoConference', () => {
  const localAudioTrack = ref<LocalTrackLike | null>(null)
  const localVideoTrack = ref<LocalTrackLike | null>(null)
  const screenVideoTrack = ref<LocalTrackLike | null>(null)
  const activeMeetingUrl = ref('')
  const activeSessionId = ref<number | null>(null)

  // State
  const isJoined = ref(false)
  const isAudioOn = ref(true)
  const isVideoOn = ref(true)
  const isScreenSharing = ref(false)
  const participants = ref(new Map<number, Participant>())
  const messages = ref<ChatMessage[]>([])
  const error = ref('')
  // « La session est terminée. » quand l'animateur l'a terminée pendant la réunion.
  const endedMessage = ref('')
  let endWatch: ReturnType<typeof setInterval> | null = null

  function stopEndWatch() {
    if (endWatch) clearInterval(endWatch)
    endWatch = null
  }

  // La visioconférence est une simple iframe (sans l'API de Jitsi) : la page vérifie
  // l'état de la session et ferme la réunion quand elle est terminée (ou supprimée).
  async function checkSessionEnded() {
    const sessionId = activeSessionId.value
    if (!sessionId) return
    try {
      const { data } = await apiClient.get(`/live-sessions/${sessionId}`)
      if (data?.status !== 'ended') return
    } catch (e: any) {
      if (e?.response?.status !== 404) return // coupure réseau : on réessaiera
    }
    if (activeSessionId.value !== sessionId) return
    await leaveMeeting()
    endedMessage.value = SESSION_ENDED_MESSAGE
  }

  function startEndWatch() {
    stopEndWatch()
    endWatch = setInterval(() => { void checkSessionEnded() }, END_CHECK_INTERVAL_MS)
  }

  const participantList = computed(() => Array.from(participants.value.values()))
  const participantCount = computed(() => participants.value.size + 1)

  // Create local tracks for preview (before joining)
  async function createLocalTracks() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true, video: true })
      // The browser may answer after the user already joined (or left): drop it.
      if (isJoined.value) {
        stream.getTracks().forEach(t => t.stop())
        return
      }
      const audio = stream.getAudioTracks()[0]
      const video = stream.getVideoTracks()[0]

      if (!localAudioTrack.value) {
        localAudioTrack.value = new BrowserMediaTrack(audio, 'audio')
      }
      if (!localVideoTrack.value) {
        localVideoTrack.value = new BrowserMediaTrack(video, 'video')
      }
    } catch (e: any) {
      console.error('Failed to create local tracks:', e)
      error.value = "Impossible d'accéder à la caméra ou au micro (aperçu seulement : vous pouvez tout de même rejoindre la session)."
    }
  }

  function disposeLocalTracks() {
    if (localAudioTrack.value) {
      localAudioTrack.value.stop()
      localAudioTrack.value.close()
      localAudioTrack.value = null
    }
    if (localVideoTrack.value) {
      localVideoTrack.value.stop()
      localVideoTrack.value.close()
      localVideoTrack.value = null
    }
  }

  // Join a meeting via backend /join and expose the Jitsi URL for in-page embedding.
  async function joinMeeting(sessionId: number, userName: string) {
    error.value = ''
    endedMessage.value = ''

    try {
      const { data: joinConfig } = await apiClient.post(`/live-sessions/${sessionId}/join`)

      // The Jitsi room opens the camera itself: free the preview first.
      disposeLocalTracks()
      const joinUrl = new URL(joinConfig.url)
      if (joinConfig.jwt) {
        joinUrl.searchParams.set('jwt', joinConfig.jwt)
      }
      joinUrl.hash = [
        'config.prejoinPageEnabled=false',
        'config.startWithAudioMuted=false',
        'config.startWithVideoMuted=false',
        `userInfo.displayName="${encodeURIComponent(userName)}"`
      ].join('&')

      isJoined.value = true
      isAudioOn.value = true
      isVideoOn.value = true
      activeMeetingUrl.value = joinUrl.toString()
      activeSessionId.value = sessionId
      startEndWatch()

    } catch (e: any) {
      // 503: the API words it for the audience (precise for the trainers,
      // neutral for the students); getApiErrorMessage hides 5xx details.
      const detail = e?.response?.data?.detail
      error.value = e?.response?.status === 503 && typeof detail === 'string'
        ? detail
        : getApiErrorMessage(e, 'Impossible de rejoindre la session pour le moment.')
      throw e
    }
  }

  // Leave meeting
  async function leaveMeeting() {
    stopEndWatch()
    // Notify backend of leave
    if (activeSessionId.value) {
      try {
        await apiClient.post(`/live-sessions/${activeSessionId.value}/leave`)
      } catch { /* best-effort */ }
    }

    try {
      if (screenVideoTrack.value) {
        screenVideoTrack.value.stop()
        screenVideoTrack.value.close()
        screenVideoTrack.value = null
      }
      if (localAudioTrack.value) {
        localAudioTrack.value.stop()
        localAudioTrack.value.close()
        localAudioTrack.value = null
      }
      if (localVideoTrack.value) {
        localVideoTrack.value.stop()
        localVideoTrack.value.close()
        localVideoTrack.value = null
      }
    } catch { /* cleanup errors are expected */ }

    participants.value.clear()
    messages.value = []
    isJoined.value = false
    isAudioOn.value = true
    isVideoOn.value = true
    isScreenSharing.value = false
    activeMeetingUrl.value = ''
    activeSessionId.value = null
    error.value = ''
  }

  function toggleAudio() {
    if (localAudioTrack.value) {
      const newState = !isAudioOn.value
      localAudioTrack.value.setEnabled(newState)
      isAudioOn.value = newState
    }
  }

  function toggleVideo() {
    if (localVideoTrack.value) {
      const newState = !isVideoOn.value
      localVideoTrack.value.setEnabled(newState)
      isVideoOn.value = newState
    }
  }

  async function startScreenShare() {
    if (!navigator.mediaDevices || !('getDisplayMedia' in navigator.mediaDevices)) return
    try {
      const stream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false })
      const screenTrack = stream.getVideoTracks()[0]
      screenVideoTrack.value = new BrowserMediaTrack(screenTrack, 'video')
      isScreenSharing.value = true
      screenTrack.onended = () => { stopScreenShare() }
    } catch (e) {
      console.error('Screen share failed:', e)
    }
  }

  async function stopScreenShare() {
    if (!screenVideoTrack.value) return
    try {
      screenVideoTrack.value.stop()
      screenVideoTrack.value.close()
      screenVideoTrack.value = null
      isScreenSharing.value = false
    } catch { /* ignore */ }
  }

  async function sendChatMessage(message: string, userId: number, userName: string) {
    // Local only (Jitsi chat is handled inside Jitsi UI).
    messages.value.push({ userId, userName, message, timestamp: new Date().toISOString() })
  }

  return {
    isJoined,
    isAudioOn,
    isVideoOn,
    isScreenSharing,
    activeMeetingUrl,
    activeSessionId,
    localAudioTrack,
    localVideoTrack,
    screenVideoTrack,
    participants,
    participantList,
    participantCount,
    messages,
    error,
    endedMessage,
    checkSessionEnded,
    createLocalTracks,
    disposeLocalTracks,
    joinMeeting,
    leaveMeeting,
    toggleAudio,
    toggleVideo,
    startScreenShare,
    stopScreenShare,
    sendChatMessage,
  }
})