"""Extract a compact, visible view of the current page for the planner."""


async def observe(page):
    """Return URL, title, and visible interactive elements without returning page HTML."""
    return await page.evaluate("""() => {
      const selector = 'a,button,input,select,textarea,[role="button"],[role="link"],[role="checkbox"],[role="radio"],[role="tab"],[role="menuitem"]';
      const elements = Array.from(document.querySelectorAll(selector)).filter(el => {
        const s = getComputedStyle(el), r = el.getBoundingClientRect();
        return s.visibility !== 'hidden' && s.display !== 'none' && r.width > 0 && r.height > 0;
      });
      return {url: location.href, title: document.title, elements: elements.map((el, index) => ({
        index, tag: el.tagName.toLowerCase(), text: ['input','textarea','select'].includes(el.tagName.toLowerCase()) ? '' : (el.innerText || el.textContent || '').trim().slice(0, 160),
        aria_label: el.getAttribute('aria-label'), name: el.getAttribute('name'), id: el.id || null,
        placeholder: el.getAttribute('placeholder'),
        accessible_name: el.getAttribute('aria-label') || (el.labels ? Array.from(el.labels).map(x => x.innerText.trim()).join(' ') : null),
        testid: el.getAttribute('data-testid'), role: el.getAttribute('role') || (() => {
          const tag = el.tagName.toLowerCase(), type = (el.getAttribute('type') || '').toLowerCase();
          if (tag === 'button' || ['submit','button','reset','file'].includes(type)) return 'button';
          if (tag === 'a') return 'link';
          if (tag === 'select') return 'combobox';
          if (tag === 'textarea' || (tag === 'input' && ['text','email','password','search','url','tel',''].includes(type))) return 'textbox';
          if (type === 'checkbox') return 'checkbox';
          if (type === 'radio') return 'radio';
          return null;
        })()
      }))};
    }""")
