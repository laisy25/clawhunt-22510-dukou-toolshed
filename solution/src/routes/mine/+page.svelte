<script>
  import ExtendSheet from '$lib/components/ExtendSheet.svelte';
  import CancelSheet from '$lib/components/CancelSheet.svelte';
  import { statusLabel, yuan } from '$lib/labels.js';

  let { data } = $props();

  let extra = $state([]);
  let nextCursor = $state(data.nextCursor);
  let hasMore = $state(data.hasMore);
  let loadingMore = $state(false);
  let loadError = $state(null);
  let extendTarget = $state(null);
  let cancelTarget = $state(null);

  // 服务端数据变化（换手机号 / invalidateAll）时重置追加页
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

  async function loadMore() {
    if (loadingMore || !nextCursor) return;
    loadingMore = true;
    loadError = null;
    try {
      const res = await fetch(`/api/reservations?phone=${encodeURIComponent(data.phone)}&limit=10&cursor=${nextCursor}`);
      let body = null;
      try {
        body = await res.json();
      } catch {
        /* ignore */
      }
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

<section class="page-head">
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
  <button type="submit" class="btn btn-primary" data-testid="load-mine">查看我的租借</button>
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
  <div class="reservation-list" data-testid="reservation-list">
    {#each cards as item (item.id)}
      <article
        class="card reservation-card"
        data-testid="reservation-card"
        data-reservation-id={item.id}
        data-status={item.status}
        data-start-date={item.start_date}
        data-end-date={item.end_date}
        data-version={item.version}
      >
        <div class="reservation-head">
          <div>
            <h2>{item.tool_name}</h2>
            <p class="muted">#{item.id} · {item.start_date} → {item.end_date} · 单元 {item.unit_code}</p>
          </div>
          <span class={`badge badge-${item.status}`} data-testid="status-badge">{statusLabel(item.status)}</span>
        </div>

        {#if item.status === 'reserved' || item.status === 'picked_up'}
          <div class="code-box">
            <span class="muted">取件码</span>
            <strong class="code" data-testid="pickup-code">{item.pickup_code}</strong>
          </div>
        {/if}

        <p class="fee-row muted">
          租金 ¥{yuan(item.rent_fee_cents)} · 押金 ¥{yuan(item.deposit_cents)}
          {#if item.status === 'returned'}
            · 逾期费 ¥{yuan(item.late_fee_cents)} · 损坏费 ¥{yuan(item.damage_fee_cents)} · 应退 ¥{yuan(item.refund_cents)}{#if item.balance_due_cents > 0} · 补缴 ¥{yuan(item.balance_due_cents)}{/if}
          {/if}
          {#if item.status === 'cancelled'}· 已取消，未产生费用{/if}
          {#if item.picked_up_on}· 取件 {item.picked_up_on}{/if}
          {#if item.returned_on}· 归还 {item.returned_on}{/if}
        </p>

        {#if item.status === 'reserved' || item.status === 'picked_up'}
          <div class="actions-row">
            <button type="button" class="btn btn-ghost" data-testid={`extend-${item.id}`} onclick={() => (extendTarget = item)}>续期</button>
            {#if item.status === 'reserved'}
              <button type="button" class="btn btn-ghost btn-danger" data-testid={`cancel-${item.id}`} onclick={() => (cancelTarget = item)}>取消预订</button>
            {/if}
          </div>
        {/if}
      </article>
    {/each}
  </div>

  {#if loadError}
    <p class="alert alert-error" role="alert" data-testid="error-banner" data-code={loadError.code} style="margin-top: 12px">{loadError.message}（{loadError.code}）</p>
  {/if}

  {#if hasMore}
    <button type="button" class="btn btn-ghost btn-block" data-testid="load-more" disabled={loadingMore} onclick={loadMore} style="margin-top: 12px">
      {loadingMore ? '加载中…' : '加载更多'}
    </button>
  {/if}
{/if}

{#if extendTarget}
  <ExtendSheet reservation={extendTarget} onclose={() => (extendTarget = null)} />
{/if}
{#if cancelTarget}
  <CancelSheet reservation={cancelTarget} onclose={() => (cancelTarget = null)} />
{/if}
