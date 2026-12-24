<script lang="ts">
	import ProjectDocumentPage from '#lib/components/ProjectDocumentPage.svelte';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
</script>

<ProjectDocumentPage {...data} description="How this project gathers, credits, publishes and protects knowledge about Native nations, and how a nation can ask to correct, restrict or remove it." />
