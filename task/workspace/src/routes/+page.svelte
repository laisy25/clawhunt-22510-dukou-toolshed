<script>
  import { invalidateAll } from '$app/navigation';

  let { data } = $props();

  let toolId = $state('7');
  let name = $state('');
  let phone = $state('');
  let start = $state('2026-06-10');
  let end = $state('2026-06-12');
  let busy = $state(false);
  let message = $state('');
  let messageKind = $state('ok');

  const toolName = (id) => data.tools.find((t) => t.id === id)?.name ?? `#${id}`;
  const yuan = (cents) => (cents / 100).toFixed(0);

  async function submitRental(event) {
    event.preventDefault();
    if (busy) return;
    busy = true;
    message = '';
    try {
      const res = await fetch('/api/rentals', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({
          tool_id: Number(toolId),
          borrower_name: name,
          borrower_phone: phone,
          start_date: start,
          end_date: end
        })
      });
      const body = await res.json();
      if (!res.ok) {
        messageKind = 'err';
        message = body?.error?.message ?? '登记失败';
        return;
      }
      messageKind = 'ok';
      message = `已登记租出 #${body.rental.id}（${toolName(body.rental.tool_id)}）`;
      await invalidateAll();
    } catch {
      messageKind = 'err';
      message = '网络异常，请重试';
    } finally {
      busy = false;
    }
  }

  async function markReturned(id) {
    if (busy) return;
    busy = true;
    message = '';
    try {
      const res = await fetch(`/api/rentals/${id}/return`, { method: 'POST' });
      const body = await res.json();
      if (!res.ok) {
        messageKind = 'err';
        message = body?.error?.message ?? '归还失败';
        return;
      }
      messageKind = 'ok';
      message = `已登记归还 #${body.rental.id}`;
      await invalidateAll();
    } catch {
      messageKind = 'err';
      message = '网络异常，请重试';
    } finally {
      busy = false;
    }
  }
</script>

<main class="console" data-testid="desk-console">
  <header class="masthead">
    <div>
      <p class="eyebrow">渡口工具站 · 柜台台账</p>
      <h1>工具租借台账</h1>
      <p class="hint">v1 · 仅桌面端（≥1180px）。柜台手工登记租出与归还；居民尚不能自助借用。</p>
    </div>
    <span class="badge">v1 · 桌面端</span>
  </header>

  <section class="panel" data-testid="tool-ledger">
    <div class="panel-head">
      <h2>工具目录</h2>
      <span class="count">共 {data.tools.length} 件 · {data.tools.reduce((n, t) => n + t.total_units, 0)} 个单元</span>
    </div>
    <table>
      <thead>
        <tr>
          <th>编号</th>
          <th>名称</th>
          <th>分类</th>
          <th>日租金</th>
          <th>押金</th>
          <th>单元数</th>
        </tr>
      </thead>
      <tbody>
        {#each data.tools as tool (tool.id)}
          <tr data-testid={`ledger-tool-${tool.id}`}>
            <td class="mono">#{tool.id}</td>
            <td class="strong">{tool.name}</td>
            <td>{tool.category}</td>
            <td>¥{yuan(tool.daily_fee_cents)}/天</td>
            <td>¥{yuan(tool.deposit_cents)}</td>
            <td class="mono">{tool.total_units}</td>
          </tr>
        {/each}
      </tbody>
    </table>
  </section>

  <div class="columns">
    <section class="panel">
      <div class="panel-head">
        <h2>柜台手工登记</h2>
        <span class="count">现场租出即登记为 out</span>
      </div>
      <form class="manual-form" data-testid="manual-rental-form" onsubmit={submitRental}>
        <label>
          <span>工具</span>
          <select bind:value={toolId} data-testid="manual-tool">
            {#each data.tools as tool (tool.id)}
              <option value={String(tool.id)}>#{tool.id} {tool.name}</option>
            {/each}
          </select>
        </label>
        <div class="row">
          <label>
            <span>借用人</span>
            <input bind:value={name} placeholder="姓名" data-testid="manual-borrower-name" />
          </label>
          <label>
            <span>手机号</span>
            <input bind:value={phone} placeholder="11 位手机号" inputmode="numeric" data-testid="manual-borrower-phone" />
          </label>
        </div>
        <div class="row">
          <label>
            <span>起租日</span>
            <input type="date" bind:value={start} data-testid="manual-start" />
          </label>
          <label>
            <span>归还日</span>
            <input type="date" bind:value={end} data-testid="manual-end" />
          </label>
        </div>
        <button type="submit" class="primary" disabled={busy} data-testid="manual-submit">
          {busy ? '登记中…' : '登记租出'}
        </button>
        {#if message}
          <p class={`notice ${messageKind}`} role="status" data-testid="manual-result">{message}</p>
        {/if}
      </form>
    </section>

    <section class="panel" data-testid="rental-list">
      <div class="panel-head">
        <h2>租借记录</h2>
        <span class="count">共 {data.rentals.length} 条</span>
      </div>
      <div class="rental-rows">
        {#each data.rentals as rental (rental.id)}
          <article class={`rental-row ${rental.status}`} data-testid="rental-row" data-rental-id={rental.id} data-status={rental.status}>
            <div class="rental-main">
              <p class="strong">#{rental.id} · {toolName(rental.tool_id)}</p>
              <p class="sub">{rental.borrower_name} · {rental.borrower_phone}</p>
              <p class="sub mono">{rental.start_date} → {rental.end_date}</p>
            </div>
            <div class="rental-side">
              <span class={`pill ${rental.status}`}>{rental.status === 'out' ? '租出中' : '已归还'}</span>
              {#if rental.status === 'out'}
                <button type="button" class="ghost" disabled={busy} onclick={() => markReturned(rental.id)} data-testid={`rental-return-${rental.id}`}>
                  登记归还
                </button>
              {/if}
            </div>
          </article>
        {/each}
      </div>
    </section>
  </div>
</main>
