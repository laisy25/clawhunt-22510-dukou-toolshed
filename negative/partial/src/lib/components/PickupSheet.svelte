<script>
  import { invalidateAll } from '$app/navigation';
  import Sheet from './Sheet.svelte';

  let { reservation, onclose } = $props();

  let code = $state('');
  let busy = $state(false);
  let error = $state(null);

  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    busy = true;
    error = null;
    try {
      const res = await fetch(`/api/reservations/${reservation.id}/pickup`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ pickup_code: code.trim(), expected_version: reservation.version })
      });
      let body = null;
      try {
        body = await res.json();
      } catch {
        /* ignore */
      }
      if (!res.ok) {
        error = body?.error ?? { code: 'ERROR', message: '取件失败，请重试' };
        return;
      }
      await invalidateAll();
      onclose?.();
    } catch {
      error = { code: 'NETWORK', message: '网络异常，请重试' };
    } finally {
      busy = false;
    }
  }
</script>

<Sheet title={`取件核验 · #${reservation.id}`} testid="pickup-sheet" {onclose}>
  <div class="sheet-note">
    <strong>{reservation.tool_name}</strong> · {reservation.borrower_name} · {reservation.borrower_phone}<br />
    借用 {reservation.start_date} → {reservation.end_date}。请向居民索取 6 位取件码后核验交付。
  </div>
  <form class="sheet-form" onsubmit={submit}>
    <label class="field">
      <span>取件码</span>
      <input data-testid="pickup-code-input" bind:value={code} inputmode="numeric" autocomplete="off" maxlength="6" placeholder="6 位数字" />
    </label>
    {#if error}
      <p class="alert alert-error" role="alert" data-testid="pickup-error" data-code={error.code}>{error.message}（{error.code}）</p>
    {/if}
    <div class="sheet-actions">
      <button type="button" class="btn btn-ghost" onclick={() => onclose?.()} data-testid="dismiss-pickup">取消</button>
      <button type="submit" class="btn btn-primary" disabled={busy} data-testid="confirm-pickup">{busy ? '核验中…' : '确认交付'}</button>
    </div>
  </form>
</Sheet>
