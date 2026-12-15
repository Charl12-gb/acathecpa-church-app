// Documentation : rendu des chapitres (Markdown → HTML nettoyé), sommaire et
// recherche plein texte (sans tenir compte des accents ni des majuscules).
import { Marked, type Token, type Tokens } from 'marked';
import DOMPurify from 'dompurify';

export interface DocSection {
  id: string;
  title: string;
  level: number; // 1 : chapitre, 2 : section, 3 : sous-section
}

export interface DocEntry {
  chapterSlug: string;
  chapterTitle: string;
  sectionId: string;
  sectionTitle: string;
  text: string;
  norm: string;
  normTitle: string;
}

export interface RenderedChapter {
  slug: string;
  title: string;
  html: string;
  sections: DocSection[];
  entries: DocEntry[];
  figures: number;
}

export interface SearchResult {
  entry: DocEntry;
  snippet: string; // HTML : texte échappé, termes trouvés dans <mark>
  score: number;
}

const CALLOUTS: Record<string, string> = {
  astuce: 'astuce',
  'a savoir': 'savoir',
  important: 'important',
  attention: 'attention',
};

/** « Élève » → « eleve » : comparaison sans accents ni majuscules. */
export const normalize = (value: string): string =>
  value.normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[’‘]/g, "'").toLowerCase();

const slugify = (value: string): string =>
  normalize(value).replace(/<[^>]+>/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '') || 'section';

const escapeHtml = (value: string): string =>
  value.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

