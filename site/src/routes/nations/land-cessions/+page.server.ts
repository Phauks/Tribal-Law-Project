import { mapPageHistoric } from '#lib/server/land-cessions.ts';
import { landCessionsPage } from '#lib/server/map-history.ts';
import type { PageServerLoad } from './$types';

// The Land Cessions page (/nations/land-cessions): Royce's cessions on the shared map, with the timeline of the years they were made and every cession in a table (src/lib/server/map-history.ts; Trevor approved the mockups, Dec. 3, 2026). No pages are beneath it, so it has no side column.
export const load: PageServerLoad = () => ({ ...landCessionsPage(), cessionYears: mapPageHistoric().cessionYears });
