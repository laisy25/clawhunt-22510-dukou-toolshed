<script>
  import { invalidateAll } from '$app/navigation';
  import PickupSheet from '$lib/components/PickupSheet.svelte';
  import ReturnSheet from '$lib/components/ReturnSheet.svelte';
  import { categoryLabel, yuan } from '$lib/labels.js';

  let { data } = $props();

  let pickupTarget = $state(null);
  let returnTarget = $state(null);
  let settlement = $state(null);

  let unitError = $state(null);
  let deskError = $state(null);
  let busy = $state(false);

  let manualTool = $state(String(data.tools.find((t) => t.id === 7)?.id ?? data.tools[0]?.id ?? ''));
  let manualName = $state('');
  let manualPhone = $state('');
  let manualStart = $state(data.suggestedStart);
  let manualEnd = $state(data.suggestedEnd);
  let manualBusy = $state(false);
  let manualResult = $state(null);

  const toolName = (id) => data.tools.find((t) => t.id === id)?.name ?? `#${id}`;

  async function toggleUnit(unit) {
    if (busy) return;
    busy = true;
    unitError = null;
    try {
      const res = await fetch(`/api/units/${unit.id}/maintenance`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ maintenance: unit.status === 'available' })
      });
      let body = null;
      try {
        body = await res.json();
      } catch {
        /* ignore */
      }
      if (!res.ok) {
        unitError = body?.error ?? { code: 'ERROR', message: '操作失败，请重试' };
        return;
      }
      await invalidateAll();
    } catch {
      unitError = { code: 'NETWORK', message: '网络异常，请重试' };
    } finally {
      busy = false;
    }
  }

  async function legacyReturn(id) {
    if (busy) return;
    busy = true;
    deskError = null;
    try {
      const res = await fetch(`/api/rentals/${id}/return`, { method: 'POST' });
      let body = null;
      try {
        body = await res.json();
      } catch {
        /* ignore */
      }
      if (!res.ok) {
        deskError = body?.error ?? { code: 'ERROR', message: '归还失败，请重试' };
        return;
      }
      await invalidateAll();
    } catch {
      deskError = { code: 'NETWORK', message: '网络异常，请重试' };
    } finally {
      busy = false;
    }
  }

  async function submitManual(event) {
    event.preventDefault();
    if (manualBusy) return;
    manualBusy = true;
    manualResult = null;
    try {
      const res = await fetch('/api/rentals', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({
          tool_id: Number(manualTool),
          borrower_name: manualName,
          borrower_phone: manualPhone,
          start_date: manualStart,
          end_date: manualEnd
        })
      });
      let body = null;
      try {
        body = await res.json();
      } catch {
        /* ignore */
      }
      if (!res.ok) {
        manualResult = { ok: false, code: body?.error?.code ?? 'ERROR', message: body?.error?.message ?? '登记失败' };
        return;
      }
      manualResult = { ok: true, code: 'OK', message: `已登记租出 #${body.rental.id}（${toolName(body.rental.tool_id)}）` };
      manualName = '';
      manualPhone = '';
      await invalidateAll();
    } catch {
      manualResult = { ok: false, code: 'NETWORK', message: '网络异常，请重试' };
    } finally {
      manualBusy = false;
    }
  }

  function onSettled(stl, reservation) {
    settlement = { ...stl, reservation_id: reservation.id, tool_name: reservation.tool_name };
  }
</script>

<div data-testid="desk-console">
<section class="page-head">
  <div>
    <h1>柜台工作台</h1>
    <p class="sub">业务日期 {data.date} · 取件凭居民端 6 位取件码核验；柜台队列不展示取件码。</p>
  </div>
  <span class="badge badge-picked_up">店员 / 运营</span>
</section>