/** Texte lisible d'un morceau de Markdown (pour la recherche). */
const plainText = (raw: string): string =>
  raw
    .replace(/!\[([^\]]*)\]\([^)]*\)/g, ' $1 ')
    .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/^\s{0,3}>\s?/gm, '')
    .replace(/^\s*([-*+]|\d+[.)])\s+/gm, '')
    .replace(/^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$/gm, ' ')
    .replace(/[|*_`#]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();

/** Terme de recherche → expression qui accepte les lettres accentuées. */
const ACCENTS: Record<string, string> = {
  a: 'aàâäá', c: 'cç', e: 'eéèêë', i: 'iîïí', o: 'oôöó', u: 'uùûüú', y: 'yÿ', "'": "'’‘",
};
const termPattern = (term: string): string =>
  [...term]
    .map(ch => (ACCENTS[ch] ? `[${ACCENTS[ch]}]` : ch.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')))
    .join('');

const STOP_WORDS = new Set(['le', 'la', 'les', 'de', 'des', 'du', 'un', 'une', 'et', 'en', 'a', 'au', 'aux', 'l', 'd', 'pour', 'sur']);

/** Les mots de la recherche, normalisés (sans les petits mots s'il reste autre chose). */
export const searchTerms = (query: string): string[] => {
  const words = normalize(query).split(/[\s,;:!?()«»"]+/).map(w => w.replace(/^['-]+|['-]+$/g, '')).filter(w => w.length > 0);
  const useful = words.filter(w => !STOP_WORDS.has(w) && w.length > 1);
  return [...new Set(useful.length ? useful : words)];
};

export const termsRegExp = (terms: string[]): RegExp | null =>
  terms.length ? new RegExp(`(${[...terms].sort((a, b) => b.length - a.length).map(termPattern).join('|')})`, 'gi') : null;

/** Titres de chapitres et de sections, pour transformer les renvois en liens. */
export interface DocIndex {
  chapters: Map<string, string>; // titre normalisé → slug
  sections: Map<string, Array<{ slug: string; id: string }>>; // titre normalisé → emplacements
}

const SECTION_HREF = (slug: string, id: string) => `/documentation/${slug}${id !== slug ? `#${id}` : ''}`;

/** Sommaire d'un chapitre (mêmes identifiants que le rendu). */
export function outlineChapter(chapter: { slug: string; markdown: string }): DocSection[] {
  const sections: DocSection[] = [];
  const used = new Map<string, number>();
  for (const token of new Marked().lexer(chapter.markdown) as Token[]) {
    if (token.type !== 'heading') continue;
    const heading = token as Tokens.Heading;
    const title = plainText(heading.text);
    let id = chapter.slug;
    if (heading.depth > 1) {
      const base = `${chapter.slug}--${slugify(title)}`;
      const n = used.get(base) ?? 0;
      used.set(base, n + 1);
      id = n ? `${base}-${n + 1}` : base;
    }
    sections.push({ id, title, level: heading.depth });
  }
  return sections;
}

export function buildIndex(chapters: Array<{ slug: string; title: string; markdown: string }>): DocIndex {
  const index: DocIndex = { chapters: new Map(), sections: new Map() };
  for (const chapter of chapters) {
    index.chapters.set(normalize(chapter.title), chapter.slug);
    for (const section of outlineChapter(chapter)) {
      if (section.level < 2) continue;
      const key = normalize(section.title);
      index.sections.set(key, [...(index.sections.get(key) ?? []), { slug: chapter.slug, id: section.id }]);
    }
  }
  return index;
}

/** « chapitre *Votre compte* », « section *Passer un quiz* » → lien, si le titre existe sans ambiguïté. */
const resolveXref = (index: DocIndex | undefined, currentSlug: string, text: string): string | null => {
  if (!index) return null;
  const key = normalize(text.replace(/\s+/g, ' ').trim());
  const chapter = index.chapters.get(key);
  if (chapter) return SECTION_HREF(chapter, chapter);
  const places = index.sections.get(key) ?? [];
  const here = places.filter(p => p.slug === currentSlug);
  const target = here.length === 1 ? here[0] : places.length === 1 ? places[0] : null;
  return target ? SECTION_HREF(target.slug, target.id) : null;
};

export function renderChapter(
  chapter: { slug: string; title: string; markdown: string },
  imageUrl: (name: string) => string,
  index?: DocIndex,
  imageSize?: (name: string) => [number, number] | undefined,
): RenderedChapter {
  const marked = new Marked({ gfm: true, breaks: false });
  const tokens = marked.lexer(chapter.markdown);

  // Identifiants des titres, dans l'ordre : partagés par le sommaire, la recherche et le rendu.
  const sections = outlineChapter(chapter);
  let outlineIndex = 0;
  const entries: DocEntry[] = [];
  let current: DocEntry | null = null;
  const startEntry = (id: string, title: string) => {
    current = { chapterSlug: chapter.slug, chapterTitle: chapter.title, sectionId: id, sectionTitle: title, text: '', norm: '', normTitle: normalize(title) };
    entries.push(current);
  };
  const add = (text: string) => {
    if (!text) return;
    if (!current) startEntry(chapter.slug, chapter.title);
    current!.text += (current!.text ? ' ' : '') + text;
  };

  for (const token of tokens as Token[]) {
    if (token.type === 'heading') {
      const { id, title, level } = sections[outlineIndex++];
      if (level <= 3) startEntry(id, title);
      else add(title);
    } else if (token.type !== 'space' && token.type !== 'hr') {
      add(plainText(token.raw));
    }
  }
  for (const entry of entries) entry.norm = normalize(entry.text);

  let headingIndex = 0;
  let figures = 0;
  marked.use({
    renderer: {
      heading({ tokens: inline, depth }: Tokens.Heading) {
        const section = sections[headingIndex++];
        const id = section?.id ?? '';
        return `<h${depth} id="${escapeHtml(id)}" class="doc-h${depth}">${this.parser.parseInline(inline)}</h${depth}>\n`;
      },
      image({ href, text }: Tokens.Image) {
        figures += 1;
        const name = (href || '').split('/').pop() || '';
        const caption = escapeHtml(text || '');
        const size = imageSize?.(name);
        const dims = size ? ` width="${size[0]}" height="${size[1]}"` : '';
        return (
          `<figure class="doc-figure"><img src="${escapeHtml(imageUrl(name))}" alt="${caption}"${dims} loading="lazy" data-zoom="1">` +
          (caption ? `<figcaption>${caption}</figcaption>` : '') +
          `</figure>`
        );
      },
      paragraph({ tokens: inline }: Tokens.Paragraph) {
        const meaningful = inline.filter(t => !(t.type === 'text' && !t.raw.trim()) && t.type !== 'br');
        if (meaningful.length && meaningful.every(t => t.type === 'image')) return this.parser.parseInline(meaningful) + '\n';
        return `<p>${this.parser.parseInline(inline)}</p>\n`;
      },
      blockquote({ tokens: inner }: Tokens.Blockquote) {
        const body = this.parser.parse(inner);
        const first = body.match(/^\s*<p><strong>([^<]+)<\/strong>/);
        const kind = first ? CALLOUTS[normalize(first[1]).replace(/\s*:?\s*$/, '')] : undefined;
        return kind
          ? `<div class="doc-callout doc-callout--${kind}" role="note">${body}</div>\n`
          : `<blockquote>${body}</blockquote>\n`;
      },
      em({ tokens: inline }: Tokens.Em) {
        const inner = this.parser.parseInline(inline);
        const href = resolveXref(index, chapter.slug, inner.replace(/<[^>]+>/g, ''));
        return href ? `<a href="${escapeHtml(href)}" class="doc-xref"><em>${inner}</em></a>` : `<em>${inner}</em>`;
      },
      link({ href, tokens: inline }: Tokens.Link) {
        // Pas de lien vers l'extérieur dans la documentation : le texte seul.
        const text = this.parser.parseInline(inline);
        return /^#/.test(href || '') ? `<a href="${escapeHtml(href)}">${text}</a>` : text;
      },
    },
  });

  const raw = (marked.parser(tokens) as string)
    .replace(/<table>/g, '<div class="doc-table"><table>')
    .replace(/<\/table>/g, '</table></div>');
  const html = DOMPurify.sanitize(raw, { ADD_ATTR: ['loading', 'data-zoom'] }) as string;

  return { slug: chapter.slug, title: chapter.title, html, sections, entries, figures };
}

/** Résultats classés : tous les mots doivent être présents (titre ou texte de la section). */
export function searchDocumentation(chapters: RenderedChapter[], query: string, limit = 40): SearchResult[] {
  const terms = searchTerms(query);
  const re = termsRegExp(terms);
  if (!re) return [];
  const phrase = normalize(query).replace(/\s+/g, ' ').trim();
  const results: SearchResult[] = [];
  for (const chapter of chapters) {
    for (const entry of chapter.entries) {
      const haystack = `${entry.normTitle} ${entry.norm}`;
      if (!terms.every(t => haystack.includes(t))) continue;
      let score = 0;
      for (const t of terms) {
        if (entry.normTitle.includes(t)) score += 10;
        score += Math.min(entry.norm.split(t).length - 1, 8);
      }
      // L'expression entière (« mot de passe oublié ») compte plus que des mots épars.
      if (terms.every(t => entry.normTitle.includes(t))) score += 25;
      if (phrase.includes(' ') && entry.normTitle.includes(phrase)) score += 40;
      else if (phrase.includes(' ') && entry.norm.includes(phrase)) score += 10;
      results.push({ entry, snippet: snippet(entry, re), score });
    }
  }
  return results.sort((a, b) => b.score - a.score).slice(0, limit);
}

function snippet(entry: DocEntry, re: RegExp): string {
  const text = entry.text;
  re.lastIndex = 0;
  const found = re.exec(text);
  const at = found ? found.index : 0;
  const start = Math.max(0, at - 70);
  const end = Math.min(text.length, at + 150);
  const piece = (start > 0 ? '… ' : '') + text.slice(start, end).trim() + (end < text.length ? ' …' : '');
  re.lastIndex = 0;
  return escapeHtml(piece).replace(re, '<mark>$1</mark>');
}

/** Surligne les mots cherchés dans la page affichée (et retire les anciens surlignages). */
export function highlightIn(container: HTMLElement, query: string): number {
  clearHighlights(container);
  const re = termsRegExp(searchTerms(query));
  if (!re) return 0;
  const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT, {
    acceptNode: node =>
      node.nodeValue && node.nodeValue.trim() && !(node.parentElement?.closest('mark, script, style'))
        ? NodeFilter.FILTER_ACCEPT
        : NodeFilter.FILTER_REJECT,
  });
  const nodes: Text[] = [];
  while (walker.nextNode()) nodes.push(walker.currentNode as Text);
  let count = 0;
  for (const node of nodes) {
    const value = node.nodeValue || '';
    re.lastIndex = 0;
    if (!re.test(value)) continue;
    re.lastIndex = 0;
    const fragment = document.createDocumentFragment();
    let last = 0;
    value.replace(re, (match, _g, offset: number) => {
      if (offset > last) fragment.appendChild(document.createTextNode(value.slice(last, offset)));
      const mark = document.createElement('mark');
      mark.className = 'doc-hit';
      mark.textContent = match;
      fragment.appendChild(mark);
      last = offset + match.length;
      count += 1;
      return match;
    });
    if (last < value.length) fragment.appendChild(document.createTextNode(value.slice(last)));
    node.parentNode?.replaceChild(fragment, node);
  }
  return count;
}

export function clearHighlights(container: HTMLElement): void {
  container.querySelectorAll('mark.doc-hit').forEach(mark => {
    mark.replaceWith(document.createTextNode(mark.textContent || ''));
  });
  container.normalize();
}
