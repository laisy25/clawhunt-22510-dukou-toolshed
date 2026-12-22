<script>
  import { invalidateAll } from '$app/navigation';
  import Dialog from '$lib/components/Dialog.svelte';
  import { secName, money } from '$lib/format.js';

  let { data } = $props();

  let pickupTarget = $state(null);
  let code = $state('');
  let pickupError = $state(null);
  let pickupBusy = $state(false);

  let returnTarget = $state(null);
  let condition = $state('good');
  let damage = $state('');
  let returnError = $state(null);
  let returnBusy = $state(false);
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

  const nameOf = (id) => data.tools.find((t) => t.id === id)?.name ?? `#${id}`;

  function openPickup(item) {
    pickupTarget = item;
    code = '';
    pickupError = null;
  }
  async function doPickup(event) {
    event.preventDefault();
    if (pickupBusy || !pickupTarget) return;
    const target = pickupTarget;
    pickupBusy = true;
    pickupError = null;
    try {
      const res = await fetch(`/api/reservations/${target.id}/pickup`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ pickup_code: code.trim(), expected_version: target.version })
      });
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        pickupError = body?.error ?? { code: 'ERROR', message: '取件失败，请重试' };
        return;
      }
      await invalidateAll();
      pickupTarget = null;
    } catch {
      pickupError = { code: 'NETWORK', message: '网络异常，请重试' };
    } finally {
      pickupBusy = false;
    }
  }

  function openReturn(item) {
    returnTarget = item;
    condition = 'good';
    damage = '';
    returnError = null;
  }
  async function doReturn(event) {
    event.preventDefault();
    if (returnBusy || !returnTarget) return;
    const target = returnTarget;
    returnBusy = true;
    returnError = null;
    try {
      const payload = { condition, expected_version: target.version };
      if (condition === 'damaged') payload.damage_fee_cents = Math.round(Number(damage) * 100);
      const res = await fetch(`/api/reservations/${target.id}/return`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        returnError = body?.error ?? { code: 'ERROR', message: '归还失败，请重试' };
        return;
      }
      await invalidateAll();
      settlement = { ...body.settlement, reservation_id: target.id, tool_name: target.tool_name };
      returnTarget = null;
    } catch {
      returnError = { code: 'NETWORK', message: '网络异常，请重试' };
    } finally {
      returnBusy = false;
    }
  }

  async function toggleCopy(copy) {
    if (busy) return;
    busy = true;
    unitError = null;
    try {
      const res = await fetch(`/api/units/${copy.id}/maintenance`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ maintenance: copy.status === 'available' })
      });
      const body = await res.json().catch(() => null);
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
      const body = await res.json().catch(() => null);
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
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        manualResult = { ok: false, code: body?.error?.code ?? 'ERROR', message: body?.error?.message ?? '登记失败' };
        return;
      }
      manualResult = { ok: true, code: 'OK', message: `已登记租出 #${body.rental.id}（${nameOf(body.rental.tool_id)}）` };
      manualName = '';
      manualPhone = '';
      await invalidateAll();
    } catch {
      manualResult = { ok: false, code: 'NETWORK', message: '网络异常，请重试' };
    } finally {
      manualBusy = false;
    }
  }
</script>

