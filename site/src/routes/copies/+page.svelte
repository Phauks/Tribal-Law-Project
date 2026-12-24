<script lang="ts">
	import FileDownload from '#lib/components/FileDownload.svelte';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const opinionGroups = $derived(data.groups.filter((group) => group.slug.startsWith('opinions-')));
	const federal = $derived(data.groups.filter((group) => !group.title.startsWith('Nations’') && !group.slug.startsWith('opinions-')));
	// Nations' documents by the first letter of the nation's name, and the named lists of nations' laws.
	const byLetter = (slug: string) => /^[a-z]$/.test(slug) || slug === 'other-nations';
	const nationGroups = $derived(data.groups.filter((group) => group.title.startsWith('Nations’') && byLetter(group.slug)));
	const nationLists = $derived(data.groups.filter((group) => group.title.startsWith('Nations’') && !byLetter(group.slug)));
</script>

<svelte:head>
	<title>Source documents · Tribal Law Project</title>
	<meta name="description" content="This site’s own copies of the documents it cites: federal documents, Tribal court opinions, and Native nations’ constitutions and laws." />
</svelte:head>

<div class="reading">
	<h1>Source documents</h1>
	<p class="lead">
		This site keeps its own copy of many documents it cites, so they open quickly and stay available if the site that published them moves or goes down. They include federal statutes and Federal Register notices, which anyone may share (17 U.S.C. § 105), Native nations’ constitutions and laws, and tribal court opinions.
	</p>
	<p>
		The address a document was published at is still the source cited. Most copies are byte for byte the file found there on the date shown. The others are this site’s own: court opinions, texts of state laws and treaties, texts read from scans, and PDFs made from Word and Excel files, each labeled on its page. Every copy has a SHA-256, and <a href="/verify">Verify File</a> checks a file against it in your browser. Journal articles, books and other works under copyright are not copied here.
	</p>
	<p>
		Tribal court opinions come from the Caselaw Access Project at Harvard Law School Library, which released them without restriction in 2024. Each opinion is shown as its own page made from the project’s copy, with the publisher’s headnotes removed, and links to that copy.
	</p>

	{#if data.total === 0}
		<p>No copies are listed yet.</p>
	{:else}
		<p>
			There are {data.total.toLocaleString('en-US')} copies: {(data.total - data.savedWebPages).toLocaleString('en-US')} documents and {data.savedWebPages.toLocaleString('en-US')} saved web pages. The lists below hold both.
		</p>
		<h2>Federal documents</h2>
		<ul>
			{#each federal as group (group.slug)}
				<li><a href="/copies/list/{group.slug}">{group.title}</a> ({group.count})</li>
			{/each}
		</ul>
		{#if opinionGroups.length > 0}
			<h2>Tribal court opinions</h2>
			<ul>
				{#each opinionGroups as group (group.slug)}
					<li><a href="/copies/list/{group.slug}">{group.title.replace('Tribal court opinions: ', '')}</a> ({group.count})</li>
				{/each}
			</ul>
		{/if}
		<h2>Nations’ constitutions and laws</h2>
		{#if nationLists.length > 0}
			<ul>
				{#each nationLists as group (group.slug)}
					<li><a href="/copies/list/{group.slug}">{group.title.replace('Nations’ ', '').replace(/^./, (first) => first.toUpperCase())}</a> ({group.count})</li>
				{/each}
			</ul>
		{/if}
		<ul class="letters">
			{#each nationGroups as group (group.slug)}
				<li>
					<a href="/copies/list/{group.slug}" aria-label={group.title}
						>{group.slug === 'other-nations' ? 'Other' : group.slug.toUpperCase()}</a
					>
					<span class="muted">({group.count})</span>
				</li>
			{/each}
		</ul>
		<p>
			The full list, with each copy’s address on this site, the address it was published at, the date it was made and its SHA-256: <FileDownload label="The list of every document we hold" files={[{ address: '/copies/list.csv' }]} />
		</p>
	{/if}
</div>

<style>
	.letters {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-2) var(--space-4);
		list-style: none;
		padding: 0;
	}
</style>
