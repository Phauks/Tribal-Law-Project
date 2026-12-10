/**
 * Files a page offers that only the page knows, such as an argument's recording and transcripts
 * (src/routes/cases/[id]/argument/[date]/+page.svelte), for the masthead's Download menu
 * (src/lib/page-downloads.ts). The menu shows them only on the page that set them.
 */
import type { PageFile } from './page-downloads.ts';

export const pageFilesOnScreen = $state<{ path: string; files: PageFile[] }>({ path: '', files: [] });
