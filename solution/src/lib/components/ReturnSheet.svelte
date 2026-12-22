<script>
  import { invalidateAll } from '$app/navigation';
  import Sheet from './Sheet.svelte';
  import { yuan } from '$lib/labels.js';

  let { reservation, onclose, onSettled } = $props();

  let condition = $state('good');
  let damage = $state('');
  let busy = $state(false);
  let error = $state(null);

  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    busy = true;
    error = null;
    try {
      const payload = { condition, expected_version: reservation.version };
      if (condition === 'damaged') payload.damage_fee_cents = Math.round(Number(damage) * 100);
      const res = await fetch(`/api/reservations/${reservation.id}/return`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(payload)
      });
      let body = null;
      try {
        body = await res.json();
      } catch {
        /* ignore */
      }
      if (!res.ok) {
        error = body?.error ?? { code: 'ERROR', message: '归还失败，请重试' };
        return;
      }
      await invalidateAll();
      onSettled?.(body.settlement, reservation);
      onclose?.();
    } catch {
      error = { code: 'NETWORK', message: '网络异常，请重试' };
    } finally {
      busy = false;
    }
  }
</script>

<Sheet title={`归还验收 · #${reservation.id}`} testid="return-sheet" {onclose}>
  <div class="sheet-note">
    <strong>{reservation.tool_name}</strong> · {reservation.borrower_name} · 应还 {reservation.end_date} · 押金 ¥{yuan(reservation.deposit_cents)}<br />
    逾期费 = 逾期天数 × 日租金 × 2，与损坏费一并从押金扣除；不足部分记为补缴。
  </div>
  <form class="sheet-form" onsubmit={submit}>
    <label class="field">
      <span>归还状态</span>
      <select data-testid="return-condition" bind:value={condition}>
        <option value="good">完好无损</option>
        <option value="damaged">有损坏</option>
      </select>
    </label>
    <label class="field">
      <span>损坏费（元，仅“有损坏”时填写）</span>
      <input type="number" data-testid="damage-fee-input" bind:value={damage} min="1" step="0.01" placeholder="例如 35" disabled={condition !== 'damaged'} />
    </label>
    {#if error}
      <p class="alert alert-error" role="alert" data-testid="return-error" data-code={error.code}>{error.message}（{error.code}）</p>
    {/if}
    <div class="sheet-actions">
      <button type="button" class="btn btn-ghost" onclick={() => onclose?.()} data-testid="dismiss-return">取消</button>
      <button type="submit" class="btn btn-primary" disabled={busy} data-testid="confirm-return">{busy ? '结算中…' : '确认归还并结算'}</button>
    </div>
  </form>
</Sheet>
