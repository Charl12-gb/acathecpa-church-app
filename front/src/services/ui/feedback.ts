// Fenêtres de confirmation et messages courts, communs à toute l'application.
// Remplacent confirm() / alert() du navigateur (même style que la déconnexion).
import Swal from 'sweetalert2'

export interface ConfirmOptions {
  title: string
  text?: string
  confirmText?: string
  cancelText?: string
  /** Action destructrice (suppression, fin de session…) : bouton rouge. */
  danger?: boolean
}

export async function confirmAction(options: ConfirmOptions): Promise<boolean> {
  const result = await Swal.fire({
    title: options.title,
    text: options.text,
    icon: options.danger ? 'warning' : 'question',
    showCancelButton: true,
    confirmButtonText: options.confirmText ?? 'Confirmer',
    cancelButtonText: options.cancelText ?? 'Annuler',
    confirmButtonColor: options.danger ? '#dc3545' : '#2453a7',
    cancelButtonColor: '#6b7280',
    reverseButtons: true,
    focusCancel: !!options.danger,
  })
  return result.isConfirmed
}

const toast = Swal.mixin({
  toast: true,
  position: 'top-end',
  showConfirmButton: false,
  timer: 3500,
  timerProgressBar: true,
})

export function notifySuccess(message: string): void {
  void toast.fire({ icon: 'success', title: message })
}

export function notifyError(message: string): void {
  void toast.fire({ icon: 'error', title: message, timer: 6000 })
}

export function notifyInfo(message: string): void {
  void toast.fire({ icon: 'info', title: message })
}
