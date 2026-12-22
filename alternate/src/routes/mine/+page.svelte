<script>
  import { invalidateAll } from '$app/navigation';
  import Dialog from '$lib/components/Dialog.svelte';
  import { stageName, money } from '$lib/format.js';

  let { data } = $props();

  let extra = $state([]);
  let nextCursor = $state(data.nextCursor);
  let hasMore = $state(data.hasMore);
  let loadingMore = $state(false);
  let loadError = $state(null);

  let extendTarget = $state(null);
  let newEnd = $state('');
  let extendError = $state(null);
  let extendBusy = $state(false);
  let cancelTarget = $state(null);
  let cancelError = $state(null);
  let cancelBusy = $state(false);

  $effect(() => {
    data.phone;
    data.valid;
    data.reservations;
    data.nextCursor;
    data.hasMore;
    extra = [];
    nextCursor = data.nextCursor;
    hasMore = data.hasMore;
    loadError = null;
  });

  const cards = $derived([...data.reservations, ...extra]);

  function nextDay(day) {
    const d = new Date(`${day}T00:00:00Z`);
    d.setUTCDate(d.getUTCDate() + 1);
    return d.toISOString().slice(0, 10);
  }

  function openExtend(item) {
    extendTarget = item;
    newEnd = nextDay(item.end_date);
    extendError = null;
  }

  async function doExtend(event) {
    event.preventDefault();
    if (extendBusy || !extendTarget) return;
    extendBusy = true;
    extendError = null;
    try {
      const res = await fetch(`/api/reservations/${extendTarget.id}/extend`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ new_end_date: newEnd, expected_version: extendTarget.version })
      });
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        extendError = body?.error ?? { code: 'ERROR', message: '续期失败，请重试' };
        return;
      }
      await invalidateAll();
      extendTarget = null;
    } catch {
      extendError = { code: 'NETWORK', message: '网络异常，请重试' };
    } finally {
      extendBusy = false;
    }
  }

  async function doCancel() {
    if (cancelBusy || !cancelTarget) return;
    cancelBusy = true;
    cancelError = null;
    try {
      const res = await fetch(`/api/reservations/${cancelTarget.id}/cancel`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ expected_version: cancelTarget.version })
      });
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        cancelError = body?.error ?? { code: 'ERROR', message: '取消失败，请重试' };
        return;
      }
      await invalidateAll();
      cancelTarget = null;
    } catch {
      cancelError = { code: 'NETWORK', message: '网络异常，请重试' };
    } finally {
      cancelBusy = false;
    }
  }

  async function loadMore() {
    if (loadingMore || !nextCursor) return;
    loadingMore = true;
    loadError = null;
    try {
      const res = await fetch(`/api/reservations?phone=${encodeURIComponent(data.phone)}&limit=10&cursor=${nextCursor}`);
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        loadError = body?.error ?? { code: 'ERROR', message: '加载失败，请重试' };
        return;
      }
      extra = [...extra, ...body.reservations];
      nextCursor = body.next_cursor;
      hasMore = body.has_more;
    } catch {
      loadError = { code: 'NETWORK', message: '网络异常，请重试' };
    } finally {
      loadingMore = false;
    }
  }
</script>

<section class="head">
  <div>
    <h1>我的租借</h1>
    <p class="sub">用手机号查看预订、取件码与结算；同一手机号可在手机、平板、桌面之间切换。</p>
  </div>
</section>

<form class="phone-form" method="GET" action="/mine" data-testid="phone-form">
  <label class="field">
    <span>手机号</span>
    <input name="phone" value={data.phone} inputmode="numeric" autocomplete="tel" placeholder="11 位手机号" data-testid="phone-input" />
  </label>
  <button type="submit" class="btn go" data-testid="load-mine">查看我的租借</button>
</form>

