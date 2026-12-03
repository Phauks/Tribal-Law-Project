<!--
	@component
	The Reservations Over Time page (Trevor approved the mockups on Dec. 3, 2026, design/map-history-pages, screens 7 to 9): reservations as the Office of Indian Affairs mapped them in 1909, and as the Census Bureau has drawn them since 1990, on the site's one map with its controls floating on it (MapExplorer.svelte). The timeline steps from map to map: 1909, then each Census year, resting on Today. At 1909 the map draws the 1909 map's reservations over the borders of the time, and the key's one switch lays the scan of the map itself under them; at a Census year it draws the land areas of that year. No Layers button. Under the map, the maps in a table, and References.
-->
<script lang="ts">
	import ExternalLinkIcon from '@lucide/svelte/icons/external-link';
	import Breadcrumbs from '#lib/components/Breadcrumbs.svelte';
	import Collapsible from '#lib/components/Collapsible.svelte';
	import DataTable from '#lib/components/DataTable.svelte';
	import MapDetails from '#lib/components/MapDetails.svelte';
	import MapExplorer from '#lib/components/MapExplorer.svelte';
	import MapHistoryFrame from '#lib/components/MapHistoryFrame.svelte';
	import MapHistoryKey from '#lib/components/MapHistoryKey.svelte';
	import ReviewStatus from '#lib/components/ReviewStatus.svelte';
	import SourceList from '#lib/components/SourceList.svelte';
	import TileMap, { type TileMapFeature, type TileMapLayers } from '#lib/components/TileMap.svelte';
	import type { SearchableChoice } from '#lib/components/SearchableDropdown.svelte';
	import type { MapDetails as MapDetailsType } from '#lib/map-details.ts';
	import { borderPanel, landAreaPanel, reservation1909Panel } from '#lib/map-history.ts';
	import { nationVerification } from '#lib/review-status.ts';
	import type { TableColumn, TableRow } from '#lib/tables/table-definition.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	const names = $derived(new Map(data.nations.map((nation) => [nation.id, nation.name])));
	const first = 1909;
	/** The latest Census year is Today. */
	const last = $derived(data.censusYears[data.censusYears.length - 1] ?? new Date().getFullYear());
	/** The years with a map, which the timeline steps between. */
	const marks = $derived([first, ...data.censusYears]);

	let tileMap = $state<ReturnType<typeof TileMap>>();
	let tileMapReady = $state(false);
	let mapShape = $state<'flat' | 'globe'>('globe');
	/** The timeline's year; undefined is Today. The page opens on the 1909 map (mockup 7). */
	let year = $state<number | undefined>(1909);
	/** The key's switch: the scan of the 1909 map under its reservations (mockup 8). */
	let scanOn = $state(false);
	let layers = $state<TileMapLayers>({ lands: false, states: false, offices: false, regions: false, borders: true, routes: false, homelands: false, reservations1909: true, scan1909: false });
	let cessions = $state(false);
	let colorBy = $state('');
	let statesColor = $state('');
	let baseMap = $state<'map' | 'satellite' | 'terrain' | 'topographic'>('map');

	/** A year between two maps goes back to the earlier map, so the timeline steps from map to map (mockup notes). */
	$effect(() => {
		if (year === undefined || marks.includes(year)) return;
		const earlier = marks.filter((value) => value < (year ?? last));
		year = earlier[earlier.length - 1] ?? first;
	});

	/** The layers follow the year: the 1909 map at 1909, the Census Bureau's land areas after, and the borders of the time in any past year. */
	const at1909 = $derived(year === first);
	$effect(() => {
		const wanted = { lands: !at1909, borders: year !== undefined, reservations1909: at1909, scan1909: at1909 && scanOn };
		if (wanted.lands !== layers.lands || wanted.borders !== layers.borders || wanted.reservations1909 !== layers.reservations1909 || wanted.scan1909 !== layers.scan1909) layers = { ...layers, ...wanted };
	});

	/** What the details show: a 1909 reservation, a land area of today, or a nation. */
	let chosen = $state<{ kind: 'reservation1909'; feature: Extract<TileMapFeature, { kind: 'reservation1909' }> } | { kind: 'border'; feature: Extract<TileMapFeature, { kind: 'border' }> } | { kind: 'land'; anchor: string } | undefined>();
	const panel = $derived<MapDetailsType | undefined>(
		chosen?.kind === 'reservation1909'
			? reservation1909Panel(chosen.feature, (id) => names.get(id))
			: chosen?.kind === 'border'
				? borderPanel(chosen.feature, year)
				: chosen?.kind === 'land'
					? landAreaPanel(chosen.anchor, data.lands, names)
					: undefined
	);
	// A 1909 reservation's details close when the timeline leaves 1909, and a land area's when it goes back to 1909.
	$effect(() => {
		if ((chosen?.kind === 'reservation1909' && !at1909) || (chosen?.kind === 'land' && at1909) || (chosen?.kind === 'border' && year === undefined)) chosen = undefined;
	});

	/** What the search finds: each nation, then each land area of today. */
	const searchChoices = $derived<SearchableChoice<string>[]>([
		...data.nations.map((nation) => ({ value: `nation:${nation.id}`, label: nation.name, group: 'Nations' })),
		...data.lands.map((land) => ({ value: `land:${land.anchor}`, label: land.name, description: land.kindLabel, group: 'Reservations and land areas', keywords: land.nations.map((nation) => nation.name) }))
	]);

	function find(value: string): void {
		const narrow = matchMedia('(max-width: 40rem)').matches;
		const padding = narrow ? 24 : { top: 72, right: 360, bottom: 120, left: 300 };
		if (value.startsWith('nation:')) {
			const id = value.slice('nation:'.length);
			if (at1909) year = undefined;
			chosen = { kind: 'land', anchor: `/nations/${id}` };
			tileMap?.showNation(id, padding);
		} else if (value.startsWith('land:')) {
			const anchor = value.slice('land:'.length);
			if (at1909) year = undefined;
			chosen = { kind: 'land', anchor };
			const held = data.lands.find((land) => land.anchor === anchor)?.nations[0];
			if (held) tileMap?.showNation(held.id, padding);
		}
	}

	const columns: TableColumn[] = [
		{ key: 'year', header: 'Year', isRowHeader: true, sortable: true },
		{ key: 'map', header: 'Map', sortable: true, searchable: true },
		{ key: 'madeBy', header: 'Made by', sortable: true, filterable: true },
		{ key: 'shows', header: 'What it shows', sortable: true },
		{ key: 'copy', header: 'Copy', custom: true, keepOutOfDownload: true }
	];
	const rows = $derived<TableRow[]>(
		data.maps.map((map) => ({
			key: String(map.year),
			anchor: `map-${map.year}`,
			cells: {
				year: { text: String(map.year), sortValue: map.year },
				map: { text: map.title, href: map.href },
				madeBy: { text: map.madeBy },
				shows: { text: map.shows },
				copy: { text: map.copies.map((copy) => copy.label).join(', ') || 'None Identified' }
			}
		}))
	);
	const byYear = $derived(new Map(data.maps.map((map) => [String(map.year), map])));
