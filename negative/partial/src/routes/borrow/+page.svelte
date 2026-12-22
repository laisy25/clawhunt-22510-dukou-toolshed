<script>
  import { goto } from '$app/navigation';
  import ReserveSheet from '$lib/components/ReserveSheet.svelte';
  import { categoryLabel, yuan } from '$lib/labels.js';

  let { data } = $props();

  function filterQuery(extra = {}) {
    const params = new URLSearchParams();
    if (data.q) params.set('q', data.q);
    if (data.category) params.set('category', data.category);
    params.set('start', data.start);
    params.set('end', data.end);
    for (const [key, value] of Object.entries(extra)) {
      if (value !== null && value !== undefined && value !== '') params.set(key, String(value));
    }
    return params.toString();
  }

  const reserveHref = (id) => `/borrow?${filterQuery({ reserve: id })}`;

  function openReserve(event, id) {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return;
    event.preventDefault();
    goto(`/borrow?${filterQuery({ reserve: id })}`, { noScroll: true, keepFocus: true });
  }

  function closeReserve() {
    goto(`/borrow?${filterQuery()}`, { replaceState: true, noScroll: true, keepFocus: true });
  }
</script>

<section class="page-head">
  <div>
    <h1>借用工具</h1>
    <p class="sub">选好日期与工具，提交后凭 6 位取件码到渡口工具站柜台取件。{data.today} 起可约未来 60 天。</p>
  </div>
  <span class="badge badge-reserved" data-testid="range-badge">借用 {data.start} → {data.end}</span>
</section>

<form class="filters" method="GET" action="/borrow" data-testid="filter-form">
  <label class="field">
    <span>搜索工具</span>
    <input type="search" name="q" value={data.q} placeholder="如：帐篷 / 电钻" data-testid="search-input" />
  </label>
  <label class="field">
    <span>分类</span>
    <select name="category" data-testid="category-filter">
      {#each data.categories as option (option.key)}
        <option value={option.key} selected={option.key === data.category}>{option.label}</option>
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
  <button type="submit" class="btn btn-primary" data-testid="apply-filters">查询可借</button>
</form>

{#if data.tools.length === 0}
  <div class="card empty" data-testid="empty-catalog">
    <p>没有符合条件的工具。</p>
    <p class="muted">换个关键词或分类，或调整日期后再试。</p>
  </div>
{:else}
  <div class="tool-grid" data-testid="tool-grid">
    {#each data.tools as tool (tool.id)}
      <article
        class="card tool-card"
        data-testid="tool-card"
        data-tool-id={tool.id}
        data-category={tool.category}
        data-available={tool.available_units}
        data-total={tool.total_units}
        data-start={data.start}
        data-end={data.end}
      >
        <span class="cat-pill">{categoryLabel(tool.category)}</span>
        <h2 data-testid="tool-name">{tool.name}</h2>
        <div class="tool-meta">
          <span class="price">¥{yuan(tool.daily_fee_cents)}<span class="price-unit">/天</span></span>
          <span class="muted">押金 ¥{yuan(tool.deposit_cents)}</span>
        </div>
        <p class="avail" class:zero={tool.available_units === 0} data-testid="tool-available">
          {tool.available_units === 0 ? '该时段已借满' : `可借 ${tool.available_units} / ${tool.total_units}`}
        </p>
        <a class="btn btn-primary btn-block" href={reserveHref(tool.id)} data-testid={`reserve-${tool.id}`} onclick={(event) => openReserve(event, tool.id)}>
          预约借用
        </a>
      </article>
    {/each}
  </div>
{/if}

{#if data.reserveTool}
  <ReserveSheet tool={data.reserveTool} start={data.start} end={data.end} onclose={closeReserve} />
{/if}
