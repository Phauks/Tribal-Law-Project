<!--
	@component
	The Indian Claims Commission Homelands page (Trevor approved the mockups on Dec. 3, 2026, design/map-history-pages, screens 4 to 6): the land the Indian Claims Commission found each nation held, as the U.S. Geological Survey mapped it in 1978, on the site's one map with its controls floating on it (MapExplorer.svelte). One map of one year, so no timeline; no Layers button, and one switch in the key that lays the nations' land today under the findings. Choosing an area opens the Map page's homeland details with the nations today and the Commission's decisions that name them. Under the map, every area in a table, and References.

	The areas are findings in claims against the United States, not borders and not the nations' own accounts of their homelands, and the key says so.
-->
<script lang="ts">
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
	import type { MapDetails as MapDetailsType, MapDetailsLine } from '#lib/map-details.ts';
	import { landAreaPanel, type LandAreaRow } from '#lib/map-history.ts';
	import { sendProblem } from '#lib/problem-reports.ts';
	import { nationVerification } from '#lib/review-status.ts';
	import type { TableColumn, TableRow } from '#lib/tables/table-definition.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	const byArea = $derived(new Map(data.areas.map((area) => [area.area, area])));
	/** The Commission's decisions, a collection of their own. It has no list by nation yet, so the details link to the whole collection with the count of those that name the area's nations. */
	const decisionsPage = '/stats/indian-claims-commission';

	let tileMap = $state<ReturnType<typeof TileMap>>();
	let tileMapReady = $state(false);
	let mapShape = $state<'flat' | 'globe'>('globe');
	// The map draws the homelands; the key's switch lays the nations' land today under them (mockups 4 and 5).
	let layers = $state<TileMapLayers>({ lands: false, states: false, offices: false, regions: false, borders: false, routes: false, homelands: true, reservations1909: false, scan1909: false });
	let cessions = $state(false);
	let colorBy = $state('');
	let statesColor = $state('');
	let baseMap = $state<'map' | 'satellite' | 'terrain' | 'topographic'>('map');
	let year = $state<number | undefined>(undefined);

	/** What the details show: a homeland by its area number, or a land area of today. */
	let chosen = $state<{ kind: 'homeland'; area: number } | { kind: 'land'; anchor: string } | undefined>();

	/** Today's land areas, fetched the first time a reader chooses one (the Map page's own file). */
	let landRows = $state.raw<LandAreaRow[] | undefined>();
	let landLoading: Promise<void> | undefined;
	function loadLands(): Promise<void> {
		landLoading ??= fetch('/nations/map/land-areas.json')
			.then((response) => {
				if (!response.ok) throw new Error(`land-areas.json: ${response.status}`);
				return response.json() as Promise<{ rows: LandAreaRow[] }>;
			})
			.then((body) => {
				landRows = body.rows;
			})
			.catch((problem: unknown) => {
				sendProblem(problem, { code: 'homelands.lands' });
				landLoading = undefined;
			});
		return landLoading;
	}

	function homelandPanel(number: number): MapDetailsType | undefined {
		const area = byArea.get(number);
		if (!area) return undefined;
		const nations: MapDetailsLine =
			area.nations.length > 0
				? { label: area.nations.length === 1 ? 'Nation today' : 'Nations today', value: '', stacked: true, links: area.nations.map((nation) => ({ label: nation.name, href: `/nations/${nation.id}` })) }
				: { label: 'Nations today', value: area.note ?? 'None Identified' };
		return {
			kind: 'Homeland found by the Indian Claims Commission',
			title: area.named || `Area ${area.area}`,
			lines: [
				{ label: 'What this is', value: 'The land the Commission found this nation held, in its claim against the United States.' },
				{ label: 'The nation’s own account', value: 'None Identified' },
				nations,
				area.decisions > 0 ? { label: 'Decisions', value: '', links: [{ label: 'Commission decisions', href: decisionsPage }], count: area.decisions } : { label: 'Decisions', value: 'None Identified' },
				{ label: 'Area on the map', value: String(area.area) },
				{ label: 'Source', value: 'Indian Land Areas Judicially Established, 1978 (U.S. Geological Survey, traced by the National Park Service)' }
			],
			table: true
		};
	}

	const panel = $derived<MapDetailsType | undefined>(
		chosen?.kind === 'homeland' ? homelandPanel(chosen.area) : chosen?.kind === 'land' ? landAreaPanel(chosen.anchor, landRows) : undefined
	);

	function chooseArea(number: number, options: { show?: boolean } = {}): void {
		chosen = { kind: 'homeland', area: number };
		const bounds = byArea.get(number)?.bounds;
		if (options.show && bounds) {
			const narrow = matchMedia('(max-width: 40rem)').matches;
			tileMap?.showBounds(bounds, narrow ? 24 : { top: 72, right: 360, bottom: 24, left: 300 });
		}
	}

	async function chooseLand(anchor: string): Promise<void> {
		await loadLands();
		chosen = { kind: 'land', anchor };
	}

	/** What the search finds: each area, by the peoples the 1978 map names and the nations today. */
	const searchChoices = $derived<SearchableChoice<string>[]>(
		data.areas.map((area) => ({
			value: String(area.area),
			label: area.named || `Area ${area.area}`,
			description: `Area ${area.area}`,
			keywords: area.nations.map((nation) => nation.name)
		}))
	);

	const columns: TableColumn[] = [
		{ key: 'area', header: 'Area', isRowHeader: true, sortable: true, searchable: true },
		{ key: 'named', header: 'Named on the 1978 map', sortable: true, searchable: true },
		{ key: 'nations', header: 'Nations today', sortable: true, searchable: true, custom: true },
		{ key: 'decisions', header: 'Decisions', sortable: true }
	];
	const rows = $derived<TableRow[]>(
		data.areas.map((area) => ({
			key: String(area.area),
			anchor: `area-${area.area}`,
			cells: {
				area: { text: String(area.area), sortValue: area.area },
				named: { text: area.named.split('; ').join(', ') || 'None Identified' },
				nations: { text: area.nations.map((nation) => nation.name).join('; ') || area.note || 'None Identified', values: area.nations.map((nation) => nation.name) },
				decisions: { text: area.decisions > 0 ? String(area.decisions) : 'None Identified', sortValue: area.decisions }
			}
		}))
	);