</script>

<svelte:head>
	<title>Reservations Over Time · Nations · Tribal Law Project</title>
	<meta name="description" content="Reservations as the Office of Indian Affairs mapped them in 1909, and as the Census Bureau has drawn them since 1990, on one map with a timeline from map to map." />
</svelte:head>

<Breadcrumbs trail={[{ label: 'Nations', href: '/nations' }]} current="Reservations over time" />

<div class="reading">
	<h1>Reservations Over Time</h1>
	<p class="lead">Reservations as the Office of Indian Affairs mapped them in 1909, and as the Census Bureau has drawn them since 1990.</p>
	<div class="status-badges">
		<ReviewStatus status={nationVerification(undefined)} description="Review by the nations:">
			<p><strong>Unverified.</strong> The nations named here have not reviewed this page yet.</p>
		</ReviewStatus>
	</div>
</div>

<MapHistoryFrame ready={tileMapReady}>
	{#snippet map()}
		<TileMap
			bind:this={tileMap}
			view="lands"
			label="Reservations on the 1909 map and the Census Bureau's land areas, 1990 to {last}"
			bind:shape={mapShape}
			{year}
			layerSwitches={layers}
			onselect={(anchor) => (chosen = { kind: 'land', anchor })}
			onfeature={(feature: TileMapFeature) => {
				if (feature.kind === 'reservation1909') chosen = { kind: 'reservation1909', feature };
				else if (feature.kind === 'border') chosen = { kind: 'border', feature };
			}}
			bind:baseMap
			onready={() => (tileMapReady = true)}
			onfail={() => (tileMapReady = false)}
		/>
	{/snippet}
	{#snippet explorer()}
		<MapExplorer
			bind:layers
			bind:cessions
			bind:colorBy
			colorChoices={[]}
			bind:statesColor
			statesColorChoices={[]}
			bind:baseMap
			bind:year
			{first}
			{last}
			{marks}
			ticks={[first, 1950, 1990, last]}
			thinMarks={false}
			yearTurnsOnBorders={false}
			searchLabel="Find a nation or reservation"
			layerList={false}
			places={searchChoices}
			onplace={find}
			key={reservationKey}
			details={panel ? reservationDetails : undefined}
		/>
	{/snippet}
</MapHistoryFrame>

{#snippet reservationKey()}
	<MapHistoryKey lands={at1909 ? undefined : { year: year !== undefined && year < last ? year : undefined }} borders={year !== undefined} reservations1909={at1909}>
		{#if at1909}
			<label class="history-switch">
				<input type="checkbox" bind:checked={scanOn} />
				<span>Show the original 1909 map</span>
			</label>
		{/if}
		<p class="history-note">The year bar steps from map to map. No map between 1909 and 1990 is drawn yet.</p>
	</MapHistoryKey>
{/snippet}

{#snippet reservationDetails()}
	{#if panel}
		<MapDetails
			details={panel}
			back={{
				label: 'Close',
				onclick: () => {
					chosen = undefined;
					tileMap?.clearFound();
				}
			}}
		/>
	{/if}
{/snippet}

<div class="history-below">
	<Collapsible heading="Maps" identifier="maps" count={data.maps.length}>
		<DataTable identifier="reservation-maps" label="Table: maps of reservations" title="" count={false} filters download="reservations-over-time" {columns} {rows} defaultSort={{ key: 'year', direction: 'ascending' }} {cell} />
	</Collapsible>
	<SourceList sources={data.sources} />
</div>

{#snippet cell(row: TableRow, column: TableColumn)}
	{@const map = byYear.get(row.key)}
	{#if map && column.key === 'copy'}
		{#if map.copies.length === 0}
			None Identified
		{:else}
			<span class="link-stack">{#each map.copies as copy (copy.href)}{#if copy.external}<a href={copy.href} target="_blank" rel="noopener noreferrer">{copy.label}<ExternalLinkIcon class="external-icon" aria-label="(opens in a new tab)" size={14} /></a>{:else}<a href={copy.href}>{copy.label}</a>{/if}{/each}</span>
		{/if}
	{/if}
{/snippet}

<style>
	.lead {
		margin: var(--space-1) 0 var(--space-3);
		max-width: none;
	}

	.history-below {
		margin-top: var(--space-4);
	}

	/* Several links in one cell, one to a line, each a full touch target (WCAG 2.2, 2.5.8). */
	.link-stack {
		display: flex;
		flex-direction: column;
		align-items: flex-start;
	}

	.link-stack > :global(*) {
		min-height: 1.5rem;
		line-height: 1.5rem;
	}
</style>
