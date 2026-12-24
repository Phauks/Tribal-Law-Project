import { error } from '@sveltejs/kit';
import { chartTable } from '#lib/bar-chart.ts';
import { dataChartList } from '#lib/data-chart-list.ts';
import { dataCharts } from '#lib/server/data-charts.ts';
import { builtSiteAddress } from '#lib/server/site-address.ts';
import { rowsToSpreadsheet, spreadsheetType } from '#lib/spreadsheet.ts';
import type { EntryGenerator, RequestHandler } from './$types';
import { attachment } from '#lib/downloads.ts';

// Each chart's table on the Data and charts page as an Excel workbook, the same columns and rows as
// its .csv file beside it. Trevor asked on Nov. 23, 2026 that downloads offer both .csv and Excel.
// The site's links are whole addresses, as the .csv's are.
export const prerender = true;

export const entries: EntryGenerator = () => dataChartList.map(({ identifier }) => ({ table: identifier }));

export const GET: RequestHandler = ({ params }) => {
	const chart = dataCharts().find((item) => item.identifier === params.table);
	if (!chart) error(404, 'There is no chart by that name');
	const { columns, rows } = chartTable(chart);
	return new Response(rowsToSpreadsheet(columns, rows, builtSiteAddress(), chart.title) as Uint8Array<ArrayBuffer>, {
		headers: {
			'content-type': spreadsheetType,
			'content-disposition': attachment(`${params.table}.xlsx`)
		}
	});
};
