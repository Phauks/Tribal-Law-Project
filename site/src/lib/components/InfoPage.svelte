<!--
	@component
	The one page layout for an item on the site, as a wiki's article with its
	infobox (Trevor, Nov. 24, 2026: "We should create and use a generalized
	wiki info page for all items"). It puts together the parts every item page
	shares, so a person, a court, a case or an office reads alike: the
	breadcrumbs, the title with any other names and a one-line lead, a status
	badge, Key facts (a picture with its credit, then the key facts, each
	with its source markers), the page's own sections, and References.

	It builds on RecordPage, which lays the parts out (site/DESIGN.md, "Record
	pages"); a page with needs of its own, such as a nation's map, can still use
	RecordPage directly.

	Use:
	<InfoPage title={data.name} lead={data.summary} picture={data.portrait} glance={data.glance} sources={data.sources} {trail}>
		<section aria-labelledby="cases"><h2 id="cases">Cases</h2>…</section>
	</InfoPage>
-->
<script lang="ts">
	import type { Snippet } from 'svelte';
	import { glancePanelMinimum, withoutRepeats, type InfoName, type InfoPicture } from '#lib/info-page.ts';
	import { imageViewerAttributes } from '#lib/image-viewer.ts';
	import Breadcrumbs from './Breadcrumbs.svelte';
	import CitationMarks from './CitationMarks.svelte';
	import FactGroups from './FactGroups.svelte';
	import GlancePanel from './GlancePanel.svelte';
	import RecordPage from './RecordPage.svelte';
	import SourceList from './SourceList.svelte';

	interface Props {
		title: string;
		/** One line under the title, such as "Chief Justice, 1801–1835". */
		lead?: string;
		names?: InfoName[];
		trail?: { label: string; href: string }[];
		/** The page's name at the end of the trail, when shorter than its title, such as "§ 5321". */
		crumb?: string;
		picture?: InfoPicture;
		// eslint-disable-next-line @typescript-eslint/no-explicit-any -- FactGroups' own type
		glance?: any[];
		/** Short panels under Key facts, such as contacts. */
		panels?: Snippet;
		/** More inside the Key facts panel, under the facts, such as a map, as on nation pages; on a phone it waits behind "Show all". */
		glanceMore?: Snippet;
		/** What glanceMore holds, for the phone's "Show all" button, such as "the map". */
		glanceMoreLabel?: string;
		/** A status badge beside the title, such as "Unverified". */
		status?: Snippet;
		/** A line under the lead, such as an executive order's place in its list with the orders before and after it. */
		pager?: Snippet;
		// eslint-disable-next-line @typescript-eslint/no-explicit-any -- SourceList's own type
		sources?: any[];
		children?: Snippet;
	}

	let { title: titleText, lead, names = [], trail, crumb, picture, glance = [], panels, glanceMore, glanceMoreLabel, status, pager, sources = [], children }: Props = $props();
	// The panel's picture snippet shares the prop's name.
	const pictureView = $derived(picture);
	// Key facts only where it earns its place (src/lib/info-page.ts): without
	// the facts the title and lead already say, and as a panel only with enough
	// facts or a picture or panel; fewer facts are label rows under the lead.
	const facts = $derived(withoutRepeats(glance, [titleText, lead, ...names.map((other) => other.name)]));
	const hasGlance = $derived(picture !== undefined || panels !== undefined || glanceMore !== undefined || facts.length >= glancePanelMinimum);
	// Too few for a panel, the facts are labeled rows under the lead, one for each, such as Type, Nation and Date (Trevor, Nov. 27, 2026, option C).
	// Under a citation the rows keep what the citation only implies, such as its date; a fact that is the citation itself is left out.
	const leadIsCitation = $derived(lead !== undefined && !/[.!?]$/.test(lead.trim()));
	const rowFacts = $derived(
		hasGlance
			? []
			: leadIsCitation
				? withoutRepeats(glance, [titleText, ...names.map((other) => other.name)]).filter((group: { items: { text: string }[] }) => !group.items.every((item) => item.text.trim() === lead?.trim()))
				: facts
	);
</script>

{#if trail}<Breadcrumbs {trail} current={crumb ?? titleText} />{/if}

<RecordPage glance={hasGlance ? glancePart : undefined} sources={sources.length > 0 ? sourcesPart : undefined}>
	{#snippet title()}<h1>{titleText}</h1>{/snippet}
	{#snippet introduction()}
		{#if names.length > 0}
			<p class="other-names">
				{#each names as other, index (other.name)}{#if index > 0}{'; '}{/if}<span lang={other.language ?? 'und'}><strong>{other.name}</strong></span>{#if other.note}<span class="muted">, {other.note}</span>{/if}<CitationMarks marks={other.citations ?? []} />{/each}
			</p>
		{/if}
		{#if lead}<p class="lead">{lead}</p>{/if}
		{#if rowFacts.length > 0}<div class="fact-rows"><FactGroups groups={rowFacts} /></div>{/if}
		{#if status}<div class="info-status">{@render status()}</div>{/if}
		{@render pager?.()}
	{/snippet}

	{@render children?.()}
</RecordPage>

{#snippet glancePart()}
	<GlancePanel facts={facts.length} more={glanceMore ? glanceMoreLabel : undefined}>
		{#snippet picture()}
			{#if pictureView}
				<figure class="info-picture">
					<a href={pictureView.src} {...imageViewerAttributes(pictureView.alt, { title: titleText, credit: pictureView.credit, original: pictureView.original })}>
						<img src={pictureView.src} alt={pictureView.alt} width={pictureView.width} height={pictureView.height} loading="lazy" decoding="async" />
					</a>
					{#if pictureView.credit}
						<figcaption class="small muted">{#if pictureView.original}<a href={pictureView.original}>{pictureView.credit}</a>{:else}{pictureView.credit}{/if}</figcaption>
					{/if}
				</figure>
			{/if}
		{/snippet}
		{#if facts.length > 0}<div class="facts"><FactGroups groups={facts} /></div>{/if}
		{#if glanceMore}<div class="glance-more" data-glance-more>{@render glanceMore()}</div>{/if}
	</GlancePanel>
	{@render panels?.()}
{/snippet}

{#snippet sourcesPart()}
	<SourceList {sources} />
{/snippet}

<style>
	.other-names {
		margin-top: calc(-1 * var(--space-2));
	}

	/* The facts too few for a panel: compact label rows, the label small and muted, the value in body type. */
	.fact-rows {
		margin-top: calc(-1 * var(--space-2));
	}

	.fact-rows :global(.summary-list) {
		grid-template-columns: max-content minmax(0, 1fr);
		column-gap: var(--space-4);
		margin: 0;
		border-top: 0;
	}

	.fact-rows :global(.summary-list > div > dt),
	.fact-rows :global(.summary-list > div > dd) {
		padding: var(--space-1) 0;
		border-bottom: 0;
	}

	.fact-rows :global(.summary-list > div > dt) {
		padding-top: 0.3em;
		color: var(--color-ink-muted);
		font-size: var(--font-size-small);
		font-weight: var(--font-weight-semibold);
		letter-spacing: 0.04em;
		text-transform: uppercase;
	}

	.glance-more {
		margin-top: var(--space-4);
	}

	.info-status {
		margin-top: var(--space-2);
	}

	.info-picture {
		margin: 0 0 var(--space-3);
		text-align: center;
	}

	.info-picture a:has(img) {
		display: block;
		width: fit-content;
		margin: 0 auto;
		border-radius: var(--radius-control);
		cursor: zoom-in;
	}

	.info-picture img {
		display: block;
		width: auto;
		height: auto;
		max-width: min(12rem, 100%);
		max-height: 15rem;
		border-radius: var(--radius-control);
	}

	.info-picture figcaption {
		margin-top: var(--space-2);
	}

	/* A source mark wide enough to be a full target whatever font draws it (axe-core target-size). */
	.facts :global(.summary-list .note-marker) {
		padding-left: 3px;
	}
</style>