</script>

<svelte:head>
	<title>Indian Claims Commission Homelands · Nations · Tribal Law Project</title>
	<meta name="description" content="The land the Indian Claims Commission found each nation held, as the U.S. Geological Survey mapped it in 1978: every area on the map, with the nations today and the Commission's decisions." />
</svelte:head>

<Breadcrumbs trail={[{ label: 'Nations', href: '/nations' }]} current="Indian Claims Commission homelands" />

<div class="reading">
	<h1>Indian Claims Commission Homelands</h1>
	<p class="lead">The land the Indian Claims Commission found each nation held, as the U.S. Geological Survey mapped it in 1978.</p>
	<div class="status-badges">
		<ReviewStatus status={nationVerification(undefined)} description="Review by the nations:">
			<p><strong>Unverified.</strong> The nations named here have not reviewed this page yet, and the nations today were matched to the peoples the 1978 map names by this project, not by the Commission.</p>
		</ReviewStatus>
	</div>
</div>

<MapHistoryFrame ready={tileMapReady}>
	{#snippet map()}
		<TileMap
			bind:this={tileMap}
			view="lands"
			label="Homelands found by the Indian Claims Commission, as mapped in 1978"
			bind:shape={mapShape}
			layerSwitches={layers}
			onselect={(anchor) => void chooseLand(anchor)}
			onfeature={(feature: TileMapFeature) => {
				if (feature.kind === 'homeland') chooseArea(feature.area);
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
			first={1978}
			last={1978}
			marks={[]}
			timeline={false}
			searchLabel="Find a nation"
			layerList={false}
			places={searchChoices}
			onplace={(value) => chooseArea(Number(value), { show: true })}
			key={homelandKey}
			details={panel ? homelandDetails : undefined}
		/>
	{/snippet}
</MapHistoryFrame>

{#snippet homelandKey()}
	<MapHistoryKey lands={layers.lands ? {} : undefined} homelands>
		<label class="history-switch">
			<input
				type="checkbox"
				checked={layers.lands}
				onchange={(event) => {
					layers = { ...layers, lands: event.currentTarget.checked };
					if (!event.currentTarget.checked && chosen?.kind === 'land') chosen = undefined;
				}}
			/>
			<span>Show nations’ land today</span>
		</label>
		<p class="history-note">A finding of the Commission, not a border and not the nation’s own account of its homeland.</p>
	</MapHistoryKey>
{/snippet}

{#snippet homelandDetails()}
	{#if panel}
		<MapDetails details={panel} back={{ label: 'Close', onclick: () => (chosen = undefined) }} />
	{/if}
{/snippet}

<div class="history-below">
	<Collapsible heading="Areas" identifier="areas" count={data.areas.length}>
		<DataTable identifier="homeland-areas" label="Table: areas the Indian Claims Commission found" title="" count={false} filters download="indian-claims-commission-homelands" {columns} {rows} defaultSort={{ key: 'area', direction: 'ascending' }} {cell} />
	</Collapsible>
	<SourceList sources={data.sources} />
</div>

{#snippet cell(row: TableRow, column: TableColumn)}
	{@const area = byArea.get(Number(row.key))}
	{#if area && column.key === 'nations'}
		{#if area.nations.length === 0}
			{area.note ?? 'None Identified'}
		{:else}
			<span class="link-stack">
				{#each area.nations.slice(0, 3) as nation (nation.id)}<a href="/nations/{nation.id}">{nation.name}</a>{/each}
				{#if area.nations.length > 3}<span class="more">and {area.nations.length - 3} more</span>{/if}
			</span>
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

	.more {
		display: block;
		color: var(--color-ink-muted);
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
