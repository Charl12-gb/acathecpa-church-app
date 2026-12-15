import { describe, it, expect } from 'vitest'
import { renderChapter, searchDocumentation, highlightIn, clearHighlights, normalize } from '../../src/services/documentation/markdown'

const chapter = {
  slug: '04-espace-etudiant',
  title: 'Espace étudiant',
  markdown: [
    '# Espace étudiant',
    '',
    'Votre espace pour suivre vos formations.',
    '',
    '## Passer un quiz',
    '',
    'Cliquez sur **Commencer le quiz**. Le score requis est indiqué.',
    '',
    '![Le quiz de fin de section](captures/04-quiz.jpg)',
    '',
    '> **Astuce** : vous pouvez réessayer.',
    '',
    '> **À savoir** : le meilleur score est gardé.',
    '',
    '| Statut | Sens |',
    '| --- | --- |',
    '| Réussi | Score atteint |',
    '',
    '## Obtenir le certificat',
    '',
    'Terminez toutes les leçons. <script>alert(1)</script>',
    '',
    '## Passer un quiz',
    '',
    'Doublon de titre.',
  ].join('\n'),
}

const render = () => renderChapter(chapter, name => `https://api.test/captures/${name}?t=abc`)

describe('rendu de la documentation', () => {
  it('donne un identifiant unique à chaque titre et construit le sommaire', () => {
    const r = render()
    expect(r.sections.map(s => [s.level, s.id])).toEqual([
      [1, '04-espace-etudiant'],
      [2, '04-espace-etudiant--passer-un-quiz'],
      [2, '04-espace-etudiant--obtenir-le-certificat'],
      [2, '04-espace-etudiant--passer-un-quiz-2'],
    ])
    expect(r.html).toContain('<h2 id="04-espace-etudiant--passer-un-quiz-2"')
  })

  it('affiche les captures en figure avec légende, via le laissez-passer', () => {
    const r = render()
    expect(r.figures).toBe(1)
    expect(r.html).toContain('<figure class="doc-figure"><img src="https://api.test/captures/04-quiz.jpg?t=abc" alt="Le quiz de fin de section"')
    expect(r.html).toContain('<figcaption>Le quiz de fin de section</figcaption>')
    expect(r.html).not.toMatch(/<p>\s*<figure/)
  })

  it("réserve la place des captures dont on connaît la taille", () => {
    const r = renderChapter(chapter, n => n, undefined, n => (n === '04-quiz.jpg' ? [1280, 800] : undefined))
    expect(r.html).toContain('alt="Le quiz de fin de section" width="1280" height="800" loading="lazy"')
  })

  it('transforme les encadrés, enveloppe les tableaux et retire le HTML dangereux', () => {
    const r = render()
    expect(r.html).toContain('doc-callout doc-callout--astuce')
    expect(r.html).toContain('doc-callout doc-callout--savoir')
    expect(r.html).toContain('<div class="doc-table"><table>')
    expect(r.html).not.toContain('<script')
  })
})

describe('recherche', () => {
  it('trouve sans tenir compte des accents ni des majuscules, titre en premier', () => {
    const results = searchDocumentation([render()], 'SCORE requis')
    expect(results[0].entry.sectionTitle).toBe('Passer un quiz')
    expect(results[0].snippet).toContain('<mark>score</mark>')
    expect(searchDocumentation([render()], 'lecons')[0].entry.sectionTitle).toBe('Obtenir le certificat')
    expect(searchDocumentation([render()], 'introuvable xyz')).toEqual([])
  })

  it('cherche aussi dans les légendes des captures', () => {
    expect(searchDocumentation([render()], 'fin de section')[0].entry.sectionTitle).toBe('Passer un quiz')
  })

  it('surligne les mots dans la page puis retire le surlignage', () => {
    const el = document.createElement('div')
    el.innerHTML = '<p>Les leçons terminées et la <strong>Leçon</strong> suivante.</p>'
    expect(highlightIn(el, 'lecon')).toBe(2)
    expect(el.querySelectorAll('mark.doc-hit')[0].textContent).toBe('leçon')
    clearHighlights(el)
    expect(el.querySelector('mark')).toBeNull()
    expect(el.textContent).toBe('Les leçons terminées et la Leçon suivante.')
  })

  it('normalise accents et apostrophes', () => {
    expect(normalize('L’Élève')).toBe("l'eleve")
  })
})

describe('renvois entre chapitres', () => {
  it('transforme « chapitre *Titre* » et « section *Titre* » en liens, sauf titre ambigu', async () => {
    const { buildIndex } = await import('../../src/services/documentation/markdown')
    const other = {
      slug: '08-reference',
      title: 'Référence',
      markdown: '# Référence\n\n## Le certificat\n\nRègles.\n\n## Passer un quiz\n\nAutre.\n',
    }
    const current = {
      slug: '03-votre-compte',
      title: 'Votre compte',
      markdown: '# Votre compte\n\nVoir le chapitre *Référence*, section *Le certificat*. Aussi *Passer un quiz* et *Inconnu*.\n',
    }
    const index = buildIndex([current, other, chapter])
    const r = renderChapter(current, n => n, index)
    expect(r.html).toContain('<a href="/documentation/08-reference" class="doc-xref"><em>Référence</em></a>')
    expect(r.html).toContain('<a href="/documentation/08-reference#08-reference--le-certificat" class="doc-xref"><em>Le certificat</em></a>')
    // « Passer un quiz » existe dans deux chapitres (ni l'un ni l'autre n'est le chapitre courant) : pas de lien.
    expect(r.html).toContain('<em>Passer un quiz</em>')
    expect(r.html).not.toContain('class="doc-xref"><em>Passer un quiz')
    expect(r.html).toContain('<em>Inconnu</em>')
  })
})
