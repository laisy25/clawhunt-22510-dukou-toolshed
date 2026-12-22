<script>
  import { invalidateAll } from '$app/navigation';
  import Sheet from './Sheet.svelte';
  import { yuan } from '$lib/labels.js';

  let { reservation, onclose } = $props();

  function nextDay(dateStr) {
    const dt = new Date(`${dateStr}T00:00:00Z`);
    dt.setUTCDate(dt.getUTCDate() + 1);
    return dt.toISOString().slice(0, 10);
  }
  function maxEnd(startStr) {
    const dt = new Date(`${startStr}T00:00:00Z`);
    dt.setUTCDate(dt.getUTCDate() + 14);
    return dt.toISOString().slice(0, 10);
  }

  let newEnd = $state(nextDay(reservation.end_date));
  let busy = $state(false);
  let error = $state(null);
  const maxDate = $derived(maxEnd(reservation.start_date));

  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    busy = true;
    error = null;
    try {
      const res = await fetch(`/api/reservations/${reservation.id}/extend`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ new_end_date: newEnd, expected_version: reservation.version })
      });
      let body = null;
      try {
        body = await res.json();
      } catch {
        /* ignore */
      }
      if (!res.ok) {
        error = body?.error ?? { code: 'ERROR', message: '续期失败，请重试' };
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

<Sheet title={`续期 · ${reservation.tool_name}`} testid="extend-sheet" {onclose}>
  <div class="sheet-note" data-testid="extend-summary">
    当前 {reservation.start_date} → {reservation.end_date}（日租金 ¥{yuan(reservation.daily_fee_cents)}）。
    续期后须不晚于 {maxDate}（单次最长 14 天）；若新时段已被占用会提示冲突。
  </div>
  <form class="sheet-form" onsubmit={submit}>
    <label class="field">
      <span>新的归还日</span>
      <input type="date" data-testid="new-end-date" bind:value={newEnd} min={nextDay(reservation.end_date)} max={maxDate} />
    </label>
    {#if error}
      <p class="alert alert-error" role="alert" data-testid="extend-error" data-code={error.code}>{error.message}（{error.code}）</p>
    {/if}
    <div class="sheet-actions">
      <button type="button" class="btn btn-ghost" onclick={() => onclose?.()} data-testid="dismiss-extend">不续了</button>
      <button type="submit" class="btn btn-primary" disabled={busy} data-testid="confirm-extend">{busy ? '提交中…' : '确认续期'}</button>
    </div>
  </form>
</Sheet>
