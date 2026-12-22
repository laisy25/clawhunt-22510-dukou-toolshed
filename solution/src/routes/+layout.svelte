<script>
  import '../app.css';
  import { page } from '$app/state';

  let { children } = $props();

  const links = [
    { href: '/borrow', label: '借用工具', short: '借用', top: 'top-nav-borrow', bottom: 'nav-borrow' },
    { href: '/mine', label: '我的租借', short: '我的', top: 'top-nav-mine', bottom: 'nav-mine' },
    { href: '/', label: '柜台工作台', short: '工作台', top: 'top-nav-desk', bottom: 'nav-desk' }
  ];

  const isActive = (href) => {
    const path = page.url.pathname;
    if (href === '/') return path === '/';
    return path === href || path.startsWith(`${href}/`);
  };
</script>

<header class="top-nav" data-testid="top-nav">
  <div class="top-nav-inner">
    <a class="brand" href="/borrow" data-testid="brand-link">渡口工具站<span class="brand-sub">Dukou Tool Library</span></a>
    <nav class="top-nav-links" aria-label="主导航">
      {#each links as link (link.href)}
        <a class="nav-link" href={link.href} data-testid={link.top} aria-current={isActive(link.href) ? 'page' : undefined}>{link.label}</a>
      {/each}
    </nav>
  </div>
</header>

<div class="mobile-brand" data-testid="mobile-brand">
  <a class="brand" href="/borrow">渡口工具站<span class="brand-sub">邻里工具借还</span></a>
</div>

<main class="page">
  {@render children()}
</main>

<nav class="bottom-nav" data-testid="bottom-nav" aria-label="底部导航">
  {#each links as link (link.href)}
    <a href={link.href} data-testid={link.bottom} aria-current={isActive(link.href) ? 'page' : undefined}>
      <span class="nav-dot" aria-hidden="true"></span>
      <span>{link.short}</span>
    </a>
  {/each}
</nav>
