<script lang="ts">
	// Outreach's left column, laid out as the inbox's (inbox/+layout.svelte;
	// design/outreach-redesign, approved by Trevor on Nov. 27, 2026): New
	// batch, the views with their counts, the templates with a + to write
	// one, and the do-not-email list and settings under a rule. On a phone
	// the views are a row of chips above the page and New batch is a floating
	// button; the templates and tools fold away under them.
	import { onMount, type Component } from 'svelte';
	import CountBadge from '#lib/components/CountBadge.svelte';
	import MailColumns from '#lib/components/MailColumns.svelte';
	import { page } from '$app/state';
	import Ban from '@lucide/svelte/icons/ban';
	import BellRing from '@lucide/svelte/icons/bell-ring';
	import CalendarClock from '@lucide/svelte/icons/calendar-clock';
	import CircleCheck from '@lucide/svelte/icons/circle-check';
	import FilePen from '@lucide/svelte/icons/file-pen';
	import FileText from '@lucide/svelte/icons/file-text';
	import Layers from '@lucide/svelte/icons/layers';
	import Plus from '@lucide/svelte/icons/plus';
	import Reply from '@lucide/svelte/icons/reply';
	import Send from '@lucide/svelte/icons/send';
	import Settings from '@lucide/svelte/icons/settings';
	import SquarePen from '@lucide/svelte/icons/square-pen';
	import { outreachBase as base, outreachViews, viewLink, type OutreachView } from './views.ts';
	import type { LayoutProps } from './$types';

	let { data, children }: LayoutProps = $props();

	const icons: Record<OutreachView, Component> = {
		all: Layers,
		sending: Send,
		scheduled: CalendarClock,
		drafts: FilePen,
		done: CircleCheck,
		replies: Reply,
		follow: BellRing
	};

	const onList = $derived(page.url.pathname === base);
	const currentView = $derived.by((): OutreachView | null => {
		if (onList) return (outreachViews.find((view) => view.key === page.url.searchParams.get('view'))?.key ?? 'all') as OutreachView;
		// A batch's own page belongs to the view it shows in.
		const stage = (page.data as { batch?: { stage?: string } }).batch?.stage;
		if (stage === 'sending' || stage === 'scheduled' || stage === 'done') return stage;
		if (stage === 'draft' || stage === 'paused') return stage === 'draft' ? 'drafts' : 'all';
		return null;
	});
	const countOf = (key: string | null): number => (key ? ((data.outreachCounts as Record<string, number>)[key] ?? 0) : 0);

	let open = $state(true);
	onMount(() => {
		// Folded on a phone, so the batches come first.
		if (window.matchMedia('(max-width: 49.99rem)').matches) open = false;
	});
</script>

<MailColumns bind:open chipsLabel="Outreach views" navLabel="Outreach" foldLabel="Templates and tools" writeHref={onList ? `${base}/new` : undefined} writeLabel="New batch">
	{#snippet chips()}
		{#each outreachViews as view (view.key)}
			{#if view.key !== 'follow' || countOf(view.count)}
				<li>
					<a href={viewLink(view.key)} aria-current={currentView === view.key ? 'page' : undefined}
						>{view.label}{#if countOf(view.count)}<span class="chip-count">{countOf(view.count)}</span>{/if}</a
					>
				</li>
			{/if}
		{/each}
	{/snippet}
	{#snippet nav()}
		<a class="button compose" href="{base}/new"><SquarePen size={18} aria-hidden="true" /> New batch</a>
		<ul class="nav-list views">
			{#each outreachViews as view (view.key)}
				{@const Icon = icons[view.key]}
				<li>
					<a href={viewLink(view.key)} aria-current={currentView === view.key ? 'page' : undefined}>
						<Icon size={18} aria-hidden="true" />
						<span class="name">{view.label}</span>
						{#if countOf(view.count)}<CountBadge count={countOf(view.count)} label={view.key === 'replies' ? 'unread' : view.key === 'follow' ? 'due' : 'batches'} />{/if}
					</a>
				</li>
			{/each}
		</ul>

		<div class="section-head">
			<h2>Templates</h2>
			<a class="icon-button small-icon" href="{base}/templates/new" aria-label="Write a template" title="Write a template"><Plus size={16} aria-hidden="true" /></a>
		</div>
		{#if data.outreachTemplates.length}
			<ul class="nav-list">
				{#each data.outreachTemplates as template (template.identifier)}
					<li>
						<a href="{base}/templates/{template.identifier}" aria-current={page.url.pathname === `${base}/templates/${template.identifier}` ? 'page' : undefined} title={template.name}>
							<FileText size={18} aria-hidden="true" />
							<span class="name">{template.name}</span>
							<span class="version">v{template.version}</span>
						</a>
					</li>
				{/each}
			</ul>
		{:else}
			<p class="empty small muted">No templates yet.</p>
		{/if}

		<ul class="nav-list tools">
			<li>
				<a href="{base}/do-not-email" aria-current={page.url.pathname === `${base}/do-not-email` ? 'page' : undefined}>
					<Ban size={18} aria-hidden="true" /><span class="name">Do-not-email list</span>
					{#if data.outreachCounts.doNotEmail}<CountBadge count={data.outreachCounts.doNotEmail} label="addresses" />{/if}
				</a>
			</li>
			<li>
				<a href="{base}/settings" aria-current={page.url.pathname === `${base}/settings` ? 'page' : undefined}>
					<Settings size={18} aria-hidden="true" /><span class="name">Outreach settings</span>
				</a>
			</li>
		</ul>
	{/snippet}
	{@render children()}
</MailColumns>

<style>
	.chip-count {
		margin-left: var(--space-1);
	}
	.version {
		font-size: var(--font-size-small);
		color: var(--color-ink-muted);
	}
</style>