{#if settlement}
  <div
    class="alert alert-ok"
    role="status"
    data-testid="settlement-banner"
    data-reservation-id={settlement.reservation_id}
    data-returned-on={settlement.returned_on}
    data-late-days={settlement.late_days}
    data-late-fee-cents={settlement.late_fee_cents}
    data-damage-fee-cents={settlement.damage_fee_cents}
    data-deposit-cents={settlement.deposit_cents}
    data-refund-cents={settlement.refund_cents}
    data-balance-due-cents={settlement.balance_due_cents}
    style="margin-bottom: 12px"
  >
    已归还 #{settlement.reservation_id} · {settlement.tool_name}：逾期 {settlement.late_days} 天，逾期费 ¥{yuan(settlement.late_fee_cents)}，损坏费 ¥{yuan(settlement.damage_fee_cents)}；押金 ¥{yuan(settlement.deposit_cents)}，应退 ¥{yuan(settlement.refund_cents)}{#if settlement.balance_due_cents > 0}，补缴 ¥{yuan(settlement.balance_due_cents)}{/if}。
  </div>
{/if}

{#if deskError}
  <p class="alert alert-error" role="alert" data-testid="desk-error" data-code={deskError.code} style="margin-bottom: 12px">{deskError.message}（{deskError.code}）</p>
{/if}

<section class="desk-section">
  <div class="section-title">
    <h2>今日取还</h2>
    <span class="muted">待取件 {data.queue.pickups.length} · 待归还 {data.queue.returns.length} · 数据日期 {data.date}</span>
  </div>
  <div class="desk-grid" data-testid="queue-panel">
    <div class="card">
      <h3>待取件 <span class="muted" data-testid="pickup-count">{data.queue.pickups.length}</span></h3>
      {#if data.queue.pickups.length === 0}
        <p class="muted" data-testid="pickups-empty" style="margin-top: 8px">今日没有待取件的预订。</p>
      {:else}
        <div class="queue-list">
          {#each data.queue.pickups as item (item.id)}
            <article class="queue-row" data-testid="pickup-row" data-reservation-id={item.id}>
              <div class="queue-main">
                <p class="strong">#{item.id} · {item.tool_name}</p>
                <p class="muted">{item.borrower_name} · {item.borrower_phone} · 借用 {item.start_date} → {item.end_date}</p>
              </div>
              <button type="button" class="btn btn-primary" data-testid={`pickup-${item.id}`} onclick={() => (pickupTarget = item)}>取件核验</button>
            </article>
          {/each}
        </div>
      {/if}
    </div>

    <div class="card">
      <h3>待归还 <span class="muted" data-testid="return-count">{data.queue.returns.length}</span></h3>
      {#if data.queue.returns.length === 0}
        <p class="muted" data-testid="returns-empty" style="margin-top: 8px">当前没有在借记录。</p>
      {:else}
        <div class="queue-list">
          {#each data.queue.returns as item (item.id)}
            <article class="queue-row" data-testid="return-row" data-reservation-id={item.id} data-overdue-days={item.overdue_days}>
              <div class="queue-main">
                <p class="strong">#{item.id} · {item.tool_name}</p>
                <p class="muted">
                  {item.borrower_name} · {item.borrower_phone} · 应还 {item.end_date}{#if item.overdue_days > 0} · <span class="overdue">已逾期 {item.overdue_days} 天</span>{/if}
                </p>
              </div>
              <button type="button" class="btn btn-primary" data-testid={`return-${item.id}`} onclick={() => (returnTarget = item)}>归还验收</button>
            </article>
          {/each}
        </div>
      {/if}
    </div>
  </div>
</section>

<section data-testid="tool-ledger" style="margin-top: 24px">
  <div class="section-title">
    <h2>工具与单元</h2>
    <span class="muted">{data.tools.length} 件工具 · {data.units.length} 个单元 · 维护中的单元不计入可借</span>
  </div>
  <div class="ledger">
    {#each data.tools as tool (tool.id)}
      {@const units = data.units.filter((unit) => unit.tool_id === tool.id)}
      <article class="ledger-tool" data-testid={`ledger-tool-${tool.id}`} data-tool-id={tool.id}>
        <div class="ledger-head">
          <div>
            <p class="strong">{tool.name}</p>
            <p class="muted">#{tool.id} · {categoryLabel(tool.category)} · 日租金 ¥{yuan(tool.daily_fee_cents)} · 押金 ¥{yuan(tool.deposit_cents)}</p>
          </div>
          <span class="muted">{units.filter((unit) => unit.status === 'available').length}/{units.length} 单元可借</span>
        </div>
        <div class="units">
          {#each units as unit (unit.id)}
            <span class="unit-chip" data-testid="unit-chip" data-unit-id={unit.id} data-status={unit.status} data-tool-id={unit.tool_id}>
              <span class="mono">{unit.code}</span>
              <span class="unit-state">{unit.status === 'available' ? '可借' : '维护'}</span>
              <button type="button" class="unit-btn" data-testid={`toggle-unit-${unit.id}`} disabled={busy} onclick={() => toggleUnit(unit)}>
                {unit.status === 'available' ? '转维护' : '恢复可借'}
              </button>
            </span>
          {/each}
        </div>
      </article>
    {/each}
  </div>
  {#if unitError}
    <p class="alert alert-error" role="alert" data-testid="unit-error" data-code={unitError.code} style="margin-top: 10px">{unitError.message}（{unitError.code}）</p>
  {/if}
</section>

<section class="card" style="margin-top: 18px">
  <h2>柜台手工登记（v1 既有）</h2>
  <p class="muted" style="margin-top: 4px">现场租出即登记为使用中；如需取件码流程，请居民在「借用工具」自助预订。</p>
  <form class="manual-form" data-testid="manual-rental-form" onsubmit={submitManual}>
    <div class="form-grid">
      <label class="field">
        <span>工具</span>
        <select bind:value={manualTool} data-testid="manual-tool">
          {#each data.tools as tool (tool.id)}
            <option value={String(tool.id)}>#{tool.id} {tool.name}</option>
          {/each}
        </select>
      </label>
      <label class="field">
        <span>借用人</span>
        <input bind:value={manualName} placeholder="姓名" data-testid="manual-borrower-name" />
      </label>
      <label class="field">
        <span>手机号</span>
        <input bind:value={manualPhone} placeholder="11 位手机号" inputmode="numeric" data-testid="manual-borrower-phone" />
      </label>
      <label class="field">
        <span>起租日</span>
        <input type="date" bind:value={manualStart} data-testid="manual-start" />
      </label>
      <label class="field">
        <span>归还日</span>
        <input type="date" bind:value={manualEnd} data-testid="manual-end" />
      </label>
    </div>
    <button type="submit" class="btn btn-primary" disabled={manualBusy} data-testid="manual-submit">{manualBusy ? '登记中…' : '登记租出'}</button>
    {#if manualResult}
      <p class={`alert ${manualResult.ok ? 'alert-ok' : 'alert-error'}`} role={manualResult.ok ? 'status' : 'alert'} data-testid="manual-result" data-code={manualResult.code}>{manualResult.message}</p>
    {/if}
  </form>
</section>

<section class="card" style="margin-top: 18px">
  <div class="section-title" style="margin-top: 0">
    <h2>租借记录</h2>
    <span class="muted">{data.rentals.length} 条（v1 视图：已取出 / 已归还）</span>
  </div>
  <div class="rental-rows" data-testid="rental-list">
    {#each data.rentals as rental (rental.id)}
      <article class="queue-row" data-testid="rental-row" data-rental-id={rental.id} data-status={rental.status}>
        <div class="queue-main">
          <p class="strong">#{rental.id} · {toolName(rental.tool_id)}</p>
          <p class="muted">{rental.borrower_name} · {rental.borrower_phone} · {rental.start_date} → {rental.end_date}</p>
        </div>
        <div class="queue-side">
          <span class={`badge badge-${rental.status === 'out' ? 'picked_up' : 'returned'}`}>{rental.status === 'out' ? '租出中' : '已归还'}</span>
          {#if rental.status === 'out'}
            <button type="button" class="btn btn-ghost" disabled={busy} data-testid={`rental-return-${rental.id}`} onclick={() => legacyReturn(rental.id)}>登记归还</button>
          {/if}
        </div>
      </article>
    {/each}
  </div>
</section>

<section class="card" data-testid="stats-panel" style="margin-top: 18px">
  <div class="section-title" style="margin-top: 0">
    <h2>运营概览</h2>
    <span class="muted">结算区间 {data.stats.from} → {data.stats.to} · 当前口径 {data.stats.as_of}</span>
  </div>
  <div class="stats-grid">
    <div class="stat">
      <div class="label">区间归还笔数</div>
      <div class="value" data-testid="stat-returns-count" data-value={data.stats.returns.count}>{data.stats.returns.count}</div>
    </div>
    <div class="stat">
      <div class="label">租金收入</div>
      <div class="value" data-testid="stat-rent-fee" data-value={data.stats.returns.rent_fee_cents}>¥{yuan(data.stats.returns.rent_fee_cents)}</div>
    </div>
    <div class="stat">
      <div class="label">逾期费</div>
      <div class="value" data-testid="stat-late-fee" data-value={data.stats.returns.late_fee_cents}>¥{yuan(data.stats.returns.late_fee_cents)}</div>
    </div>
    <div class="stat">
      <div class="label">损坏费</div>
      <div class="value" data-testid="stat-damage-fee" data-value={data.stats.returns.damage_fee_cents}>¥{yuan(data.stats.returns.damage_fee_cents)}</div>
    </div>
    <div class="stat">
      <div class="label">已退押金</div>
      <div class="value" data-testid="stat-refund" data-value={data.stats.returns.refund_cents}>¥{yuan(data.stats.returns.refund_cents)}</div>
    </div>
    <div class="stat">
      <div class="label">押金不足补缴</div>
      <div class="value" data-testid="stat-balance-due" data-value={data.stats.returns.balance_due_cents}>¥{yuan(data.stats.returns.balance_due_cents)}</div>
    </div>
    <div class="stat">
      <div class="label">待取件</div>
      <div class="value" data-testid="stat-reserved" data-value={data.stats.current.reserved}>{data.stats.current.reserved}</div>
    </div>
    <div class="stat">
      <div class="label">在借（使用中）</div>
      <div class="value" data-testid="stat-picked-up" data-value={data.stats.current.picked_up}>{data.stats.current.picked_up}</div>
    </div>
    <div class="stat">
      <div class="label">已逾期</div>
      <div class="value" data-testid="stat-overdue" data-value={data.stats.current.overdue}>{data.stats.current.overdue}</div>
    </div>
    <div class="stat">
      <div class="label">在押押金</div>
      <div class="value" data-testid="stat-deposits-held" data-value={data.stats.current.deposits_held_cents}>¥{yuan(data.stats.current.deposits_held_cents)}</div>
    </div>
  </div>
</section>

{#if pickupTarget}
  <PickupSheet reservation={pickupTarget} onclose={() => (pickupTarget = null)} />
{/if}
{#if returnTarget}
  <ReturnSheet reservation={returnTarget} onclose={() => (returnTarget = null)} onSettled={onSettled} />
{/if}
</div>
