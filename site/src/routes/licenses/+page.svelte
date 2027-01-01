<script lang="ts">
	import ProjectDocumentPage from '#lib/components/ProjectDocumentPage.svelte';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
</script>

<ProjectDocumentPage {...data} description="Which license covers each kind of material on this site, and what the licenses do not cover." />
