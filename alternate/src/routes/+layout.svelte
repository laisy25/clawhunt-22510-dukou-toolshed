<script>
  import '../app.css';
  import { page } from '$app/state';

  let { children } = $props();

  const items = [
    { href: '/borrow', text: '借用工具', short: '借用', top: 'top-nav-borrow', bottom: 'nav-borrow' },
    { href: '/mine', text: '我的租借', short: '我的', top: 'top-nav-mine', bottom: 'nav-mine' },
    { href: '/', text: '柜台工作台', short: '工作台', top: 'top-nav-desk', bottom: 'nav-desk' }
  ];
  const active = (href) => {
    const path = page.url.pathname;
    return href === '/' ? path === '/' : path === href || path.startsWith(`${href}/`);
  };
</script>

<header class="bar" data-testid="top-nav">
  <div class="bar-in">
    <a class="logo" href="/borrow">渡口工具站<span>DUKOU</span></a>
    <nav class="bar-nav" aria-label="主导航">
      {#each items as it (it.href)}
        <a href={it.href} data-testid={it.top} aria-current={active(it.href) ? 'page' : undefined}>{it.text}</a>
      {/each}
    </nav>
  </div>
</header>

<div class="m-head" data-testid="mobile-brand">
  <a class="logo" href="/borrow">渡口工具站<span>邻里工具借还</span></a>
</div>

<main class="wrap">
  {@render children()}
</main>

<nav class="tabs" data-testid="bottom-nav" aria-label="底部导航">
  {#each items as it (it.href)}
    <a href={it.href} data-testid={it.bottom} aria-current={active(it.href) ? 'page' : undefined}>
      <span class="tick" aria-hidden="true"></span>
      <span>{it.short}</span>
    </a>
  {/each}
</nav>
