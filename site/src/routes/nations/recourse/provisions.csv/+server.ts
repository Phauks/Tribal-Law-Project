import { recourseCsv } from '#lib/recourse.ts';
import { recourseRows } from '#lib/server/recourse.ts';
import { builtSiteAddress } from '#lib/server/site-address.ts';
import type { RequestHandler } from './$types';
import { csvResponse } from '#lib/csv.ts';

// Every row of the Find recourse page as one CSV file, for the Download menu
// and for readers without scripts.
export const prerender = true;

export const GET: RequestHandler = () => csvResponse(recourseCsv(recourseRows(), builtSiteAddress()), { fileName: 'dispute-resolution-provisions.csv' });
