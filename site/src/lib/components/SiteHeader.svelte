<script lang="ts">
	// The masthead (site/DESIGN.md, section 6, "Masthead"). One row: the
	// sidebar button and the site's name at the left; the search box in the
	// middle (SiteSearch.svelte; Trevor, Nov. 27, 2026, design A in project
	// files design/header-search), or below 64rem the search icon; at the
	// right the page's tools (Request a Change as a flag, Star, Follow, Print,
	// Cite, Download) joined in one strip set into the band, as the search box
	// is, then Settings and sign-in or the account menu (Trevor, Jan. 1, 2027;
	// project files design/header-icons, look B). Contribute left the
	// masthead for the About menu, so the row holds only the buttons (Trevor,
	// Nov. 24, 2026; src/lib/site-navigation.ts). Star and
	// Follow show only where the page can be starred or followed; Star, Print
	// and Download act on the page the reader is on, and Download opens a list
	// of what the page offers (DownloadMenu.svelte). The site's sections are in
	// a row under the masthead (SectionBar.svelte, drawn by the root layout). The
	// content version shows only on paper; on screen it is in the footer.
	// The Settings cog opens a small Page settings panel under it, which holds
	// the theme, so the theme button left the row (Trevor, Nov. 26, 2026;
	// PageSettings.svelte).
	//
	// On wide screens a hamburger button near the page's left edge, before the
	// name, hides and shows the side column (SiteSidebar.svelte), so a hidden sidebar leaves nothing
	// behind on the page (Trevor, Nov. 23, 2026; sidebar/sidebar-visibility.svelte.ts).
	// It needs scripts; without them the sidebar always shows.
	//
	// On phones (Trevor approved this from the Wikiwand review, Nov. 22,
	// 2026) the masthead is one short row: the name, search, and a "More"
	// button, three dots. The other controls move into a menu that More opens,
	// each on a row with its name (Trevor, Jan. 1, 2027). The menu is a native
	// popover, so it opens without scripts; on wider screens CSS shows its
	// contents in the row, and More is hidden.
	//
	// For a person who can work on the page, the page's own controls (Reading,
	// Commenting, Editing, draft changes, History and Publish) follow the
	// site's name, and while editing the editor's tools fill a second row that
	// stays at the top of the screen, so the page starts where it does for
	// readers (PageControls.svelte, src/lib/page-editing.svelte.ts; Trevor,
	// Nov. 23, 2026). On phones the page's controls lead the More menu.
	import { page } from '$app/state';
	import { siteName } from '#lib';
	import Ellipsis from '@lucide/svelte/icons/ellipsis';
	import Menu from '@lucide/svelte/icons/menu';
	import { sidebarVisibility, toggleSidebar } from './sidebar/sidebar-visibility.svelte.ts';
	import { currentPageTools } from '#lib/page-editing.svelte.ts';
	import PageControls from './PageControls.svelte';
	import AccountLink from './AccountLink.svelte';
	import CiteMenu from './CiteMenu.svelte';
	import DownloadMenu from './DownloadMenu.svelte';
	import PrintOptions from './PrintOptions.svelte';
	import RequestChange from './RequestChange.svelte';
	import PageSettings from './PageSettings.svelte';
	import SiteSearch from './SiteSearch.svelte';
	import FollowButton from './FollowButton.svelte';
	import StarButton from './StarButton.svelte';
	import SaveOfflineButton from './SaveOfflineButton.svelte';
	import UpdateButton from './UpdateButton.svelte';
	import type { TrackVersions } from '#lib/server/versions.ts';

	let { contentVersion, versions }: { contentVersion: string; versions: TrackVersions } = $props();

	/**
	 * "Request a Change" opens a dialog with the request form (RequestChange),
	 * where the reader picks what is wrong, including "Add a nation that is
	 * missing". It is the site's only way to ask for a change. On a nation or
	 * glossary page, or a story's page, it names that record, so the report
	 * says which page it is
	 * about. Trevor asked on Nov. 22, 2026 for this one link in the masthead in
	 * place of a link on each page.
	 */
	const pageRecord = $derived.by(() => {
		const path = page.url.pathname;
		const nation = /^\/nations\/([^/]+)$/.exec(path)?.[1];
		const term = /^\/glossary\/([^/]+)$/.exec(path)?.[1];
		const story = /^\/stories\/([^/]+)$/.exec(path)?.[1];
		const record =
			nation && nation !== 'map' && nation !== 'recourse' && nation !== 'law' && nation !== 'data' && nation !== 'timeline' && nation !== 'federal-offices' && nation !== 'federal-programs' && nation !== 'coverage' && nation !== 'removals' && nation !== 'land-cessions' && nation !== 'homelands' && nation !== 'reservations-over-time'
				? `tribes/${nation}`
				: term
					? `glossary/${term}`
					: story
						? `stories/${story}`
						: path === '/glossary' || path === '/stories'
							? path.slice(1)
							: undefined;
		return record ?? '';
	});

	let search: SiteSearch | undefined = $state();

	const tools = $derived(currentPageTools());
	let mastheadHeight = $state(0);

	// While the masthead stays at the top of the screen, the sidebar and the editor's panels start below it.
	$effect(() => {
		const root = document.documentElement.style;
		if (tools) root.setProperty('--masthead-stuck', `${mastheadHeight}px`);
		else root.removeProperty('--masthead-stuck');
		return () => root.removeProperty('--masthead-stuck');
	});
	let printOptions: PrintOptions | undefined = $state();

	/**
	 * The / key puts focus in the search box, as on Wikipedia, Wikiwand and GitHub (Trevor
	 * approved this from the Wikiwand review, Nov. 22, 2026). It is ignored
	 * while the reader types in a field or an editor, holds a modifier key, or
	 * has a dialog open.
	 */
	function openSearchFromKey(event: KeyboardEvent) {
		if (event.key !== '/' || event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey) return;
		const target = event.target instanceof HTMLElement ? event.target : undefined;
		if (target?.closest('input, textarea, select, [contenteditable]:not([contenteditable="false"])')) return;
		if (document.querySelector('dialog[open]')) return;
		event.preventDefault();
		search?.open();
	}
