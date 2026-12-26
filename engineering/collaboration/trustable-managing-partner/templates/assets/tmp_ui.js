/**
 * Trustable Managing Partner — Shared Frontend Utilities (`tmp_ui.js`).
 *
 * Single DRY source of truth loaded by `base.html` across Overview, Project,
 * Storage, and Conversations pages: XSS escaping, Read/Write mode detection,
 * theme toggle persistence, toast notices, topic palette mapping, and
 * ASCII-preserving rich answer rendering.
 */
(function (global) {
  'use strict';

  const TOPIC_PALETTE = [
    {
      pill: 'bg-sky-500/10 text-sky-700 dark:text-sky-300 border-sky-500/30',
      border: 'border-l-4 border-l-sky-500',
      tint: 'bg-sky-500/5 dark:bg-sky-500/10',
    },
    {
      pill: 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border-emerald-500/30',
      border: 'border-l-4 border-l-emerald-500',
      tint: 'bg-emerald-500/5 dark:bg-emerald-500/10',
    },
    {
      pill: 'bg-amber-500/10 text-amber-700 dark:text-amber-300 border-amber-500/30',
      border: 'border-l-4 border-l-amber-500',
      tint: 'bg-amber-500/5 dark:bg-amber-500/10',
    },
    {
      pill: 'bg-violet-500/10 text-violet-700 dark:text-violet-300 border-violet-500/30',
      border: 'border-l-4 border-l-violet-500',
      tint: 'bg-violet-500/5 dark:bg-violet-500/10',
    },
    {
      pill: 'bg-rose-500/10 text-rose-700 dark:text-rose-300 border-rose-500/30',
      border: 'border-l-4 border-l-rose-500',
      tint: 'bg-rose-500/5 dark:bg-rose-500/10',
    },
    {
      pill: 'bg-teal-500/10 text-teal-700 dark:text-teal-300 border-teal-500/30',
      border: 'border-l-4 border-l-teal-500',
      tint: 'bg-teal-500/5 dark:bg-teal-500/10',
    },
  ];

  function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, function (ch) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
    });
  }

  function cleanUserPrompt(raw) {
    return String(raw || '')
      .replace(/<ADDITIONAL_METADATA>[\s\S]*?<\/ADDITIONAL_METADATA>/gi, '')
      .replace(/<ADDITIONAL_METADATA>[\s\S]*$/gi, '')
      .replace(/<\/?USER_REQUEST>/gi, '')
      .replace(/\n{3,}/g, '\n\n')
      .trim();
  }

  function topicStyle(topic) {
    const key = String(topic || 'general');
    let hash = 0;
    for (let i = 0; i < key.length; i += 1) {
      hash = (hash * 31 + key.charCodeAt(i)) >>> 0;
    }
    return TOPIC_PALETTE[hash % TOPIC_PALETTE.length];
  }

  async function apiFetch(url, options) {
    const opts = Object.assign({ cache: 'no-store' }, options || {});
    if (opts.body && typeof opts.body === 'object') {
      opts.headers = Object.assign({ 'Content-Type': 'application/json' }, opts.headers || {});
      opts.body = JSON.stringify(opts.body);
    }
    const res = await fetch(url, opts);
    let data = {};
    try {
      data = await res.json();
    } catch (_) {
      data = {};
    }
    return { ok: res.ok && data.ok !== false, status: res.status, data };
  }

  function toast(message, kind) {
    let host = document.getElementById('tmp-toast-host');
    if (!host) {
      host = document.createElement('div');
      host.id = 'tmp-toast-host';
      host.className = 'fixed bottom-4 right-4 z-50 space-y-2 max-w-sm';
      document.body.appendChild(host);
    }
    const tone =
      kind === 'error'
        ? 'border-rose-500/40 bg-rose-950/95 text-rose-100'
        : kind === 'info'
          ? 'border-sky-500/40 bg-slate-900/95 text-slate-100'
          : 'border-emerald-500/40 bg-emerald-950/95 text-emerald-100';
    const item = document.createElement('div');
    item.className = 'px-3.5 py-2.5 rounded-xl border text-xs font-medium shadow-lg backdrop-blur transition ' + tone;
    item.textContent = String(message || '');
    host.appendChild(item);
    setTimeout(function () {
      item.remove();
    }, 3400);
  }

  function isAsciiLine(line) {
    if (!line) return false;
    if (/[┌┐└┘├┤┬┴┼│─═║╔╗╚╝╠╣╦╩╬]/.test(line)) return true;
    if (/^\s*[+|\\\/].*[+|\\\/-]\s*$/.test(line)) return true;
    if (/^\s*[-+=]{3,}/.test(line) && /[+|>]/.test(line)) return true;
    return false;
  }

  function formatInlineText(escapedText) {
    return escapedText
      .replace(/`([^`\n]+)`/g, '<code class="px-1 py-0.5 rounded bg-slate-200/80 dark:bg-slate-800 font-mono text-[0.85em]">$1</code>')
      .replace(/\*\*([^*\n]+)\*\*/g, '<strong class="font-semibold text-slate-900 dark:text-white">$1</strong>');
  }

  function renderPlainSegment(rawSegment) {
    const lines = String(rawSegment || '').split('\n');
    const chunks = [];
    let i = 0;

    while (i < lines.length) {
      if (isAsciiLine(lines[i])) {
        const boxLines = [];
        while (i < lines.length && (isAsciiLine(lines[i]) || (boxLines.length > 0 && lines[i].trim() === '' && i + 1 < lines.length && isAsciiLine(lines[i + 1])))) {
          boxLines.push(lines[i]);
          i += 1;
        }
        chunks.push(
          '<pre class="ascii-safe my-2.5 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-100/90 dark:bg-slate-950 p-3 text-xs text-slate-800 dark:text-slate-200"><code>' +
            esc(boxLines.join('\n')) +
            '</code></pre>'
        );
        continue;
      }

      const line = lines[i];
      if (/^#{1,4}\s+/.test(line)) {
        const headingText = line.replace(/^#{1,4}\s+/, '');
        chunks.push('<h4 class="mt-3 mb-1 text-sm font-semibold text-slate-900 dark:text-slate-100">' + formatInlineText(esc(headingText)) + '</h4>');
        i += 1;
        continue;
      }

      if (/^\s*[-*•]\s+/.test(line)) {
        const listItems = [];
        while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) {
          listItems.push('<li>' + formatInlineText(esc(lines[i].replace(/^\s*[-*•]\s+/, ''))) + '</li>');
          i += 1;
        }
        chunks.push('<ul class="list-disc pl-5 my-2 space-y-1 text-sm leading-relaxed">' + listItems.join('') + '</ul>');
        continue;
      }

      if (!line.trim()) {
        i += 1;
        continue;
      }

      const para = [];
      while (i < lines.length && lines[i].trim() && !isAsciiLine(lines[i]) && !/^#{1,4}\s+/.test(lines[i]) && !/^\s*[-*•]\s+/.test(lines[i])) {
        para.push(formatInlineText(esc(lines[i])));
        i += 1;
      }
      chunks.push('<p class="my-2 text-sm leading-relaxed whitespace-pre-wrap">' + para.join('<br>') + '</p>');
    }
    return chunks.join('');
  }

  /**
   * Render AI answer text while preserving fenced blocks and ASCII diagrams cleanly.
   */
  function renderRichText(rawText) {
    const src = String(rawText || '');
    const fenceRe = /```([A-Za-z0-9_-]*)\n([\s\S]*?)```/g;
    const out = [];
    let lastIndex = 0;
    let match;

    while ((match = fenceRe.exec(src)) !== null) {
      if (match.index > lastIndex) {
        out.push(renderPlainSegment(src.slice(lastIndex, match.index)));
      }
      const lang = match[1] ? '<span class="block text-[10px] uppercase tracking-wider text-slate-400 mb-1">' + esc(match[1]) + '</span>' : '';
      out.push(
        '<pre class="ascii-safe my-2.5 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-100/90 dark:bg-slate-950 p-3 text-xs text-slate-800 dark:text-slate-200">' +
          lang +
          '<code>' +
          esc(match[2].replace(/\n$/, '')) +
          '</code></pre>'
      );
      lastIndex = fenceRe.lastIndex;
    }

    if (lastIndex < src.length) {
      out.push(renderPlainSegment(src.slice(lastIndex)));
    }
    return out.join('') || '<p class="text-sm text-slate-500">Empty response.</p>';
  }

  function initShell() {
    const html = document.documentElement;
    if (localStorage.getItem('tmp-theme') === 'light') {
      html.classList.remove('dark');
    }
    const themeBtn = document.getElementById('theme-toggle');
    if (themeBtn) {
      const syncLabel = function () {
        themeBtn.textContent = html.classList.contains('dark') ? 'Light Mode' : 'Dark Mode';
      };
      syncLabel();
      themeBtn.addEventListener('click', function () {
        html.classList.toggle('dark');
        localStorage.setItem('tmp-theme', html.classList.contains('dark') ? 'dark' : 'light');
        syncLabel();
      });
    }

    global.__TMP_WRITE_MODE__ = false;
    if (window.location.protocol === 'http:' || window.location.protocol === 'https:') {
      apiFetch('/api/health')
        .then(function (res) {
          if (!res.ok || !res.data || res.data.mode !== 'write') return;
          global.__TMP_WRITE_MODE__ = true;
          const badge = document.getElementById('mode-badge');
          if (badge) {
            badge.textContent = 'Write Mode';
            badge.className = 'px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300';
          }
          const footer = document.getElementById('mode-footer');
          if (footer) {
            footer.textContent = 'Generated by Trustable Managing Partner · Write Mode active on 127.0.0.1.';
          }
          document.querySelectorAll('.write-mode-only').forEach(function (el) {
            el.classList.remove('hidden');
          });
          const syncSnapshotUi = function (snap) {
            const snapBadge = document.getElementById('snapshot-badge');
            const pubBtn = document.getElementById('publish-snapshot-btn');
            if (!snap || !snapBadge) return;
            const stale = snap.state === 'stale' || Boolean(snap.dirty_after_live_edit);
            if (stale) {
              snapBadge.textContent = 'Snapshot: Pending publish' + (snap.pending_count ? ' (' + snap.pending_count + ')' : '');
              snapBadge.className = 'px-2.5 py-1 rounded-full text-xs font-medium bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-200';
              if (pubBtn) pubBtn.classList.remove('hidden');
            } else {
              snapBadge.textContent = 'Snapshot: ' + (snap.published_display || 'Fresh');
              snapBadge.className = 'px-2.5 py-1 rounded-full text-xs font-medium bg-emerald-50 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300';
              if (pubBtn) pubBtn.classList.add('hidden');
            }
          };
          apiFetch('/api/snapshot/status').then(function (sRes) {
            if (sRes.ok && sRes.data && sRes.data.snapshot) syncSnapshotUi(sRes.data.snapshot);
          }).catch(function () {});
          const pubBtn = document.getElementById('publish-snapshot-btn');
          if (pubBtn) {
            pubBtn.addEventListener('click', function () {
              pubBtn.disabled = true;
              pubBtn.textContent = 'Publishing...';
              apiFetch('/api/snapshot/publish', { method: 'POST', body: '{}' }).then(function (pRes) {
                pubBtn.disabled = false;
                pubBtn.textContent = 'Publish Snapshot';
                if (pRes.ok && pRes.data && pRes.data.snapshot) syncSnapshotUi(pRes.data.snapshot);
              }).catch(function () {
                pubBtn.disabled = false;
                pubBtn.textContent = 'Publish Snapshot';
              });
            });
          }
          window.dispatchEvent(new CustomEvent('tmp:write-mode', { detail: res.data }));
        })
        .catch(function () {});
    }
  }

  function renderSearchChips(container, chips, meta, onRemove, onClearAll) {
    if (!container) return;
    if ((!chips || !chips.length) && !meta) {
      container.classList.add('hidden');
      container.innerHTML = '';
      return;
    }
    container.classList.remove('hidden');
    const engineLabel = meta && meta.engine_used === 'cloud_groq'
      ? 'Groq BYOK'
      : (meta && meta.engine_used === 'local_ollama' ? 'Local Ollama' : 'Spice Rack FTS5');
    const engineCls = meta && meta.engine_used && meta.engine_used !== 'spice_rack_fts5'
      ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30'
      : 'bg-sky-500/10 text-sky-700 dark:text-sky-300 border-sky-500/30';
    const tokPart = meta && meta.tokens_used ? ' · ' + meta.tokens_used + ' tok' : '';
    const msPart = meta && meta.latency_ms ? ' · ' + meta.latency_ms + 'ms' : '';
    const chipHtml = (chips || []).map(function (c, idx) {
      const removable = c.key && c.key !== 'reason';
      return (
        '<span class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-slate-700 dark:text-slate-200">' +
        '<span class="text-slate-400 dark:text-slate-500 font-medium">' + esc(c.label) + ':</span> ' +
        '<span class="font-semibold">' + esc(c.value) + '</span>' +
        (removable
          ? '<button type="button" data-ai-chip-idx="' + idx + '" class="ml-0.5 text-slate-400 hover:text-rose-500 cursor-pointer" title="Remove filter">&times;</button>'
          : '') +
        '</span>'
      );
    }).join('');
    const fb = meta && meta.fallback_reason
      ? '<span class="text-[11px] text-amber-600 dark:text-amber-400" title="' + esc(meta.fallback_reason) + '">(' + esc(meta.fallback_reason) + ')</span>'
      : '';
    container.innerHTML =
      '<div class="flex flex-wrap items-center gap-1.5 pt-1">' +
      '<span class="text-[10px] uppercase tracking-wider font-semibold text-slate-400 dark:text-slate-500 mr-0.5">Why matched</span>' +
      chipHtml +
      '<span class="ml-auto inline-flex items-center gap-1.5">' +
      fb +
      '<span class="px-2 py-0.5 rounded-full text-[10px] font-semibold border ' + engineCls + '">' + esc(engineLabel + tokPart + msPart) + '</span>' +
      '<button type="button" data-ai-clear="1" class="text-[11px] text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 underline cursor-pointer">Reset</button>' +
      '</span></div>';
    container.querySelectorAll('[data-ai-chip-idx]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        const chip = chips[Number(btn.dataset.aiChipIdx)];
        if (chip && typeof onRemove === 'function') onRemove(chip);
      });
    });
    const clearBtn = container.querySelector('[data-ai-clear]');
    if (clearBtn && typeof onClearAll === 'function') {
      clearBtn.addEventListener('click', onClearAll);
    }
  }

  function initProgressiveSearch(opts) {
    const input = opts.inputEl;
    const trigger = opts.triggerBtn;
    const chipsEl = opts.chipsEl;
    if (!input) return;
    let lastChips = [];
    let lastMeta = null;

    async function runAiTranslate(forceAi) {
      const q = (input.value || '').trim();
      if (!q) {
        lastChips = [];
        lastMeta = null;
        renderSearchChips(chipsEl, [], null);
        if (typeof opts.onReset === 'function') opts.onReset();
        return;
      }
      if (!global.__TMP_WRITE_MODE__) {
        const localRes = typeof opts.localFallback === 'function'
          ? opts.localFallback(q)
          : { filters: { keywords: q }, why_matched: [{ key: 'keywords', label: 'Match', value: q, raw: q }] };
        lastChips = localRes.why_matched || [];
        lastMeta = { engine_used: 'spice_rack_fts5', latency_ms: 1, tokens_used: 0 };
        renderSearchChips(chipsEl, lastChips, lastMeta, handleRemoveChip, handleClearAll);
        if (typeof opts.onApply === 'function') opts.onApply(localRes.filters || {}, lastMeta);
        return;
      }
      if (trigger) {
        trigger.disabled = true;
        trigger.dataset.origText = trigger.dataset.origText || trigger.textContent;
        trigger.textContent = 'Thinking...';
      }
      const res = await apiFetch('/api/ai-search', {
        method: 'POST',
        body: { scope: opts.scope, query: q, force_ai: Boolean(forceAi) },
      });
      if (trigger) {
        trigger.disabled = false;
        trigger.textContent = trigger.dataset.origText || 'AI Filter';
      }
      if (!res.ok) {
        toast(res.data.error || 'Search assist fell back to local filter', 'info');
        return;
      }
      lastChips = res.data.why_matched || [];
      lastMeta = res.data;
      renderSearchChips(chipsEl, lastChips, lastMeta, handleRemoveChip, handleClearAll);
      if (typeof opts.onApply === 'function') opts.onApply(res.data.filters || {}, res.data);
    }

    function handleRemoveChip(chip) {
      lastChips = lastChips.filter(function (c) { return !(c.key === chip.key && c.raw === chip.raw); });
      renderSearchChips(chipsEl, lastChips, lastChips.length ? lastMeta : null, handleRemoveChip, handleClearAll);
      if (typeof opts.onRemoveChip === 'function') opts.onRemoveChip(chip);
    }

    function handleClearAll() {
      input.value = '';
      lastChips = [];
      lastMeta = null;
      renderSearchChips(chipsEl, [], null);
      if (typeof opts.onReset === 'function') opts.onReset();
    }

    input.addEventListener('keydown', function (ev) {
      if (ev.key === 'Enter') {
        ev.preventDefault();
        runAiTranslate(false);
      }
    });
    if (trigger) {
      trigger.addEventListener('click', function () {
        runAiTranslate(true);
      });
    }
    return {
      run: runAiTranslate,
      clear: handleClearAll,
    };
  }

  const statusPanel = document.getElementById('partner-status');
  if (statusPanel && location.protocol !== 'file:') {
    statusPanel.parentElement.addEventListener('toggle', async function () {
      if (!this.open) return;
      statusPanel.textContent = 'Checking installation…';
      try {
        const response = await fetch('/api/lifecycle/status', { cache: 'no-store' });
        const data = await response.json();
        statusPanel.textContent = data.partners
          ? 'Core v' + data.core_major + ' · TIP ' + data.partners.tip + ' · TMP ' + data.partners.tmp
          : 'Core status unavailable. Check the server Python environment.';
      } catch {
        statusPanel.textContent = 'Status unavailable. Run partner doctor locally.';
      }
    });
  }

  global.TmpUI = {
    esc: esc,
    cleanUserPrompt: cleanUserPrompt,
    apiFetch: apiFetch,
    toast: toast,
    topicStyle: topicStyle,
    renderRichText: renderRichText,
    initShell: initShell,
    initProgressiveSearch: initProgressiveSearch,
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initShell);
  } else {
    initShell();
  }
})(window);