<div data-testid="desk-console">
  <section class="head">
    <div>
      <h1>柜台工作台</h1>
      <p class="sub">业务日期 {data.date} · 取件凭居民端 6 位取件码核验；柜台队列不展示取件码。</p>
    </div>
    <span class="pill picked_up">店员 / 运营</span>
  </section>

  {#if settlement}
    <div
      class="alert good"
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
      已归还 #{settlement.reservation_id} · {settlement.tool_name}：逾期 {settlement.late_days} 天，逾期费 ¥{money(settlement.late_fee_cents)}，损坏费 ¥{money(settlement.damage_fee_cents)}；押金 ¥{money(settlement.deposit_cents)}，应退 ¥{money(settlement.refund_cents)}{#if settlement.balance_due_cents > 0}，补缴 ¥{money(settlement.balance_due_cents)}{/if}。
    </div>
  {/if}
  {#if deskError}
    <p class="alert bad" role="alert" data-testid="desk-error" data-code={deskError.code} style="margin-bottom: 12px">{deskError.message}（{deskError.code}）</p>
  {/if}

  <div class="sec">
    <h2>今日取还</h2>
    <span class="muted">待取件 {data.queue.pickups.length} · 待归还 {data.queue.returns.length} · 数据日期 {data.date}</span>
  </div>
  <div class="qgrid" data-testid="queue-panel">
    <div class="card">
      <h3>待取件 <span class="muted" data-testid="pickup-count">{data.queue.pickups.length}</span></h3>
      {#if data.queue.pickups.length === 0}
        <p class="muted" data-testid="pickups-empty" style="margin-top: 8px">今日没有待取件的预订。</p>
      {:else}
        <div class="qlist">
          {#each data.queue.pickups as item (item.id)}
            <article class="qrow" data-testid="pickup-row" data-reservation-id={item.id}>
              <div class="qmain">
                <p><strong>#{item.id} · {item.tool_name}</strong></p>
                <p class="muted">{item.borrower_name} · {item.borrower_phone} · 借用 {item.start_date} → {item.end_date}</p>
              </div>
              <button type="button" class="btn go" data-testid={`pickup-${item.id}`} onclick={() => openPickup(item)}>取件核验</button>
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
        <div class="qlist">
          {#each data.queue.returns as item (item.id)}
            <article class="qrow" data-testid="return-row" data-reservation-id={item.id} data-overdue-days={item.overdue_days}>
              <div class="qmain">
                <p><strong>#{item.id} · {item.tool_name}</strong></p>
                <p class="muted">
                  {item.borrower_name} · {item.borrower_phone} · 应还 {item.end_date}{#if item.overdue_days > 0} · <span class="overdue">已逾期 {item.overdue_days} 天</span>{/if}
                </p>
              </div>
              <button type="button" class="btn go" data-testid={`return-${item.id}`} onclick={() => openReturn(item)}>归还验收</button>
            </article>
          {/each}
        </div>
      {/if}
    </div>
  </div>

  <section data-testid="tool-ledger" style="margin-top: 24px">
    <div class="sec">
      <h2>工具与单元</h2>
      <span class="muted">{data.tools.length} 件工具 · {data.units.length} 个单元 · 维护中的单元不计入可借</span>
    </div>
    <div class="ledger">
      {#each data.tools as tool (tool.id)}
        {@const copies = data.units.filter((u) => u.tool_id === tool.id)}
        <article class="ledger-item" data-testid={`ledger-tool-${tool.id}`} data-tool-id={tool.id}>
          <div class="ledger-top">
            <div>
              <p><strong>{tool.name}</strong></p>
              <p class="muted">#{tool.id} · {secName(tool.category)} · 日租金 ¥{money(tool.daily_fee_cents)} · 押金 ¥{money(tool.deposit_cents)}</p>
            </div>
            <span class="muted">{copies.filter((c) => c.status === 'available').length}/{copies.length} 单元可借</span>
          </div>
          <div class="copies">
            {#each copies as copy (copy.id)}
              <span class={`copy ${copy.status === 'maintenance' ? 'off' : ''}`} data-testid="unit-chip" data-unit-id={copy.id} data-status={copy.status} data-tool-id={copy.tool_id}>
                <span>{copy.code}</span>
                <span class="muted">{copy.status === 'available' ? '可借' : '维护'}</span>
                <button type="button" data-testid={`toggle-unit-${copy.id}`} disabled={busy} onclick={() => toggleCopy(copy)}>{copy.status === 'available' ? '转维护' : '恢复可借'}</button>
              </span>
            {/each}
          </div>
        </article>
      {/each}
    </div>
    {#if unitError}
      <p class="alert bad" role="alert" data-testid="unit-error" data-code={unitError.code} style="margin-top: 10px">{unitError.message}（{unitError.code}）</p>
    {/if}
  </section>

  <section class="card" style="margin-top: 18px">
    <h2>柜台手工登记（v1 既有）</h2>
    <p class="muted" style="margin-top: 4px">现场租出即登记为使用中；如需取件码流程，请居民在「借用工具」自助预订。</p>
    <form class="manual" data-testid="manual-rental-form" onsubmit={submitManual}>
      <div class="manual-grid">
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
      <button type="submit" class="btn go" disabled={manualBusy} data-testid="manual-submit">{manualBusy ? '登记中…' : '登记租出'}</button>
      {#if manualResult}
        <p class={`alert ${manualResult.ok ? 'good' : 'bad'}`} role={manualResult.ok ? 'status' : 'alert'} data-testid="manual-result" data-code={manualResult.code}>{manualResult.message}</p>
      {/if}
    </form>
  </section>

  <section class="card" style="margin-top: 18px">
    <div class="sec" style="margin-top: 0">
      <h2>租借记录</h2>
      <span class="muted">{data.rentals.length} 条（v1 视图：已取出 / 已归还）</span>
    </div>
    <div class="qlist" data-testid="rental-list">
      {#each data.rentals as rental (rental.id)}
        <article class="qrow" data-testid="rental-row" data-rental-id={rental.id} data-status={rental.status}>
          <div class="qmain">
            <p><strong>#{rental.id} · {nameOf(rental.tool_id)}</strong></p>
            <p class="muted">{rental.borrower_name} · {rental.borrower_phone} · {rental.start_date} → {rental.end_date}</p>
          </div>
          <div class="row-btns" style="flex: 0 0 auto">
            <span class={`pill ${rental.status === 'out' ? 'picked_up' : 'returned'}`}>{rental.status === 'out' ? '租出中' : '已归还'}</span>
            {#if rental.status === 'out'}
              <button type="button" class="btn line" disabled={busy} data-testid={`rental-return-${rental.id}`} onclick={() => legacyReturn(rental.id)}>登记归还</button>
            {/if}
          </div>
        </article>
      {/each}
    </div>
  </section>

  <section class="card" data-testid="stats-panel" style="margin-top: 18px">
    <div class="sec" style="margin-top: 0">
      <h2>运营概览</h2>
      <span class="muted">结算区间 {data.stats.from} → {data.stats.to} · 当前口径 {data.stats.as_of}</span>
    </div>
    <div class="stats">
      <div class="stat"><span>区间归还笔数</span><b data-testid="stat-returns-count" data-value={data.stats.returns.count}>{data.stats.returns.count}</b></div>
      <div class="stat"><span>租金收入</span><b data-testid="stat-rent-fee" data-value={data.stats.returns.rent_fee_cents}>¥{money(data.stats.returns.rent_fee_cents)}</b></div>
      <div class="stat"><span>逾期费</span><b data-testid="stat-late-fee" data-value={data.stats.returns.late_fee_cents}>¥{money(data.stats.returns.late_fee_cents)}</b></div>
      <div class="stat"><span>损坏费</span><b data-testid="stat-damage-fee" data-value={data.stats.returns.damage_fee_cents}>¥{money(data.stats.returns.damage_fee_cents)}</b></div>
      <div class="stat"><span>已退押金</span><b data-testid="stat-refund" data-value={data.stats.returns.refund_cents}>¥{money(data.stats.returns.refund_cents)}</b></div>
      <div class="stat"><span>押金不足补缴</span><b data-testid="stat-balance-due" data-value={data.stats.returns.balance_due_cents}>¥{money(data.stats.returns.balance_due_cents)}</b></div>
      <div class="stat"><span>待取件</span><b data-testid="stat-reserved" data-value={data.stats.current.reserved}>{data.stats.current.reserved}</b></div>
      <div class="stat"><span>在借（使用中）</span><b data-testid="stat-picked-up" data-value={data.stats.current.picked_up}>{data.stats.current.picked_up}</b></div>
      <div class="stat"><span>已逾期</span><b data-testid="stat-overdue" data-value={data.stats.current.overdue}>{data.stats.current.overdue}</b></div>
      <div class="stat"><span>在押押金</span><b data-testid="stat-deposits-held" data-value={data.stats.current.deposits_held_cents}>¥{money(data.stats.current.deposits_held_cents)}</b></div>
    </div>
  </section>
</div>

<Dialog opened={!!pickupTarget} title={pickupTarget ? `取件核验 · #${pickupTarget.id}` : '取件核验'} testid="pickup-sheet" onclose={() => (pickupTarget = null)}>
  {#if pickupTarget}
    <div class="note">
      <strong>{pickupTarget.tool_name}</strong> · {pickupTarget.borrower_name} · {pickupTarget.borrower_phone}<br />
      借用 {pickupTarget.start_date} → {pickupTarget.end_date}。请向居民索取 6 位取件码后核验交付。
    </div>
    <form class="dlg-form" onsubmit={doPickup}>
      <label class="field">
        <span>取件码</span>
        <input data-testid="pickup-code-input" bind:value={code} inputmode="numeric" autocomplete="off" maxlength="6" placeholder="6 位数字" />
      </label>
      {#if pickupError}
        <p class="alert bad" role="alert" data-testid="pickup-error" data-code={pickupError.code}>{pickupError.message}（{pickupError.code}）</p>
      {/if}
      <div class="dlg-actions">
        <button type="button" class="btn line" onclick={() => (pickupTarget = null)}>取消</button>
        <button type="submit" class="btn go" disabled={pickupBusy} data-testid="confirm-pickup">{pickupBusy ? '核验中…' : '确认交付'}</button>
      </div>
    </form>
  {/if}
</Dialog>

<Dialog opened={!!returnTarget} title={returnTarget ? `归还验收 · #${returnTarget.id}` : '归还验收'} testid="return-sheet" onclose={() => (returnTarget = null)}>
  {#if returnTarget}
    <div class="note">
      <strong>{returnTarget.tool_name}</strong> · {returnTarget.borrower_name} · 应还 {returnTarget.end_date} · 押金 ¥{money(returnTarget.deposit_cents)}<br />
      逾期费 = 逾期天数 × 日租金 × 2，与损坏费一并从押金扣除；不足部分记为补缴。
    </div>
    <form class="dlg-form" onsubmit={doReturn}>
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
      {#if returnError}
        <p class="alert bad" role="alert" data-testid="return-error" data-code={returnError.code}>{returnError.message}（{returnError.code}）</p>
      {/if}
      <div class="dlg-actions">
        <button type="button" class="btn line" onclick={() => (returnTarget = null)}>取消</button>
        <button type="submit" class="btn go" disabled={returnBusy} data-testid="confirm-return">{returnBusy ? '结算中…' : '确认归还并结算'}</button>
      </div>
    </form>
  {/if}
</Dialog>
