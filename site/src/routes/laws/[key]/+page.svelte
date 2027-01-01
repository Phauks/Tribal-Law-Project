<!--
	@component
	One federal law's, treaty's or executive order's page
	(src/lib/server/law-pages.ts), on the site's one item layout: the law's
	kind, date and citation Key facts (with an order's number and President,
	and the nations whose pages cite it), its box's parts as sections, the
	accounts of its impact, where to read it, the text this site keeps of it,
	and where this site cites it.
-->
<script lang="ts">
	import CitingCases from '#lib/components/CitingCases.svelte';
	import Collapsible from '#lib/components/Collapsible.svelte';
	import ImpactAccounts from '#lib/components/ImpactAccounts.svelte';
	import InfoPage from '#lib/components/InfoPage.svelte';
	import RecordBoxSections from '#lib/components/RecordBoxSections.svelte';
	import DocumentText from '#lib/components/DocumentText.svelte';
	import StubBadge from '#lib/components/StubBadge.svelte';
	import TileMap from '#lib/components/TileMap.svelte';
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import CodeContents from '#lib/components/code/CodeContents.svelte';
	import CodePager from '#lib/components/code/CodePager.svelte';
	import StatusTag from '#lib/components/code/StatusTag.svelte';
	import { nameWithCitation } from '#lib/name-with-citation.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	// A law's trail runs through its collection (design/visitor-review); an order's also through the list it was found in, and ends with its number (mockup C2-order).
	const browsed = $derived(data.browsed);
	const trail = $derived(
		browsed
			? [{ label: browsed.section.label, href: browsed.section.href }, { label: browsed.collection.crumb, href: browsed.collection.path }, ...(browsed.place?.focus ? [browsed.place.focus] : [])]
			: (data.trail ?? [data.kind === 'state-statute' || data.kind === 'state-regulation' || data.kind === 'state-agency-document' ? { label: 'State law', href: '/state-law' } : { label: 'Federal law', href: '/laws' }])
	);
	const crumb = $derived(browsed && data.kind === 'executive-order' ? (/No\. [\w-]+/.exec(data.citation)?.[0] ?? data.name) : data.statute ? data.statute.crumb : data.chapter ? data.name.split('.')[0] : undefined);
	const relevanceLabels = { core: 'Core', incidental: 'Incidental' } as const;

	const related = $derived(
		data.essays.length + data.nations.length + data.treatySigners.length + data.enacted.length + data.legislativeHistory.length + (data.otherTreaties?.total ?? 0) + (data.citingCases?.total ?? 0) + data.cessions.length
	);

	// A date fits beside the place in the list on a phone; a report's number or a title does not.
	const longPager = $derived([browsed?.place?.previous, browsed?.place?.next].some((neighbor) => (neighbor?.label.length ?? 0) > 16));

	/** Past this many, the nation pages wait behind a summary line. */
	const longList = 12;
</script>

