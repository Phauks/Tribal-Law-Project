<script lang="ts">
	// One file to download, in one or more formats, as every page offers a file (src/lib/downloads.ts;
	// Trevor, Dec. 4, 2026: every download goes through the same workflow). A quiet button for each
	// format shows the extension, as ".csv", and saves the file under its dated or readable name.
	// Where the file has a SHA-256, a fingerprint button beside them shows it on request (Trevor,
	// Nov. 24, 2026: shown always, the hashes read as clutter), with the .sha256 file and Verify File.
	// It was first the Data sets page's own markup.
	import { onMount } from 'svelte';
	import { version } from '$app/env';
	import Download from '@lucide/svelte/icons/download';
	import FileCheck from '@lucide/svelte/icons/file-check';
	import Fingerprint from '@lucide/svelte/icons/fingerprint';
	import CopyHash from '#lib/components/CopyHash.svelte';
	import { downloadChecksums } from '#lib/checksums.ts';
	import { checksumFileAddress, downloadExtension, formatName, savedName, verifyDownload, type DownloadFile } from '#lib/downloads.ts';
	import { fileSize } from '#lib/file-size.ts';
	import { buildTime } from '#lib/offline-collections.ts';

	let {
		files,
		label,
		text,
		icon = Download,
		wide = false,
		checks = true
	}: {
		/** The file, one entry for each format it comes in. */
		files: DownloadFile[];
		/** What the file is, as "Dispute resolution provisions", for screen readers. */
		label: string;
		/** Words on the button in place of the extension, as "Add to calendar"; the extension follows them. */
		text?: string;
		icon?: typeof Download;
		/** The button takes the whole width, as in a side column. */
		wide?: boolean;
		/** False where the file is put together when asked for, so it has no SHA-256 of its own. */
		checks?: boolean;
	} = $props();

	const built = buildTime(version);
	const Icon = $derived(icon);

	// The SHA-256 of each file the page did not give one for, from the site's list of downloads (src/lib/checksums.ts).
	let listed = $state<Record<string, string>>({});
	onMount(() => {
		if (!checks || files.every((file) => file.sha256 || file.name === null)) return;
		void downloadChecksums().then((list) => {
			const found: Record<string, string> = {};
			for (const file of files) {
				const entry = list?.files[file.address];
				if (entry) found[file.address] = entry.sha256;
			}
			listed = found;
		});
	});

	const rows = $derived(
		files.map((file) => {
			const name = savedName(file, built);
			const extension = downloadExtension(file);
			return { file, name, extension, size: fileSize(file.bytes), format: formatName(file), sha256: checks ? (file.sha256 ?? listed[file.address]) : undefined };
		})
	);
	const hashed = $derived(rows.filter((row) => row.sha256));
	let shown = $state(false);
</script>

<span class="file-download" class:wide>
	<span class="file-buttons">
		{#each rows as row (row.file.address)}
			<a class="button button-quiet" class:wide href={row.file.address} download={row.name ?? ''}>
				<Icon size={18} aria-hidden="true" />
				{#if text}{text}{#if row.extension}<span class="file-note">{row.extension}</span>{/if}{:else}{row.extension}{/if}{#if row.size}<span class="file-note">{row.size}</span>{/if}<span class="visually-hidden">
					({row.format}){#if !text}, {label}{/if}</span
				>
			</a>
		{/each}
		{#if hashed.length > 0}
			<button class="icon-button" type="button" aria-expanded={shown} aria-label="SHA-256, {label}" title="SHA-256" onclick={() => (shown = !shown)}>
				<Fingerprint size={20} aria-hidden="true" />
			</button>
		{/if}
	</span>
	{#if shown}
		<span class="file-hashes small">
			{#each hashed as row (row.file.address)}
				{@const sha256 = row.sha256 ?? ''}
				{@const name = row.name ?? ''}
				<span class="file-hash">
					<span class="muted">SHA-256{hashed.length > 1 ? ` (${row.extension})` : ''}</span>
					<CopyHash {sha256} label="the {row.extension} file, {label}" />
					{#if name}<a href={checksumFileAddress(sha256, name)} download="{name}.sha256">.sha256<span class="visually-hidden"> file for the {row.extension} file, {label}</span></a>{/if}
					<a class="icon-button" href={verifyDownload(sha256, row.name, row.file.address)} aria-label="Verify File: the {row.extension} file, {label}" title="Verify File">
						<FileCheck size={18} aria-hidden="true" />
					</a>
				</span>
			{/each}
		</span>
	{/if}
</span>

<style>
	.file-download {
		display: inline-flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-1) var(--space-2);
		vertical-align: middle;
	}

	.file-download.wide {
		display: flex;
	}

	.file-buttons {
		display: inline-flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2);
	}

	.wide,
	.wide .file-buttons {
		width: 100%;
	}

	.file-buttons a {
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
	}

	.file-buttons a.wide {
		justify-content: center;
	}

	/* After the words or extension on the button, the extension or the file's size in small type. */
	.file-note {
		margin-left: var(--space-1);
		font-size: var(--font-size-small);
		color: var(--color-ink-muted);
	}

	.file-hashes {
		display: flex;
		flex: 1 1 100%;
		flex-direction: column;
		gap: var(--space-1);
	}

	.file-hash {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 0 var(--space-2);
	}
</style>
