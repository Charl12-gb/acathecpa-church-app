import { test, expect, type Page } from '@playwright/test'
import { readdirSync, readFileSync } from 'node:fs'
import { join, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

/**
 * A new student goes through the whole journey in the browser, on the course
 * seeded by backend/tests/e2e_seed.py ("Comptabilité OHADA - Les fondamentaux",
 * 15 000 XOF, 3 lessons + 1 quiz of 2 questions, 2 attempts).
 */
const COURSE = 'Comptabilité OHADA - Les fondamentaux'
const STUDENT = {
  name: 'Awa Koné',
  email: `awa.kone.${Date.now()}@acathecpa.test`,
  phone: `+22507${String(Date.now()).slice(-8)}`,
  password: 'Password123!',
}

/** Confirmation link from the sign-up email (written to files by config.settings_e2e). */
function verificationToken(email: string): string {
  const dir = join(dirname(fileURLToPath(import.meta.url)), '../../backend/.e2e/mail')
  for (const file of readdirSync(dir).sort().reverse()) {
    const raw = readFileSync(join(dir, file), 'utf8').replace(/=\r?\n/g, '').replace(/=3D/g, '=')
    if (!raw.includes(email)) continue
    const match = raw.match(/verify-email\?token=([^\s"<]+)/)
    if (match) return match[1]
  }
  throw new Error(`No confirmation email for ${email}`)
}

async function completeLesson(page: Page, title: string) {
  await expect(page.getByRole('heading', { level: 2, name: title })).toBeVisible()
  await page.getByRole('button', { name: 'Marquer la leçon comme terminée et continuer' }).click()
}

test('a student signs up, pays, follows the course, passes the quiz and gets a verifiable certificate', async ({ page, browser }) => {
  // 1. Sign-up
  await page.goto('/register')
  await page.locator('#name').fill(STUDENT.name)
  await page.locator('#email').fill(STUDENT.email)
  await page.locator('#phone').fill(STUDENT.phone)
  await page.locator('#country').click()
  await page.locator('.ss-search-input').fill('Côte')
  await page.getByRole('option', { name: "Côte d'Ivoire" }).click()
  await page.locator('#birthdate').fill('1998-04-12')
  await page.locator('#password').fill(STUDENT.password)
  await page.locator('#confirm_password').fill(STUDENT.password)
  await page.locator('#terms').check()
  await page.locator('button[type="submit"]').click()
  await expect(page).toHaveURL(/\/login\?registered=1$/)
  await expect(page.getByText('Compte créé !')).toBeVisible()

  // 2. Login
  await page.locator('#identifier').fill(STUDENT.email)
  await page.locator('#password').fill(STUDENT.password)
  await page.locator('button[type="submit"]').click()
  await expect(page).toHaveURL(/\/dashboard$/)

  // 3. Catalogue -> course page
  await page.locator('.nav-item', { hasText: 'Explorer les cours' }).click()
  await page.getByRole('link', { name: COURSE }).first().click()
  await expect(page).toHaveURL(/\/course\/\d+$/)
  const coursePath = new URL(page.url()).pathname
  // Not enrolled yet: lessons are listed, no content is reachable.
  await expect(page.getByText('Le plan comptable').first()).toBeVisible()

  // 4. Paying needs a confirmed email address.
  await page.getByRole('button', { name: "Payer et s'inscrire" }).click()
  await expect(page.getByRole('heading', { name: 'Confirmez votre adresse email' })).toBeVisible()
  await page.locator('.pay-close').click()
  await page.goto(`/verify-email?token=${verificationToken(STUDENT.email)}`)
  await expect(page.getByRole('heading', { name: 'Adresse email confirmée' })).toBeVisible()

  // 5. Simulated payment: the server enrols the student once the payment is confirmed.
  await page.goto(coursePath)
  await page.getByRole('button', { name: "Payer et s'inscrire" }).click()
  await expect(page.getByRole('heading', { name: 'Paiement' })).toBeVisible()
  await page.getByRole('button', { name: /Payer 15.000 XOF/ }).click()
  await expect(page.getByText('Paiement confirmé')).toBeVisible()
  await page.getByRole('button', { name: 'Accéder au cours' }).click()

  // 6. Lessons (the button above opens the first lesson)
  await completeLesson(page, 'Le plan comptable')
  await completeLesson(page, 'Les journaux')
  await completeLesson(page, 'Lire un bilan')
  await expect(page.getByText('75% complété')).toBeVisible()

  // 7. Quiz: first attempt fails...
  await expect(page.getByRole('heading', { name: 'Quiz : Quiz : le bilan' })).toBeVisible()
  await expect(page.getByText('Tentatives : 0 / 2')).toBeVisible()
  await page.getByRole('button', { name: 'Commencer le quiz' }).click()
  await page.getByLabel('À droite').check()
  await page.getByLabel('Vrai').check()
  await page.getByRole('button', { name: 'Soumettre mes réponses' }).click()
  await expect(page.getByText('Score : 0 % (0 / 3 points)')).toBeVisible()
  await expect(page.getByText('Échoué')).toBeVisible()

  // ...the second one passes.
  await page.getByRole('button', { name: 'Repasser le quiz' }).click()
  await page.getByLabel('À gauche').check()
  await page.getByLabel('Faux').check()
  await page.getByRole('button', { name: 'Soumettre mes réponses' }).click()
  await expect(page.getByText('Score : 100 % (3 / 3 points)')).toBeVisible()
  await expect(page.getByText('Réussi', { exact: true })).toBeVisible()
  await expect(page.getByText('100% complété')).toBeVisible()
  // Passed: no new try, and the correction shows the right answers.
  await expect(page.getByRole('button', { name: 'Repasser le quiz' })).toHaveCount(0)
  await expect(page.getByRole('heading', { name: 'Correction' })).toBeVisible()
  await expect(page.locator('.correction-option.is-correct')).toHaveCount(2)

  // 8. Certificate, straight from the last step
  await page.getByRole('button', { name: 'Obtenir mon certificat' }).click()
  await page.getByRole('link', { name: 'Voir mon certificat' }).click()
  await expect(page).toHaveURL(/\/certificates$/)
  const codeLink = page.getByRole('link', { name: /CERT-[0-9A-F]{10}/ })
  const code = (await codeLink.innerText()).trim()

  // 9. Anyone, without an account, can verify it.
  const visitor = await browser.newPage()
  await visitor.goto(`/certificates/verify/${code}`)
  await expect(visitor.getByText('Certificat authentique')).toBeVisible()
  await expect(visitor.getByText(STUDENT.name)).toBeVisible()
  await expect(visitor.getByText(COURSE)).toBeVisible()
  await visitor.close()
})

test('a visitor can browse the catalogue but not open lessons', async ({ page }) => {
  await page.goto('/browse-courses')
  await page.getByRole('link', { name: COURSE }).first().click()
  await expect(page).toHaveURL(/\/course\/\d+$/)
  // The outline is public...
  await expect(page.getByText('Le plan comptable').first()).toBeVisible()
  await expect(page.getByRole('button', { name: "Se connecter pour s'inscrire" })).toBeVisible()
  // ...the lesson viewer is not.
  const courseId = page.url().split('/').pop()
  await page.goto(`/lesson/${courseId}/1`)
  await expect(page).toHaveURL(/\/login$/)
})

test('an unknown certificate code is rejected', async ({ page }) => {
  await page.goto('/certificates/verify/CERT-0000000000')
  await expect(page.getByText('Aucun certificat ne correspond au code « CERT-0000000000 »')).toBeVisible()
})