{#snippet nationList()}
	{#each data.nations as nation (nation.id)}
		<p><a href="/nations/{nation.id}">{nation.name}</a>{#if nation.what.length > 0}<span class="muted">&nbsp;› {nation.what.join('; ')}</span>{/if}</p>
	{/each}
{/snippet}

{#snippet enactedList()}
	{#each data.enacted as section (section.link)}
		<p><a href={section.link}>{section.label}</a><span class="muted">&nbsp;› {section.heading}</span></p>
	{/each}
{/snippet}

{#snippet sectionRow(section: NonNullable<typeof data.sections>['inForce'][number])}
	<div>
		<dt id={section.anchor}>{#if section.link}<a href={section.link}>{section.label}</a>{:else}{section.label}{/if}</dt>
		<dd>{section.heading}{#if section.act}<span class="muted">&nbsp;› {#if section.act.link}<a href={section.act.link}>{section.act.name}</a>{:else}{section.act.name}{/if}</span>{/if}</dd>
	</div>
{/snippet}

<svelte:head>
	<title>{nameWithCitation(data.name, data.citation)} · Laws · Tribal Law Project</title>
	<meta name="description" content="{nameWithCitation(data.name, data.citation)}: what it did, the accounts of its impact and where to read it." />
</svelte:head>

<!-- The land a treaty ceded, drawn under Key facts (Trevor, 2026-11-26, historic maps mockup 7). Key facts' Land ceded row says the same in words. -->
{#snippet cededMap()}
	{#if data.landCeded}
		<!-- The frame shows from the start: while the map starts it says it is loading, and if it cannot start it says so, with Try again (Trevor, 2026-11-27). -->
		<div class="ceded-map no-print">
			<TileMap
				view="lands"
				label="Land ceded by {data.name}"
				data={data.landCeded.map}
				opening={data.landCeded.bounds}
				cessionsShown={data.landCeded.royce}
				cessionsAlways
			/>
		</div>
	{/if}
{/snippet}

{#if data.statute}
	<!-- A state statute placed in its code (src/lib/server/state-codes.ts; design/state-statute-outline, approved Dec. 18, 2026): the layout of a Title 25 section's page. -->
	{@const statute = data.statute}
	<InfoPage title={data.name} sources={data.sources} {trail} {crumb}>
		<p class="section-lead">
			<span>{data.citation}</span>
			<StatusTag status={statute.status} />
			{#if statute.relevance}<span class="relevance-tag relevance-{statute.relevance}">Indian law: {relevanceLabels[statute.relevance]}</span>{/if}
		</p>
		<p class="placed muted">In {#each statute.placed as level, index (level.link)}{#if index > 0}{' › '}{/if}<a href={level.link}>{level.label}</a>{/each}</p>

		<CodePager previous={statute.previous} next={statute.next} look="line" />

		<RecordBoxSections sections={data.boxSections} />
		<ImpactAccounts accounts={data.accounts} />

		<DocumentText file={data.text} identifier="law-text" name={data.name} citation={data.citation} subsections references={data.statute.references} />

		{#if data.readingHtml}
			<Collapsible heading="Where to read it" identifier="where-to-read" count={data.readingCount}>
				<!-- eslint-disable-next-line svelte/no-at-html-tags -- built from the law's own record -->
				<p class="law-reading">{@html data.readingHtml}</p>
			</Collapsible>
		{/if}

		{#if data.essays.length + data.nations.length > 0}
			<Collapsible heading="On this site" identifier="on-this-site" count={data.essays.length + data.nations.length}>
				<dl class="summary-list">
					{#if data.nations.length > 0}
						<div>
							<dt>Nation pages</dt>
							<dd>{@render nationList()}</dd>
						</div>
					{/if}
					{#if data.essays.length > 0}
						<div>
							<dt>Essays</dt>
							<dd>
								{#each data.essays as essay (essay.link)}
									<p><a href={essay.link}>{essay.title}</a>{#if essay.where}<span class="muted">&nbsp;› {essay.where}</span>{/if}</p>
								{/each}
							</dd>
						</div>
					{/if}
				</dl>
			</Collapsible>
		{/if}

		<CodePager previous={statute.previous} next={statute.next} />
	</InfoPage>
{:else}
<InfoPage title={data.name} lead={data.citation} glance={data.glance} panels={data.landCeded ? cededMap : undefined} sources={data.sources} {trail} {crumb} pager={browsed?.place ? pager : undefined} status={data.stub ? stubStatus : undefined}>
	{#if data.fullTitle}<p class="full-title muted">{data.fullTitle}</p>{/if}

	{#if data.chapter}
		<!-- A chapter of Title 25: the chapters before and after, then its contents (src/lib/server/code-outline.ts; design/title-25-navigation, option A). -->
		{@const subchapters = data.chapter.contents.filter((group) => group.label && !group.part).length}
		<p class="chapter-counts muted">
			{#if subchapters > 0}<span>{subchapters} subchapters</span>{/if}
			<span>{data.chapter.inForce.toLocaleString('en-US')} sections in force{#if data.chapter.notInForce > 0}, {data.chapter.notInForce.toLocaleString('en-US')} repealed, moved or omitted{/if}</span>
		</p>
		<CodePager previous={data.chapter.previous} next={data.chapter.next} look="line" line="heading" />
		<Collapsible heading="Contents" identifier="contents" count={data.chapter.inForce}>
			<CodeContents groups={data.chapter.contents} />
		</Collapsible>
	{/if}

	<RecordBoxSections sections={data.boxSections} />

	<ImpactAccounts accounts={data.accounts} />

	<!-- The copy of the text this site keeps, in the one card every document page shows (DocumentText.svelte); "None Identified" without one. -->
	<DocumentText file={data.text} identifier="law-text" name={data.name} citation={data.citation} signers={data.signers} />

	<!-- What else this site has on the law, right after its text (design/visitor-review). -->
	{#if related > 0}
		<Collapsible heading="On this site" identifier="on-this-site" count={related}>
			<dl class="summary-list">
				{#if data.enacted.length > 0}
					<div>
						<dt>United States Code</dt>
						<dd>
							{#if data.enacted.length > longList}
								<details>
									<summary>{data.enacted.length.toLocaleString('en-US')} sections of Title 25</summary>
									{@render enactedList()}
								</details>
							{:else}
								{@render enactedList()}
							{/if}
						</dd>
					</div>
				{/if}
				{#if data.legislativeHistory.length > 0}
					<div>
						<dt>Legislative history</dt>
						<dd>
							{#each data.legislativeHistory as document (document.link)}
								<p><a href={document.link}>{document.name}</a><span class="muted">&nbsp;› {document.detail}</span></p>
							{/each}
						</dd>
					</div>
				{/if}
				{#if data.nations.length > 0}
					<div>
						<dt>Nation pages</dt>
						<dd>
							{#if data.nations.length > longList}
								<details>
									<summary>{data.nations.length.toLocaleString('en-US')} nation pages</summary>
									{@render nationList()}
								</details>
							{:else}
								{@render nationList()}
							{/if}
						</dd>
					</div>
				{/if}
				{#if data.otherTreaties}
					<div>
						<dt>Other treaties</dt>
						<dd>
							{#each data.otherTreaties.treaties as treaty (treaty.link)}
								<p><a href={treaty.link}>{treaty.name}</a></p>
							{/each}
							{#if data.otherTreaties.list}<p><a href={data.otherTreaties.list}>{(data.otherTreaties.total - data.otherTreaties.treaties.length).toLocaleString('en-US')} more</a></p>{/if}
						</dd>
					</div>
				{/if}
				{#if data.citingCases}<CitingCases citing={data.citingCases} />{/if}
				{#if data.cessions.length > 0}
					<div>
						<dt>Land ceded</dt>
						<dd>
							{#each data.cessions as cession (cession.link)}
								<p><a href={cession.link}>{cession.name}</a></p>
							{/each}
						</dd>
					</div>
				{/if}
				{#if data.treatySigners.length > 0}
					<div>
						<dt>Signers</dt>
						<dd>
							{#each data.treatySigners as signer (signer.link)}
								<p><a href={signer.link}>{signer.name}</a>{#if signer.detail}<span class="muted">, for {signer.detail}</span>{/if}</p>
							{/each}
						</dd>
					</div>
				{/if}
				{#if data.essays.length > 0}
					<div>
						<dt>Essays</dt>
						<dd>
							{#each data.essays as essay (essay.link)}
								<p><a href={essay.link}>{essay.title}</a>{#if essay.where}<span class="muted">&nbsp;› {essay.where}</span>{/if}</p>
							{/each}
						</dd>
					</div>
				{/if}
			</dl>
		</Collapsible>
	{/if}

	{#if data.readingHtml}
		<Collapsible heading="Where to read it" identifier="where-to-read" count={data.readingCount}>
			<!-- eslint-disable-next-line svelte/no-at-html-tags -- built from the law's own record -->
			<p class="law-reading">{@html data.readingHtml}</p>
		</Collapsible>
	{/if}

	{#if data.sections}
		<Collapsible heading="Sections" identifier="sections" count={data.sections.inForce.length}>
			<dl class="summary-list section-list">
				{#each data.sections.inForce as section (section.anchor)}
					{@render sectionRow(section)}
				{/each}
			</dl>
			{#if data.sections.notInForce.length > 0}
				<details class="sections-gone">
					<summary>{data.sections.notInForce.length.toLocaleString('en-US')} repealed, transferred or omitted</summary>
					<dl class="summary-list section-list">
						{#each data.sections.notInForce as section (section.anchor)}
							{@render sectionRow(section)}
						{/each}
					</dl>
				</details>
			{/if}
		</Collapsible>
	{/if}

	{#if data.chapter}<CodePager previous={data.chapter.previous} next={data.chapter.next} />{/if}
</InfoPage>
{/if}

<!-- The laws before and after this one in its list, and its place there (mockup C2-order; design/visitor-review). -->
{#snippet pager()}
	{#if browsed?.place}
		<nav class="pager no-print" class:long={longPager} aria-label="{browsed.place.label}: previous and next">
			<span class="pager-side">{#if browsed.place.previous}<a href={browsed.place.previous.href} rel="prev"><ChevronLeft size={16} aria-hidden="true" /><span><span class="visually-hidden">Previous: </span>{browsed.place.previous.label}</span></a>{/if}</span>
			<span class="pager-place">{browsed.place.position.toLocaleString('en-US')} of {browsed.place.total.toLocaleString('en-US')} · {browsed.place.label}</span>
			<span class="pager-side next">{#if browsed.place.next}<a href={browsed.place.next.href} rel="next"><span><span class="visually-hidden">Next: </span>{browsed.place.next.label}</span><ChevronRight size={16} aria-hidden="true" /></a>{/if}</span>
		</nav>
	{/if}
{/snippet}

{#snippet stubStatus()}{#if data.stub}<StubBadge stub={data.stub} />{/if}{/snippet}

<style>
	/* The map takes its place once it has drawn, or once it says it could not load, so the page never shows an empty frame. */
	.ceded-map {
		margin-top: var(--space-3);
	}

	/* The ceded land is drawn only by the tiled map, which needs scripts; without them Key facts' Land ceded row says it in words. */
	:global(html:not([data-scripts='on'])) .ceded-map {
		display: none;
	}

	.full-title {
		margin-top: 0;
	}

	/* A state statute's lead: its citation, status and how it bears on Native nations (as a Title 25 section's page leads). */
	.section-lead {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 0.4rem 0.75rem;
		margin: 0.25rem 0 0.35rem;
		color: var(--color-ink-muted);
		font-size: 1.1rem;
	}

	.relevance-tag {
		display: inline-flex;
		align-items: center;
		border: 1px solid var(--color-control-border);
		border-radius: 999px;
		padding: 0.05rem 0.45rem;
		font-size: 0.75rem;
		font-weight: 600;
		white-space: nowrap;
	}

	.relevance-core {
		border-color: var(--color-action);
		color: var(--color-action);
	}

	.placed {
		margin: 0 0 0.75rem;
	}

	.placed a {
		color: inherit;
	}

	.chapter-counts {
		display: flex;
		flex-wrap: wrap;
		gap: 0.4rem 0.9rem;
		margin: 0 0 1rem;
	}

	.law-reading :global(.reading-list) {
		margin-top: 0;
		font-size: inherit;
	}

	.summary-list dd :global(p) {
		margin: 0;
	}

	/* The row a link from an Act's page lands on, below the sticky header. */
	.section-list dt {
		scroll-margin-top: 4.5rem;
	}

	/* Shaded for a moment, then not (src/lib/arrival-highlight.ts); without scripts, while the address points to it. */
	:global(:root:not([data-scripts='on'])) .section-list dt:target,
	:global(:root:not([data-scripts='on'])) .section-list dt:target + dd,
	.section-list dt:global([data-arrived]),
	.section-list dt:global([data-arrived]) + dd {
		background: var(--color-surface-raised);
	}

	.pager {
		display: grid;
		grid-template-columns: 1fr auto 1fr;
		align-items: center;
		gap: var(--space-3);
		margin: var(--space-3) 0;
		padding: var(--space-2) 0;
		border-top: 1px solid var(--color-line);
		border-bottom: 1px solid var(--color-line);
	}

	.pager a {
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
		white-space: nowrap;
	}

	/* A neighbor of the same date is named by its number or title, which wraps, and on a phone sits under the place. */
	.pager.long {
		grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
	}

	.pager.long a {
		white-space: normal;
	}

	@media (max-width: 40rem) {
		.pager.long {
			grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
			align-items: start;
			row-gap: var(--space-2);
		}

		.pager.long .pager-place {
			grid-row: 1;
			grid-column: 1 / -1;
		}
	}

	.pager :global(svg) {
		flex: none;
	}

	.pager-place {
		text-align: center;
		font-variant-numeric: tabular-nums;
	}

	.pager-side.next {
		text-align: right;
	}

	.sections-gone {
		margin-top: 1rem;
	}
</style>
