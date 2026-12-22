<script>
  import { invalidateAll } from '$app/navigation';
  import Sheet from './Sheet.svelte';
  import { categoryLabel, yuan } from '$lib/labels.js';

  let { tool, start, end, onclose } = $props();

  let name = $state('');
  let phone = $state('');
  let busy = $state(false);
  let error = $state(null);
  let success = $state(null);
  let idemKey = '';

  const days = $derived.by(() => {
    const a = Date.parse(`${start}T00:00:00Z`);
    const b = Date.parse(`${end}T00:00:00Z`);
    return Math.max(1, Math.round((b - a) / 86400000));
  });
  const rentFee = $derived(tool.daily_fee_cents * days);
  const total = $derived(rentFee + tool.deposit_cents);

  function newKey() {
    try {
      if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID();
    } catch {
      /* ignore */
    }
    return `k-${Date.now()}-${Math.random().toString(36).slice(2)}`;
  }

  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    busy = true;
    error = null;
    try {
      if (!idemKey) idemKey = newKey();
      const res = await fetch('/api/reservations', {
        method: 'POST',
        headers: { 'content-type': 'application/json', 'idempotency-key': idemKey },
        body: JSON.stringify({
          tool_id: tool.id,
          start_date: start,
          end_date: end,
          borrower_name: name,
          borrower_phone: phone
        })
      });
      let body = null;
      try {
        body = await res.json();
      } catch {
        /* ignore */
      }
      if (!res.ok) {
        error = body?.error ?? { code: 'ERROR', message: '提交失败，请重试' };
        return;
      }
      success = body.reservation;
      await invalidateAll();
    } catch {
      error = { code: 'NETWORK', message: '网络异常，请重试' };
    } finally {
      busy = false;
    }
  }
</script>

<Sheet title="确认借用" testid="reserve-sheet" {onclose}>
  {#if success}
    <div class="success-box" data-testid="reserve-success" data-reservation-id={success.id}>
      <p class="strong">预订成功 #{success.id}</p>
      <p class="muted">凭取件码到柜台取件（{success.start_date} → {success.end_date}）</p>
      <strong class="code" data-testid="success-pickup-code">{success.pickup_code}</strong>
      <p class="sheet-note">取件码也会出现在「我的租借」，可随时续期或取消。</p>
      <a class="btn btn-primary btn-block" href={`/mine?phone=${encodeURIComponent(success.borrower_phone)}`} data-testid="go-mine">查看我的租借</a>
      <button type="button" class="btn btn-ghost btn-block" data-testid="close-success" onclick={() => onclose?.()}>继续挑选</button>
    </div>
  {:else}
    <div class="sheet-note" data-testid="reserve-summary">
      <strong>{tool.name}</strong> · {categoryLabel(tool.category)} · 单元可用 {tool.available_units}/{tool.total_units}<br />
      借用 {start} → {end}（{days} 天）<br />
      租金 ¥{yuan(rentFee)} + 押金 ¥{yuan(tool.deposit_cents)} = <strong>合计 ¥{yuan(total)}</strong>
    </div>
    <form class="sheet-form" onsubmit={submit}>
      <label class="field">
        <span>取件人姓名</span>
        <input data-testid="borrower-name" bind:value={name} autocomplete="name" placeholder="1–20 个字符" />
      </label>
      <label class="field">
        <span>手机号</span>
        <input data-testid="borrower-phone" bind:value={phone} inputmode="numeric" autocomplete="tel" placeholder="11 位手机号" />
      </label>
      {#if error}
        <p class="alert alert-error" role="alert" data-testid="sheet-error" data-code={error.code}>{error.message}（{error.code}）</p>
      {/if}
      <div class="sheet-actions">
        <button type="button" class="btn btn-ghost" onclick={() => onclose?.()} data-testid="dismiss-reserve">再想想</button>
        <button type="submit" class="btn btn-primary" disabled={busy} data-testid="confirm-reserve">{busy ? '提交中…' : `确认借用 · 合计 ¥${yuan(total)}`}</button>
      </div>
    </form>
  {/if}
</Sheet>
