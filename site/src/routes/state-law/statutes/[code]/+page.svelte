<!--
	@component
	A state's code (src/lib/server/state-codes.ts): its Indian law sections in
	the code's order, under their titles, parts and chapters, each heading the
	place a statute page's trail and "In …" line link to. A box finds a section
	by its number or by words in its heading; the side column's box on a
	statute's page sends its words here as ?find=. The titles with no Indian
	law close the page by name.
-->
<script lang="ts">
	import { onMount } from 'svelte';
	import Search from '@lucide/svelte/icons/search';
	import InfoPage from '#lib/components/InfoPage.svelte';
	import StatusTag from '#lib/components/code/StatusTag.svelte';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	let query = $state('');
	onMount(() => {
		const asked = new URL(location.href).searchParams.get('find');
		if (asked) query = asked;
	});

	const words = $derived(
		query
			.toLowerCase()
			.replace(/§/g, '')
			.split(/\s+/)
			.filter((word) => word.length > 0)
	);
	const matches = (section: { label: string; heading: string }) =>
		words.length === 0 || words.every((word) => section.label.toLowerCase().replace(/§\s*/, '').startsWith(word) || section.heading.toLowerCase().includes(word));
	const groups = $derived(data.groups.map((group) => ({ ...group, sections: group.sections.filter(matches) })).filter((group) => group.sections.length > 0 || words.length === 0));
	const shownCount = $derived(groups.reduce((total, group) => total + group.sections.length, 0));
	const sections = (count: number) => `${count.toLocaleString('en-US')} Indian law ${count === 1 ? 'section' : 'sections'}`;
</script>

<svelte:head>
	<title>{data.code} · State law · Tribal Law Project</title>
	<meta name="description" content="{data.code}: its {sections(data.count)}, in the order of the code." />
</svelte:head>

<InfoPage title={data.code} trail={[{ label: 'State law', href: '/state-law' }, { label: 'Statutes', href: '/state-law/statutes' }]} crumb={data.code}>
	<p class="lead-line">
		<span>{data.author}, {data.edition}</span>
		<span>{sections(data.count)}</span>
		<span>{data.titles} {data.titles === 1 ? data.topKind[0] : data.topKind[1]}</span>
	</p>

	<form class="find" role="search" onsubmit={(event) => event.preventDefault()}>
		<label class="visually-hidden" for="code-find">Find a section</label>
		<Search size={16} aria-hidden="true" />
		<input id="code-find" type="search" placeholder="Find a section by number or words" bind:value={query} autocomplete="off" />
	</form>
	{#if words.length > 0 && shownCount === 0}<p class="muted">No Indian law section has that number or those words in its heading.</p>{/if}

	{#each groups as group (group.anchor)}
		{#if words.length === 0}
			{#each group.levels as level (level.anchor)}
				<h2 class="level" class:top={level.depth === 0} style:--depth={level.depth} id={level.anchor}>{level.label}</h2>
			{/each}
		{/if}
		<!-- A unit with no level printed above it is a heading of its own under the page's title, so no heading level is skipped. -->
		<svelte:element this={words.length === 0 && group.levels.length > 0 ? 'h3' : 'h2'} class="unit" style:--depth={group.levels.length} id={group.anchor}>{group.label}</svelte:element>
		<ul class="sections" style:--depth={group.levels.length}>
			{#each group.sections as section (section.link)}
				<li>
					<a href={section.link}>{section.label}</a>
					<span>{section.heading}{#if section.status !== 'in force'}{' '}<StatusTag status={section.status} />{/if}</span>
				</li>
			{/each}
		</ul>
	{/each}

	{#if words.length === 0 && data.others.length > 0}
		<h2 class="level top">{data.topKind[1][0].toUpperCase()}{data.topKind[1].slice(1)} with no Indian law sections</h2>
		<ul class="others muted">
			{#each data.others as other (other)}<li>{other}</li>{/each}
		</ul>
	{/if}
</InfoPage>

<style>
	.lead-line {
		display: flex;
		flex-wrap: wrap;
		gap: 0.25rem 1rem;
		margin: 0 0 1rem;
		color: var(--color-ink-muted);
	}

	.find {
		display: flex;
		align-items: center;
		gap: 0.5rem;
		max-width: 32rem;
		margin: 0 0 1.5rem;
		padding: 0.5rem 0.75rem;
		border: 1px solid var(--color-line-strong, var(--color-line));
		border-radius: 8px;
		background: var(--color-surface-raised);
	}

	.find input {
		flex: 1;
		border: 0;
		background: transparent;
		color: inherit;
		font: inherit;
	}

	.find input:focus {
		outline: none;
	}

	.find:focus-within {
		outline: 2px solid var(--color-link);
		outline-offset: 2px;
	}

	.level,
	.unit {
		margin: 1.25rem 0 0.4rem calc(var(--depth, 0) * 1.25rem);
		scroll-margin-top: 4.5rem;
	}

	.level {
		font-size: 1.05rem;
	}

	.level.top {
		margin-top: 2rem;
		font-size: 1.25rem;
	}

	.unit {
		font-size: 1rem;
	}

	.sections {
		list-style: none;
		margin: 0 0 0.75rem calc(var(--depth, 0) * 1.25rem);
		padding: 0;
	}

	.sections li {
		display: grid;
		grid-template-columns: minmax(6.5rem, max-content) 1fr;
		gap: 0 0.75rem;
		padding: 0.2rem 0;
	}

	.others {
		columns: 2 18rem;
		padding-left: 1.25rem;
	}
</style>
