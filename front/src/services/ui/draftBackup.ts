// Copie de secours d'un formulaire en cours de saisie, gardée dans le navigateur
// (localStorage) : elle survit à une page fermée par erreur, à un onglet
// rechargé ou à une session expirée. Une copie par compte et par objet.
// Les copies de plus de 30 jours sont effacées.

const PREFIX = 'acathecpa.brouillon.v1.';
const MAX_AGE_DAYS = 30;

export interface DraftBackup<T> {
  /** Date de la copie (ISO). */
  savedAt: string;
  data: T;
}

/** « acathecpa.brouillon.v1.cours.3.nouveau », « …cours.3.40 ». */
export const backupKey = (kind: string, userId: number | string, id: number | string) =>
  `${PREFIX}${kind}.${userId}.${id}`;

export function readBackup<T>(key: string): DraftBackup<T> | null {
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as DraftBackup<T>;
    if (!parsed || typeof parsed.savedAt !== 'string' || parsed.data === undefined) return null;
    return parsed;
  } catch {
    return null;
  }
}

/** false si le navigateur refuse (navigation privée, espace plein). */
export function writeBackup<T>(key: string, data: T): boolean {
  try {
    const backup: DraftBackup<T> = { savedAt: new Date().toISOString(), data };
    window.localStorage.setItem(key, JSON.stringify(backup));
    return true;
  } catch {
    return false;
  }
}

export function removeBackup(key: string): void {
  try {
    window.localStorage.removeItem(key);
  } catch {
    /* rien à faire */
  }
}

/** Efface les copies trop anciennes (appelé à l'ouverture d'un éditeur). */
export function purgeOldBackups(maxAgeDays = MAX_AGE_DAYS): void {
  try {
    const limit = Date.now() - maxAgeDays * 24 * 3600 * 1000;
    const stale: string[] = [];
    for (let i = 0; i < window.localStorage.length; i++) {
      const key = window.localStorage.key(i);
      if (!key?.startsWith(PREFIX)) continue;
      const backup = readBackup<unknown>(key);
      const time = backup ? Date.parse(backup.savedAt) : NaN;
      if (!backup || Number.isNaN(time) || time < limit) stale.push(key);
    }
    stale.forEach(removeBackup);
  } catch {
    /* rien à faire */
  }
}

/** « le 17/12/2026 à 18 h 42 ». */
export function backupDateLabel(savedAt: string): string {
  const date = new Date(savedAt);
  if (Number.isNaN(date.getTime())) return '';
  const day = date.toLocaleDateString('fr-FR', { day: '2-digit', month: '2-digit', year: 'numeric' });
  return `le ${day} à ${timeLabel(date)}`;
}

/** « 18 h 42 ». */
export function timeLabel(date: Date): string {
  return `${date.getHours()} h ${String(date.getMinutes()).padStart(2, '0')}`;
}
