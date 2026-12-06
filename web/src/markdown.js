// Minimal, safe Markdown for chat replies: the text is HTML-escaped first, then only
// bold, italics, inline code, code blocks, headings and lists are turned into tags. No links, no raw HTML.
import { esc } from './ui.js';

const inline = (s) => s
  .split(/(`[^`\n]+`)/)
  .map((part) => (part.length > 2 && part.startsWith('`') && part.endsWith('`')
    ? `<code>${part.slice(1, -1)}</code>`
    : part
      .replace(/\*\*([^\n]+?)\*\*/g, '<strong>$1</strong>')
      .replace(/(^|[\s(])\*(?![\s*])([^*\n]+?)\*(?=$|[\s).,!?:;])/g, '$1<em>$2</em>')))
  .join('');

export function renderMarkdown(text) {
  const out = [];
  let list = null; // 'ul' | 'ol'
  let code = null; // lines of an open code block
  const closeList = () => { if (list) { out.push(`</${list}>`); list = null; } };
  const closeCode = () => { out.push(`<pre><code>${code.join('\n')}</code></pre>`); code = null; };

  for (const line of esc(String(text ?? '')).split(/\r?\n/)) {
    if (/^\s*```/.test(line)) {
      if (code) closeCode(); else { closeList(); code = []; }
      continue;
    }
    if (code) { code.push(line); continue; }
    const bullet = line.match(/^\s*[-*•]\s+(.*)$/);
    const numbered = line.match(/^\s*(\d+)[.)]\s+(.*)$/);
    if (bullet || numbered) {
      const type = bullet ? 'ul' : 'ol';
      if (list !== type) {
        closeList();
        out.push(type === 'ol' ? `<ol start="${Number(numbered[1])}">` : '<ul>');
        list = type;
      }
      out.push(`<li>${inline(bullet ? bullet[1] : numbered[2])}</li>`);
      continue;
    }
    closeList();
    if (!line.trim()) continue;
    const heading = line.match(/^#{1,6}\s+(.*)$/);
    out.push(heading ? `<p><strong>${inline(heading[1])}</strong></p>` : `<p>${inline(line)}</p>`);
  }
  if (code) closeCode();
  closeList();
  return out.join('');
}