{#if !data.valid}
  <div class="card empty" data-testid="phone-hint">
    <p>输入 11 位手机号，查看以该号码提交的预订。</p>
    <p class="muted">还没借过？<a href="/borrow">去挑选一件工具</a></p>
  </div>
{:else if cards.length === 0}
  <div class="card empty" data-testid="empty-state">
    <p>该手机号还没有租借记录。</p>
    <p class="muted"><a href="/borrow">去挑选一件工具</a></p>
  </div>
{:else}
  <div class="orders" data-testid="reservation-list">
    {#each cards as item (item.id)}
      <article class="card order-card" data-testid="reservation-card" data-reservation-id={item.id} data-status={item.status} data-start-date={item.start_date} data-end-date={item.end_date}>
        <div class="order-top">
          <div>
            <h2>{item.tool_name}</h2>
            <p class="muted">#{item.id} · {item.start_date} → {item.end_date} · 单元 {item.unit_code}</p>
          </div>
          <span class={`pill ${item.status}`} data-testid="status-badge">{stageName(item.status)}</span>
        </div>
        {#if item.status === 'reserved' || item.status === 'picked_up'}
          <div class="codebox">
            <span class="muted">取件码</span>
            <strong class="code" data-testid="pickup-code">{item.pickup_code}</strong>
          </div>
        {/if}
        <p class="muted">
          租金 ¥{money(item.rent_fee_cents)} · 押金 ¥{money(item.deposit_cents)}
          {#if item.status === 'returned'}
            · 逾期费 ¥{money(item.late_fee_cents)} · 损坏费 ¥{money(item.damage_fee_cents)} · 应退 ¥{money(item.refund_cents)}{#if item.balance_due_cents > 0} · 补缴 ¥{money(item.balance_due_cents)}{/if}
          {/if}
          {#if item.status === 'cancelled'}· 已取消，未产生费用{/if}
          {#if item.picked_up_on}· 取件 {item.picked_up_on}{/if}
          {#if item.returned_on}· 归还 {item.returned_on}{/if}
        </p>
        {#if item.status === 'reserved' || item.status === 'picked_up'}
          <div class="row-btns">
            <button type="button" class="btn line" data-testid={`extend-${item.id}`} onclick={() => openExtend(item)}>续期</button>
            {#if item.status === 'reserved'}
              <button type="button" class="btn line danger" data-testid={`cancel-${item.id}`} onclick={() => { cancelTarget = item; cancelError = null; }}>取消预订</button>
            {/if}
          </div>
        {/if}
      </article>
    {/each}
  </div>

  {#if loadError}
    <p class="alert bad" role="alert" data-testid="error-banner" data-code={loadError.code} style="margin-top: 12px">{loadError.message}（{loadError.code}）</p>
  {/if}
  {#if hasMore}
    <button type="button" class="btn line full" data-testid="load-more" disabled={loadingMore} onclick={loadMore} style="margin-top: 12px">{loadingMore ? '加载中…' : '加载更多'}</button>
  {/if}
{/if}

<Dialog opened={!!extendTarget} title={extendTarget ? `续期 · ${extendTarget.tool_name}` : '续期'} testid="extend-sheet" onclose={() => (extendTarget = null)}>
  {#if extendTarget}
    <div class="note">
      当前 {extendTarget.start_date} → {extendTarget.end_date}（日租金 ¥{money(extendTarget.daily_fee_cents)}）。单次最长 14 天；若新时段已被占用会提示冲突。
    </div>
    <form class="dlg-form" onsubmit={doExtend}>
      <label class="field">
        <span>新的归还日</span>
        <input type="date" data-testid="new-end-date" bind:value={newEnd} />
      </label>
      {#if extendError}
        <p class="alert bad" role="alert" data-testid="extend-error" data-code={extendError.code}>{extendError.message}（{extendError.code}）</p>
      {/if}
      <div class="dlg-actions">
        <button type="button" class="btn line" onclick={() => (extendTarget = null)}>不续了</button>
        <button type="submit" class="btn go" disabled={extendBusy} data-testid="confirm-extend">{extendBusy ? '提交中…' : '确认续期'}</button>
      </div>
    </form>
  {/if}
</Dialog>

<Dialog opened={!!cancelTarget} title={cancelTarget ? `取消预订 #${cancelTarget.id}` : '取消预订'} testid="cancel-sheet" onclose={() => (cancelTarget = null)}>
  {#if cancelTarget}
    <div class="note">取消后该时段会立即释放给其他居民，且不可恢复。确认取消 <strong>{cancelTarget.tool_name}</strong>（{cancelTarget.start_date} → {cancelTarget.end_date}）吗？</div>
    {#if cancelError}
      <p class="alert bad" role="alert" data-testid="cancel-error" data-code={cancelError.code}>{cancelError.message}（{cancelError.code}）</p>
    {/if}
    <div class="dlg-actions">
      <button type="button" class="btn line" onclick={() => (cancelTarget = null)}>保留预订</button>
      <button type="button" class="btn go" disabled={cancelBusy} onclick={doCancel} data-testid="confirm-cancel">{cancelBusy ? '提交中…' : '确认取消'}</button>
    </div>
  {/if}
</Dialog>
