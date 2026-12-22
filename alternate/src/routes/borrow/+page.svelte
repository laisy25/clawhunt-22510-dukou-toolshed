<script>
  import { goto, invalidateAll } from '$app/navigation';
  import Dialog from '$lib/components/Dialog.svelte';
  import { secName, money } from '$lib/format.js';
  let { data } = $props();
  let name = $state('');
  let phone = $state('');
  let busy = $state(false);
  let error = $state(null);
  let done = $state(null);
  let token = '';
  let lastId = $state(null);

  $effect(() => {
    const id = data.reserveTool ? data.reserveTool.id : null;
    if (id !== lastId) {
      lastId = id;
      done = null;
      error = null;
      name = '';
      phone = '';
      token = '';
    }
  });

  const dayCount = $derived(Math.max(1, Math.round((Date.parse(`${data.end}T00:00:00Z`) - Date.parse(`${data.start}T00:00:00Z`)) / 86400000)));
  const rentFee = $derived(data.reserveTool ? data.reserveTool.daily_fee_cents * dayCount : 0);
  const total = $derived(data.reserveTool ? rentFee + data.reserveTool.deposit_cents : 0);

  function href(extra = {}) {
    const p = new URLSearchParams();
    if (data.q) p.set('q', data.q);
    if (data.category) p.set('category', data.category);
    p.set('start', data.start);
    p.set('end', data.end);
    for (const [k, v] of Object.entries(extra)) if (v !== null && v !== undefined && v !== '') p.set(k, String(v));
    return `/borrow?${p.toString()}`;
  }
  function open(id, event) {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return;
    event.preventDefault();
    goto(href({ reserve: id }), { noScroll: true, keepFocus: true });
  }
  function close() {
    goto(href(), { replaceState: true, noScroll: true, keepFocus: true });
  }
  function freshToken() {
    try {
      if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID();
    } catch {
      /* ignore */
    }
    return `t-${Date.now()}-${Math.random().toString(36).slice(2)}`;
  }

  async function submit(event) {
    event.preventDefault();
    if (busy || !data.reserveTool) return;
    busy = true;
    error = null;
    try {
      if (!token) token = freshToken();
      const res = await fetch('/api/reservations', {
        method: 'POST',
        headers: { 'content-type': 'application/json', 'idempotency-key': token },
        body: JSON.stringify({
          tool_id: data.reserveTool.id,
          start_date: data.start,
          end_date: data.end,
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
      done = body.reservation;
      await invalidateAll();
    } catch {
      error = { code: 'NETWORK', message: '网络异常，请重试' };
    } finally {
      busy = false;
    }
  }
</script>

<section class="head">
  <div>
    <h1>借用工具</h1>
    <p class="sub">选定日期与工具后提交，凭 6 位取件码到柜台取件；可约今天起 60 天内、单次最长 14 天。</p>
  </div>
  <span class="pill picked_up">借用 {data.start} → {data.end}</span>
</section>

<form class="filters" method="GET" action="/borrow" data-testid="filter-form">
  <label class="field">
    <span>搜索工具</span>
    <input type="search" name="q" value={data.q} placeholder="如：帐篷 / 电钻" data-testid="search-input" />
  </label>
  <label class="field">
    <span>分类</span>
    <select name="category" data-testid="category-filter">
      {#each data.sections as s (s.key)}
        <option value={s.key} selected={s.key === data.category}>{s.label}</option>
      {/each}
    </select>
  </label>
  <label class="field">
    <span>取件日</span>
    <input type="date" name="start" value={data.start} data-testid="date-start" />
  </label>
  <label class="field">
    <span>归还日</span>
    <input type="date" name="end" value={data.end} data-testid="date-end" />
  </label>
  <button type="submit" class="btn go" data-testid="apply-filters">查询可借</button>
</form>

{#if data.tools.length === 0}
  <div class="card empty" data-testid="empty-catalog">
    <p>没有符合条件的工具。</p>
    <p class="muted">换个关键词或分类，或调整日期后再试。</p>
  </div>
{:else}
  <div class="items" data-testid="tool-grid">
    {#each data.tools as tool (tool.id)}
      <article class="card tool-card" data-testid="tool-card" data-tool-id={tool.id} data-category={tool.category} data-available={tool.available_units} data-total={tool.total_units}>
        <span class="chip">{secName(tool.category)}</span>
        <h2 data-testid="tool-name">{tool.name}</h2>
        <div>
          <span class="amt">¥{money(tool.daily_fee_cents)}<small>/天</small></span>
          <span class="muted"> 押金 ¥{money(tool.deposit_cents)}</span>
        </div>
        <p class="left" class:none={tool.available_units === 0} data-testid="tool-available">
          {tool.available_units === 0 ? '该时段已借满' : `可借 ${tool.available_units} / ${tool.total_units}`}
        </p>
        <a class="btn go full" href={href({ reserve: tool.id })} data-testid={`reserve-${tool.id}`} onclick={(event) => open(tool.id, event)}>预约借用</a>
      </article>
    {/each}
  </div>
{/if}

<Dialog opened={!!data.reserveTool} title="确认借用" testid="reserve-sheet" onclose={close}>
  {#if data.reserveTool}
    {#if done}
      <div class="done" data-testid="reserve-success" data-reservation-id={done.id}>
        <p><strong>预订成功 #{done.id}</strong></p>
        <p class="muted">凭取件码到柜台取件（{done.start_date} → {done.end_date}）</p>
        <strong class="code" data-testid="success-pickup-code">{done.pickup_code}</strong>
        <p class="note">取件码也会出现在「我的租借」，可随时续期或取消。</p>
        <a class="btn go full" href={`/mine?phone=${encodeURIComponent(done.borrower_phone)}`} data-testid="go-mine">查看我的租借</a>
        <button type="button" class="btn line full" data-testid="close-success" onclick={close}>继续挑选</button>
      </div>
    {:else}
      <div class="note" data-testid="reserve-summary">
        <strong>{data.reserveTool.name}</strong> · {secName(data.reserveTool.category)} · 单元可用 {data.reserveTool.available_units}/{data.reserveTool.total_units}<br />
        借用 {data.start} → {data.end}（{dayCount} 天）<br />
        租金 ¥{money(rentFee)} + 押金 ¥{money(data.reserveTool.deposit_cents)} = <strong>合计 ¥{money(total)}</strong>
      </div>
      <form class="dlg-form" onsubmit={submit}>
        <label class="field">
          <span>取件人姓名</span>
          <input data-testid="borrower-name" bind:value={name} autocomplete="name" placeholder="1–20 个字符" />
        </label>
        <label class="field">
          <span>手机号</span>
          <input data-testid="borrower-phone" bind:value={phone} inputmode="numeric" autocomplete="tel" placeholder="11 位手机号" />
        </label>
        {#if error}
          <p class="alert bad" role="alert" data-testid="sheet-error" data-code={error.code}>{error.message}（{error.code}）</p>
        {/if}
        <div class="dlg-actions">
          <button type="button" class="btn line" data-testid="dismiss-reserve" onclick={close}>再想想</button>
          <button type="submit" class="btn go" disabled={busy} data-testid="confirm-reserve">{busy ? '提交中…' : `确认借用 · 合计 ¥${money(total)}`}</button>
        </div>
      </form>
    {/if}
  {/if}
</Dialog>
