<script>
  import { onMount } from 'svelte';

  let { title, testid = 'sheet', onclose, children } = $props();

  /** @type {HTMLElement | null} */
  let panel = $state(null);

  onMount(() => {
    const previous = document.activeElement;
    const focusables = () => {
      if (!panel) return [];
      return Array.from(
        panel.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')
      ).filter((el) => !el.disabled && el.getClientRects().length > 0);
    };
    const first = focusables()[0];
    (first ?? panel)?.focus();

    const onKey = (event) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        onclose?.();
        return;
      }
      if (event.key !== 'Tab' || !panel) return;
      const items = focusables();
      if (!items.length) {
        event.preventDefault();
        panel.focus();
        return;
      }
      const idx = items.indexOf(document.activeElement);
      if (event.shiftKey) {
        if (idx <= 0) {
          event.preventDefault();
          items[items.length - 1].focus();
        }
      } else if (idx === -1 || idx === items.length - 1) {
        event.preventDefault();
        items[0].focus();
      }
    };
    document.addEventListener('keydown', onKey, true);
    return () => {
      document.removeEventListener('keydown', onKey, true);
      if (previous && previous.isConnected && typeof previous.focus === 'function') {
        previous.focus();
      }
    };
  });
</script>

<div
  class="sheet-backdrop"
  role="presentation"
  onclick={(event) => {
    if (event.target === event.currentTarget) onclose?.();
  }}
>
  <section
    class="sheet"
    role="dialog"
    aria-modal="true"
    aria-label={title}
    tabindex="-1"
    data-testid={testid}
    bind:this={panel}
  >
    <header class="sheet-head">
      <h2>{title}</h2>
      <button type="button" class="icon-btn" aria-label="关闭" data-testid="close-sheet" onclick={() => onclose?.()}>×</button>
    </header>
    <div class="sheet-body">
      {@render children?.()}
    </div>
  </section>
</div>
