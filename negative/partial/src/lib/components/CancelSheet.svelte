<script>
  import { invalidateAll } from '$app/navigation';
  import Sheet from './Sheet.svelte';

  let { reservation, onclose } = $props();
  let busy = $state(false);
  let error = $state(null);

  async function submit() {
    if (busy) return;
    busy = true;
    error = null;
    try {
      const res = await fetch(`/api/reservations/${reservation.id}/cancel`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ expected_version: reservation.version })
      });
      let body = null;
      try {
        body = await res.json();
      } catch {
        /* ignore */
      }
      if (!res.ok) {
        error = body?.error ?? { code: 'ERROR', message: '取消失败，请重试' };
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

<Sheet title={`取消预订 #${reservation.id}`} testid="cancel-sheet" {onclose}>
  <div class="sheet-note">
    取消后该时段会立即释放给其他居民，且不可恢复。确认取消 <strong>{reservation.tool_name}</strong>（{reservation.start_date} → {reservation.end_date}）吗？
  </div>
  {#if error}
    <p class="alert alert-error" role="alert" data-testid="cancel-error" data-code={error.code}>{error.message}（{error.code}）</p>
  {/if}
  <div class="sheet-actions">
    <button type="button" class="btn btn-ghost" onclick={() => onclose?.()} data-testid="dismiss-cancel">保留预订</button>
    <button type="button" class="btn btn-primary" disabled={busy} onclick={submit} data-testid="confirm-cancel">{busy ? '提交中…' : '确认取消'}</button>
  </div>
</Sheet>
