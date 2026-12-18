<!--
	@component
	The key of a map history page (Land Cessions, Indian Claims Commission Homelands, Reservations Over Time; mockups approved Dec. 3, 2026): the Map page's own key entries for the layers the page draws, then the page's one switch and its note (the children).
-->
<script lang="ts">
	import type { Snippet } from 'svelte';
	import { landAreaGroups } from '#lib/nations-map-drawing.ts';
	import { patternDefinitions, patternFor, shapeFor, shapePath } from '#lib/map-shapes.ts';

	let {
		lands,
		borders = false,
		cessions,
		homelands = false,
		reservations1909 = false,
		children
	}: {
		/** Nations' land, with the Census year shown when it is a past year's. */
		lands?: { year?: number };
		/** The states and territories of a past year. */
		borders?: boolean;
		/** Royce's cessions, with the timeline's year when it is on one, or the one cession the map draws alone. */
		cessions?: { year?: number; chosen?: string };
		homelands?: boolean;
		reservations1909?: boolean;
		/** The page's switch and note, under the entries. */
		children?: Snippet;
	} = $props();

	const landGroupShade: Record<string, number> = { federal: 4, state: 3, statistical: 2 };
</script>

{#if lands}
	<svg class="pattern-definitions" aria-hidden="true" focusable="false"><defs>{@html patternDefinitions()}</defs></svg>
{/if}
<ul class="history-key" aria-label="Key">
	{#if lands}
		{#each landAreaGroups as group (group.key)}
			{@const shade = landGroupShade[group.key] ?? 0}
			{@const shape = shapeFor(shade)}
			<li>
				{#if shape}
					<svg class="shape-swatch" viewBox="0 0 44 20" aria-hidden="true"><rect class="area-swatch" x="0.5" y="2.5" width="19" height="15" style:fill={patternFor(shade) ? `url(#area-pattern-${shade})` : `var(--color-map-class-${shade})`} /><path d={shapePath(shape, 33, 10, 6)} style:fill="var(--color-map-class-{shade})" /></svg>
				{:else}
					<span class="swatch" style:background="var(--color-map-class-{shade})" aria-hidden="true"></span>
				{/if}
				{group.label}{#if lands.year !== undefined}, {lands.year}{/if}
			</li>
		{/each}
	{/if}
	{#if borders}
		<li><span class="swatch border-state" aria-hidden="true"></span>State</li>
		<li><span class="swatch border-territory" aria-hidden="true"></span>Territory</li>
		<li><span class="swatch border-unorganized" aria-hidden="true"></span>Unorganized territory</li>
		<li><span class="swatch border-other" aria-hidden="true"></span>Claimed or shared, not U.S.</li>
	{/if}
	{#if cessions}
		{#if cessions.chosen}
			<li><span class="swatch cession-in" aria-hidden="true"></span>Royce cession {cessions.chosen}</li>
		{:else if cessions.year !== undefined}
			<li><span class="swatch cession-by" aria-hidden="true"></span>Ceded by {cessions.year}</li>
			<li><span class="swatch cession-in" aria-hidden="true"></span>Ceded in {cessions.year}</li>
		{:else}
			<li><span class="swatch cession-by" aria-hidden="true"></span>Land ceded to the United States</li>
		{/if}
	{/if}
	{#if homelands}
		<li><span class="swatch homeland" aria-hidden="true"></span>Homeland found by the Indian Claims Commission</li>
	{/if}
	{#if reservations1909}
		<li><span class="swatch reservation-1909" aria-hidden="true"></span>Reservation, 1909 map</li>
		<li><span class="swatch opened-1909" aria-hidden="true"></span>Opened, 1909 map</li>
		<li><span class="swatch small-1909" aria-hidden="true"></span>Small reservation, 1909 map</li>
	{/if}
</ul>
{@render children?.()}

<style>
	/* As the Map page's key (src/routes/nations/map/+page.svelte): one entry a line. */
	.history-key {
		display: grid;
		gap: 2px;
		margin: 0;
		padding: 0;
		list-style: none;
	}

	.history-key li {
		display: flex;
		align-items: center;
		gap: var(--space-2);
	}

	.pattern-definitions {
		position: absolute;
		width: 0;
		height: 0;
		overflow: hidden;
	}

	.swatch {
		display: inline-block;
		flex: none;
		width: 1.25rem;
		height: 1.25rem;
		border: 1px solid var(--color-control-border);
	}

	.shape-swatch {
		flex: none;
		width: 2.75rem;
		height: 1.25rem;
	}

	.shape-swatch .area-swatch {
		stroke: var(--color-control-border);
		stroke-width: 1;
	}

	.shape-swatch path {
		stroke: var(--color-ink);
		stroke-width: 1.2;
	}

	.swatch.border-state {
		background: var(--color-map-class-1);
	}

	.swatch.border-territory {
		background: var(--color-status-published-background);
	}

	.swatch.border-unorganized {
		background: var(--color-surface);
	}

	.swatch.border-other {
		background: var(--color-line);
	}

	.swatch.cession-by {
		background: color-mix(in srgb, var(--color-timeline-treaty) 30%, var(--color-paper));
		border: 1px solid var(--color-timeline-treaty);
	}

	.swatch.cession-in {
		background: color-mix(in srgb, var(--color-timeline-treaty) 75%, var(--color-paper));
		border: 1px solid var(--color-timeline-treaty);
	}

	.swatch.homeland {
		border: 2px dashed var(--color-status-draft-rule);
		background: color-mix(in srgb, var(--color-status-draft-rule) 18%, transparent);
	}

	/* The 1909 map's signs, as the map draws them (TileMap.svelte, addReservations1909). */
	.swatch.reservation-1909 {
		border: 1px solid var(--color-map-reservation-1909-line);
		background: var(--color-map-reservation-1909);
	}

	.swatch.opened-1909 {
		border: 1px solid var(--color-map-reservation-1909-line);
		background: repeating-linear-gradient(135deg, var(--color-map-reservation-1909) 0 1.5px, var(--color-paper) 1.5px 4.5px);
	}

	.swatch.small-1909 {
		width: 0.75rem;
		height: 0.75rem;
		margin-inline: 0.2rem;
		border: 1.5px solid var(--color-map-reservation-1909-line);
		border-radius: 50%;
		background: var(--color-map-reservation-1909);
	}

	/* The page's one switch, under a rule, and its note (map history pages mockups 4 and 7). */
	:global(.history-switch) {
		display: flex;
		align-items: center;
		gap: var(--space-2);
		margin: var(--space-2) 0 0;
		padding-top: var(--space-2);
		border-top: 1px solid var(--color-control-border);
		cursor: pointer;
	}

	:global(.history-switch input) {
		flex: none;
		width: 1.15rem;
		height: 1.15rem;
		margin: 0;
		accent-color: var(--color-action);
	}

	:global(.history-note) {
		max-width: 17rem;
		margin: var(--space-2) 0 0;
		color: var(--color-ink-muted);
		font-size: var(--font-size-small);
		line-height: 1.4;
	}
</style>
