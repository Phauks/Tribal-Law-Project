<!--
	A language's page (src/lib/server/languages.ts): its other names, Key facts,
	the nations whose records name it, a map of them, its dialects, related
	languages and the grammars and dictionaries Glottolog lists. Mockup v2,
	approved by Trevor on Nov. 27, 2026. Tightened on Dec. 18, 2026 (project
	files design/language-page-layout/): the map sits in Key facts, as on
	nation pages; the sections start beside Key facts; "Where to learn it"
	lists language programs; and each grammar or dictionary says where a copy
	can be found, since the site holds none.
-->
<script lang="ts">
	import CitationMarks from '#lib/components/CitationMarks.svelte';
	import Collapsible from '#lib/components/Collapsible.svelte';
	import DataTable from '#lib/components/DataTable.svelte';
	import FactGroups from '#lib/components/FactGroups.svelte';
	import InfoPage from '#lib/components/InfoPage.svelte';
	import NationMap from '#lib/components/NationMap.svelte';
	import { noneIdentified } from '#lib/search-status.ts';
	import type { TableColumn, TableRow } from '#lib/tables/table-definition.ts';
	import type { PageProps } from './$types';

	let { data, params }: PageProps = $props();
	const columns: TableColumn[] = [
		{ key: 'nation', header: 'Nation', isRowHeader: true, sortable: true, searchable: true, custom: true },
		{ key: 'name', header: 'Name in the record', sortable: true, searchable: true, custom: true }
	];
	const rows: TableRow[] = $derived(
		data.rows.map((row) => ({
			key: row.key,
			cells: {
				nation: { text: row.nation, href: `/nations/${row.id}` },
				name: { text: row.name }
			}
		}))
	);
	const marks = $derived(new Map(data.rows.map((row) => [row.key, row.citations])));
	/** Who runs a program, when not the nation itself. */
	const runByNote: Record<string, string> = { 'tribal-college': 'tribal college', organization: 'organization' };
	const programColumns: TableColumn[] = [
		{ key: 'program', header: 'Program', isRowHeader: true, sortable: true, searchable: true, custom: true },
		{ key: 'nation', header: 'Run by', sortable: true, searchable: true, custom: true }
	];
	const programRows: TableRow[] = $derived(
		data.programs.map((program) => ({
			key: program.key,
			cells: { program: { text: program.name, href: program.link }, nation: { text: program.nation, href: `/nations/${program.id}` } }
		}))
	);
	const programs = $derived(new Map(data.programs.map((program) => [program.key, program])));
	const workColumns: TableColumn[] = [
		{ key: 'year', header: 'Year', sortable: true },
		{ key: 'work', header: 'Work', isRowHeader: true, sortable: true, searchable: true, custom: true },
		{ key: 'kind', header: 'Kind', sortable: true, filterable: true },
		{ key: 'pages', header: 'Pages', sortable: true },
		{ key: 'copy', header: 'Find a copy', custom: true }
	];
	/** A WorldCat search for the work by its title and first author's surname, which lists the libraries that hold it. */
	function librarySearch(title: string, author?: string): string {
		const surname = author?.split(/,| and /)[0].trim().split(/\s+/).pop() ?? '';
		return `https://search.worldcat.org/search?q=${encodeURIComponent(`${title} ${surname}`.trim())}`;
	}
	const workRows: TableRow[] = $derived(
		data.works.map((work) => ({
			key: work.glottolog_reference,
			cells: {
				year: { text: work.year ? String(work.year) : '' },
				work: { text: work.title },
				kind: { text: work.kind },
				pages: { text: work.pages ? String(work.pages) : '' },
				copy: { text: 'Libraries Glottolog' }
			}
		}))
	);
	const works = $derived(new Map(data.works.map((work) => [work.glottolog_reference, work])));
	const relatedColumns: TableColumn[] = [
		{ key: 'language', header: 'Language', isRowHeader: true, sortable: true, searchable: true, custom: true },
		{ key: 'nations', header: 'Nations', sortable: true }
	];
	const relatedRows: TableRow[] = $derived(
		data.related.map((language) => ({ key: language.tag, cells: { language: { text: language.name, href: `/languages/${language.tag}` }, nations: { text: String(language.nations) } } }))
	);
</script>

<svelte:head>
	<title>{data.title} · Languages · Tribal Law Project</title>
	<meta name="description" content="{data.title}: its language family, its codes and the Native nations whose records name it." />
</svelte:head>

<InfoPage
	title={data.title}
	names={data.names}
	glance={data.glance}
	sources={data.sources}
	glanceMore={data.map ? mapPart : undefined}
	glanceMoreLabel="the map"
	trail={[{ label: 'Nations', href: '/nations' }, { label: 'Languages', href: '/languages' }]}
