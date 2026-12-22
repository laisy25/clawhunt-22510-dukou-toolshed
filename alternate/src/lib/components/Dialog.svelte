<script>
  // 替代实现：原生 <dialog> + showModal()（焦点陷阱/焦返回/Esc 由浏览器与 onclose 语义处理）
  let { opened = false, title = '', testid = 'sheet', onclose, children } = $props();
  /** @type {HTMLDialogElement | null} */
  let dlg = $state(null);

  $effect(() => {
    if (!dlg) return;
    if (opened && !dlg.open) {
      try {
        dlg.showModal();
      } catch {
        /* ignore */
      }
    } else if (!opened && dlg.open) {
      try {
        dlg.close();
      } catch {
        /* ignore */
      }
    }
  });

  function handleClose() {
    if (opened) onclose?.();
  }

  // 原生 dialog 在无头 Chromium 中 Tab 仍可能把焦点移出文档；补一层显式循环（仍由原生 showModal 提供 inert/前景层）。
  function trapTab(event) {
    if (event.key !== 'Tab' || !dlg) return;
    const items = Array.from(dlg.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')).filter(
      (el) => !el.disabled && el.getClientRects().length > 0
    );
    if (!items.length) return;
    const first = items[0];
    const last = items[items.length - 1];
    const active = document.activeElement;
    if (event.shiftKey) {
      if (active === first || !dlg.contains(active)) {
        event.preventDefault();
        last.focus();
      }
    } else if (active === last || !dlg.contains(active)) {
      event.preventDefault();
      first.focus();
    }
  }
</script>

<dialog
  bind:this={dlg}
  class="alt-dialog"
  role="dialog"
  aria-modal="true"
  aria-label={title}
  data-testid={testid}
  onkeydown={trapTab}
  onclose={handleClose}
  oncancel={(event) => {
    event.preventDefault();
    onclose?.();
  }}
  onclick={(event) => {
    if (event.target === event.currentTarget) onclose?.();
  }}
>
  <header class="dlg-head">
    <h2>{title}</h2>
    <button type="button" class="dlg-x" aria-label="关闭" data-testid="close-sheet" onclick={() => onclose?.()}>×</button>
  </header>
  <div class="dlg-body">
    {@render children?.()}
  </div>
</dialog>