</script>

<svelte:window onkeydown={openSearchFromKey} />

<a class="skip-link" href="#main-content">Skip to main content</a>
<header class="masthead" class:is-stuck={tools !== null} bind:offsetHeight={mastheadHeight}>
	<div class="page-width masthead-row">
		<div class="masthead-start">
			<button
				type="button"
				class="icon-button sidebar-toggle needs-scripts no-print"
				aria-controls="site-sidebar"
				aria-expanded={sidebarVisibility.shown}
				title="{sidebarVisibility.shown ? 'Hide' : 'Show'} sidebar (Ctrl+\)"
				onclick={toggleSidebar}
			>
				<Menu size={20} strokeWidth={1.75} aria-hidden="true" />
				<span class="visually-hidden">{sidebarVisibility.shown ? 'Hide' : 'Show'} sidebar</span>
			</button>
			<p class="wordmark">
				<a href="/">{siteName}</a>
				<span class="edition print-only">Draft, content {contentVersion}</span>
			</p>
			<span class="page-controls-row no-print"><PageControls place="row" /></span>
		</div>
		<div class="masthead-search no-print"><SiteSearch bind:this={search} /></div>
		<div class="masthead-controls no-print">
			<UpdateButton {versions} />
			<button
				class="more-button"
				type="button"
				popovertarget="masthead-more"
				aria-label="More: request a change, star, follow, print, cite, download, settings and sign in"
			>
				<Ellipsis size={24} />
			</button>
			<div class="masthead-more" id="masthead-more" popover>
				<span class="page-controls-panel"><PageControls place="panel" /></span>
				<div class="page-strip">
					<RequestChange record={pageRecord} />
					<StarButton />
					<SaveOfflineButton />
					<FollowButton />
					<PrintOptions bind:this={printOptions} />
					<CiteMenu />
					<DownloadMenu onpdf={() => printOptions?.open()} />
					<hr class="menu-rule after-download" />
				</div>
				<PageSettings />
				<hr class="menu-rule" />
				<AccountLink />
			</div>
		</div>
	</div>
	{#if tools}
		<div class="page-width masthead-tools no-print">{@render tools()}</div>
	{/if}
</header>

<style>
	.skip-link {
		position: absolute;
		left: var(--space-3);
		top: -10rem;
		padding: var(--space-2) var(--space-3);
		background: var(--color-paper);
		color: var(--color-link);
		z-index: 10;
	}

	.skip-link:focus {
		top: var(--space-3);
	}

	/* The masthead band (site/DESIGN.md, section 7). */
	.masthead {
		background: var(--color-band);
		color: var(--color-band-text);
	}

	/* While editing, the masthead and its row of tools stay at the top of the screen. */
	.masthead.is-stuck {
		position: sticky;
		top: 0;
		z-index: 6;
	}

	/* So do the masthead's controls while editing the site text (SiteTextEditor.svelte). */
	:global(html.site-text-editing) .masthead {
		position: sticky;
		top: 0;
		z-index: 6;
	}

	.masthead-tools {
		border-top: 1px solid color-mix(in srgb, var(--color-band-text) 22%, transparent);
	}

	.page-controls-row {
		display: contents;
	}

	.page-controls-panel {
		display: none;
	}

	.masthead-row {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: var(--space-1) var(--space-5);
		/* Only a thin margin around the 44 px controls, so the band takes little height (Trevor, Nov. 23, 2026). */
		padding-top: var(--space-1);
		padding-bottom: var(--space-1);
	}

	.masthead-start {
		display: flex;
		align-items: center;
		gap: var(--space-2);
	}

	/*
	 * The search box takes the masthead's middle, centered between the name
	 * and the buttons, up to 40rem wide; below 64rem it is the search icon,
	 * just before the buttons, with the buttons' gap.
	 */
	.masthead-search {
		/* A small basis, so the row fills before it wraps, and the box grows into whatever room is left. */
		flex: 1 1 12rem;
		min-width: 12rem;
		max-width: 40rem;
		margin-inline: auto;
	}

	/* Beside the box, the buttons keep their size and the box gives way. */
	@media (min-width: 64rem) {
		.masthead-row .masthead-controls {
			flex: none;
			flex-wrap: nowrap;
			margin-left: 0;
		}
	}

	@media (max-width: 63.99rem) {
		.masthead-row {
			column-gap: var(--space-2);
		}

		.masthead-start {
			margin-right: auto;
		}

		.masthead-search {
			flex: none;
			min-width: 0;
			margin-inline: 0;
		}

		/* Search sits beside the buttons rather than halfway to them. */
		.masthead-row .masthead-controls {
			margin-left: 0;
		}
	}

	/* Beside the other icons, the search icon is their size; on phones it is a little larger. */
	@media (min-width: 40.01rem) and (max-width: 63.99rem) {
		.masthead-search :global(.opener svg) {
			width: 20px;
			height: 20px;
		}
	}

	/* The sidebar is on wide screens only; on phones the Menu bar holds it. */
	.sidebar-toggle {
		display: none;
		color: var(--color-band-text);
	}

	/*
	 * The hamburger sits near the page's left edge, closer than the page's
	 * usual margin, with the name just after it (Trevor, Nov. 23, 2026).
	 */
	@media (min-width: 64rem) {
		:global(:root[data-scripts='on']) .sidebar-toggle {
			display: inline-grid;
		}

		/* On a page with no column, such as the home page, there is nothing to
		   hide or show, so the button leaves no gap and the name sits at the
		   page's usual margin (Trevor, Nov. 28, 2026). */
		:global(:root:has(.sidebar-wide.empty)) .sidebar-toggle {
			display: none;
		}

		:global(:root[data-scripts='on']:not(:has(.sidebar-wide.empty))) .masthead-row {
			padding-left: var(--space-2);
		}
	}

	.wordmark {
		margin: 0;
		display: flex;
		flex-direction: column;
	}

	.wordmark a {
		white-space: nowrap;
		font-weight: var(--font-weight-bold);
		font-size: var(--font-size-lead);
		color: var(--color-band-text);
		text-decoration: none;
	}

	.edition {
		font-size: var(--font-size-small);
		color: var(--color-band-text);
	}

	/*
	 * The controls at the right sit in one row: the strip of page tools, then
	 * Settings and sign-in. The More menu's contents join that row on wide
	 * screens (display: contents overrides the popover's hidden state), and
	 * the More button is not shown.
	 */
	.masthead-controls {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: flex-end;
		gap: var(--space-1);
		margin-left: auto;
	}

	/* The page's tools joined in one strip, as tall and as dark as the search box at rest. */
	.page-strip {
		display: flex;
		align-items: center;
		margin-right: var(--space-1);
		border-radius: var(--radius-control);
		background: var(--color-band-inset);
	}

	.page-strip :global(.masthead-button) {
		min-height: 2.5rem;
	}

	/* The names beside the icons, and the rules between groups, show only in the phone's More menu. */
	.masthead-more :global(.masthead-button-name),
	.menu-rule {
		display: none;
	}

	.masthead-more {
		display: contents;
		/*
		 * The browser's popover styles set their own colors and a fixed position;
		 * keep the band's colors and the row's flow (axe reads the position too).
		 */
		position: static;
		color: inherit;
		background: none;
	}

	.more-button {
		display: none;
	}

	/*
	 * Phones: one row with the name, search and More. More opens a menu under
	 * its right edge, in the page's colors, with a row for each control: its
	 * icon and its name (project files design/header-icons/3-phone.png).
	 */
	@media (max-width: 40rem) {
		.masthead-row {
			flex-wrap: nowrap;
			gap: var(--space-2);
		}

		/* With larger text the name takes a second line, so More, which holds the settings, stays on the screen. */
		.wordmark {
			min-width: 0;
		}

		.wordmark a {
			white-space: normal;
			line-height: 1.2;
			font-size: var(--font-size-body);
		}

		.masthead-controls {
			flex: none;
			flex-wrap: nowrap;
		}

		.more-button {
			display: inline-grid;
			place-items: center;
			min-width: var(--layout-target-minimum);
			min-height: var(--layout-target-minimum);
			padding: 0;
			border: 0;
			border-radius: var(--radius-control);
			background: none;
			color: var(--color-band-text);
			cursor: pointer;
		}

		.more-button:hover {
			background: color-mix(in srgb, currentColor 14%, transparent);
		}

		/* While the menu is open, More shows in the band's colors reversed, as the other open buttons do. */
		.more-button:has(+ .masthead-more:popover-open) {
			background: var(--color-band-text);
			color: var(--color-band);
		}

		.page-controls-row {
			display: none;
		}

		/* The controls of a person who can work on the page keep the band's colors, as the menu's top. */
		.page-controls-panel {
			display: contents;
		}

		.page-controls-panel :global(.page-controls) {
			--focus-ring: var(--color-focus-ring-on-band);
			flex: none;
			margin: calc(-1 * var(--space-2)) calc(-1 * var(--space-2)) var(--space-2);
			padding: var(--space-3) var(--space-2);
			border-bottom: 0;
			background: var(--color-band);
		}

		.masthead-more:not(:popover-open) {
			display: none;
		}

		.masthead-more:popover-open {
			--focus-ring: var(--color-focus-ring);
			display: flex;
			flex-direction: column;
			box-sizing: border-box;
			position: fixed;
			/* Just under the one-row masthead (about 3.25rem tall). */
			inset: 3.5rem var(--space-2) auto auto;
			width: 16.25rem;
			max-width: calc(100vw - 2 * var(--space-2));
			max-height: calc(100dvh - 4rem);
			overflow-y: auto;
			margin: 0;
			padding: var(--space-2);
			border: 1px solid var(--color-control-border);
			border-radius: var(--radius-panel);
			background: var(--color-surface-raised);
			color: var(--color-ink);
			box-shadow: 0 var(--space-2) var(--space-5) var(--color-menu-shadow);
			/* Tab follows the rows as they show, where the browser can (the strip's tools are in another order on wide screens). */
			reading-flow: flex-visual;
		}

		.page-strip {
			display: contents;
		}

		.masthead-more :global(.masthead-button) {
			display: flex;
			flex: none;
			align-items: center;
			justify-content: flex-start;
			gap: var(--space-3);
			box-sizing: border-box;
			width: 100%;
			min-height: var(--layout-target-minimum);
			padding: 0 var(--space-3);
			border-radius: var(--radius-control);
			color: var(--color-ink);
			font: inherit;
			text-align: left;
			text-decoration: none;
		}

		.masthead-more :global(.masthead-button > svg) {
			flex: none;
			color: var(--color-ink-muted);
		}

		.masthead-more :global(.masthead-button:focus-visible) {
			outline-offset: -3px;
		}

		.masthead-more :global(.masthead-button-name) {
			display: inline;
		}

		/* A page saved on this device; the star and the bell show their own state by filling and ringing. */
		.masthead-more :global(.save-offline[aria-pressed='true']) {
			background: var(--color-selection);
		}

		.menu-rule {
			display: block;
			flex: none;
			width: 100%;
			margin: var(--space-2) 0;
			border: 0;
			border-top: 1px solid var(--color-line);
		}

		/* The page's tools first, Cite before Print, then Request a Change with Settings, then sign-in. */
		.page-strip :global(.print-button),
		.page-strip :global(.download),
		.page-strip > :global(.download-button) {
			order: 1;
		}

		.after-download {
			order: 2;
		}

		.page-strip :global(.request-change-button) {
			order: 3;
		}

		.page-strip ~ :global(*) {
			order: 4;
		}

		/*
		 * While Cite, Download, Settings or sign-in is open over the menu, the
		 * rows behind it are not seen or pressed.
		 */
		.masthead-more:popover-open:has(:global([aria-expanded='true'])),
		.masthead-more:popover-open:has(:global([popover]:popover-open)) {
			border-color: transparent;
			background: none;
			box-shadow: none;
		}

		.masthead-more:has(:global([aria-expanded='true'])) :is(:global(.masthead-button), :global(.page-controls), .menu-rule),
		.masthead-more:has(:global([popover]:popover-open)) :is(:global(.masthead-button), :global(.page-controls), .menu-rule) {
			opacity: 0;
			pointer-events: none;
		}
	}

	/* On paper the band is not filled, so the site's name prints in ink. */
	@media print {
		.masthead,
		.wordmark a,
		.edition {
			background: none;
			color: var(--color-ink);
		}
	}
</style>