>
	<Collapsible heading="Where to learn it" identifier="learn" count={data.programs.length}>
		{#if data.programs.length > 0}
			<DataTable identifier="language-programs" download="{params.code}-where-to-learn" label="Table: where to learn it" columns={programColumns} rows={programRows} defaultSort={{ key: 'program', direction: 'ascending' }} rowName={['program', 'programs']} searchLabel="Search programs">
				{#snippet cell(row: TableRow, column: TableColumn)}
					{@const program = programs.get(row.key)}
					{#if column.key === 'program'}
						<span class="marked"><a href={row.cells.program.href}>{row.cells.program.text}</a><CitationMarks marks={program?.citations} /></span>
					{:else if column.key === 'nation'}
						<a href={row.cells.nation.href}>{row.cells.nation.text}</a>{#if program?.runBy && runByNote[program.runBy]}<span class="muted">, {runByNote[program.runBy]}</span>{/if}
					{/if}
				{/snippet}
			</DataTable>
		{:else}
			<p class="muted">{noneIdentified.text}</p>
		{/if}
	</Collapsible>
	<Collapsible heading="Nations that name this language" identifier="nations-naming" count={data.count}>
		<DataTable identifier="language-nations" download="{params.code}-nations" label="Table: nations that name this language" {columns} {rows} defaultSort={{ key: 'nation', direction: 'ascending' }} rowName={['nation', 'nations']} searchLabel="Search nations">
			{#snippet cell(row: TableRow, column: TableColumn)}
				{#if column.key === 'nation'}
					<a href={row.cells.nation.href}>{row.cells.nation.text}</a>
				{:else if column.key === 'name'}
					<span class="marked">{row.cells.name.text}<CitationMarks marks={marks.get(row.key)} /></span>
				{/if}
			{/snippet}
		</DataTable>
	</Collapsible>
	<Collapsible heading={data.dialectsHeading} identifier="dialects" count={data.dialects.length}>
		{#if data.dialects.length > 0}
			<FactGroups groups={data.dialects.map((dialect) => ({ field: dialect.glottocode, label: dialect.name, items: [{ text: dialect.glottocode, link: `https://glottolog.org/resource/languoid/id/${dialect.glottocode}`, citations: dialect.citations }] }))} />
		{:else}
			<p class="muted">{noneIdentified.text}</p>
		{/if}
	</Collapsible>
	<Collapsible heading="Related languages" identifier="related" count={data.related.length}>
		{#if data.languageFamily}<p>Other languages of the <a href={data.languageFamily.href}>{data.languageFamily.name}</a> family that nations’ records name.</p>{/if}
		{#if data.related.length > 0}
			<DataTable identifier="related-languages" download="{params.code}-related-languages" label="Table: related languages" columns={relatedColumns} rows={relatedRows} defaultSort={{ key: 'language', direction: 'ascending' }} rowName={['language', 'languages']} searchLabel="Search languages">
				{#snippet cell(row: TableRow, column: TableColumn)}
					{#if column.key === 'language'}<a href={row.cells.language.href}>{row.cells.language.text}</a>{/if}
				{/snippet}
			</DataTable>
		{:else}
			<p class="muted">{noneIdentified.text}</p>
		{/if}
	</Collapsible>
	<Collapsible heading="Grammars and dictionaries" identifier="grammars" count={data.works.length}>
		{#if data.works.length === 0}
			<p class="muted">{noneIdentified.text}</p>
		{:else}
		<p class="muted">This site holds no copies of these works. Libraries searches WorldCat for libraries that hold each one; Glottolog opens its catalog entry.</p>
		<DataTable identifier="language-works" download="{params.code}-grammars-and-dictionaries" label="Table: grammars and dictionaries" columns={workColumns} rows={workRows} defaultSort={{ key: 'year', direction: 'descending' }} rowName={['work', 'works']} searchLabel="Search works">
			{#snippet cell(row: TableRow, column: TableColumn)}
				{@const work = works.get(row.key)}
				{#if column.key === 'work'}
					<span class="marked">{row.cells.work.text}<CitationMarks marks={work?.citations} /></span>{#if work?.author || work?.publisher}<br /><span class="muted small">{[work.author, work.publisher].filter(Boolean).join(', ')}</span>{/if}
				{:else if column.key === 'copy' && work}
					<span class="find-copy"><a href={librarySearch(work.title, work.author)}>Libraries</a><a href="https://glottolog.org/resource/reference/id/{work.glottolog_reference}">Glottolog</a></span>
				{/if}
			{/snippet}
		</DataTable>
		{/if}
	</Collapsible>
</InfoPage>

{#snippet mapPart()}
	{#if data.map}<NationMap map={data.map} nationName="the nations that name {data.title}" />{/if}
{/snippet}

<style>
	/*
	 * A row can cite several sources, so its markers sit side by side; each is
	 * a full 24 pixel target (WCAG 2.2, 2.5.8), as in the program cell on
	 * nation pages, so neighbors never crowd each other.
	 */
	.marked :global(.note-marker) {
		display: inline-block;
		min-width: 24px;
		min-height: 24px;
		line-height: 24px;
		text-align: center;
		vertical-align: top;
	}

	.marked > a {
		padding-block: 2px;
	}

	/* One link to a line, each a full 24 pixel target (WCAG 2.2, 2.5.8). */
	.find-copy {
		display: flex;
		flex-direction: column;
		white-space: nowrap;
	}

	.find-copy a {
		min-height: 24px;
		line-height: 24px;
	}
</style>
