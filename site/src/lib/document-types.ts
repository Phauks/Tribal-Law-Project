/**
 * What kind of paper a Serial Set document is (legislative.document_type in schemas/source.schema.json), as the
 * site shows it: in a document's Key facts and in the Type column of the Serial Set list, whose filter offers them
 * (scripts/law/serial_set_titles.py, Dec. 14, 2026; Trevor: "making it so the documents can be found").
 */
export const documentTypeLabels: Record<string, string> = {
	'annual-report': 'Annual report',
	'presidential-message': 'Message from the President',
	'committee-report': 'Committee report',
	'executive-letter': 'Letter from an executive officer',
	'executive-report': 'Report of an executive office or commission',
	'legislature-memorial': 'Memorial or resolution of a state or territorial legislature',
	'memorial-or-petition': 'Memorial, petition or protest',
	resolution: 'Resolution of Congress',
	bill: 'Bill',
	testimony: 'Testimony or hearing',
	'treaty-papers': 'Treaty or agreement',
	'financial-statement': 'Estimate, account or statement',
	reference: 'Compilation or reference work',
	study: 'Study or survey',
	'roll-or-list': 'Roll, census or list',
	correspondence: 'Correspondence and papers',
	other: 'Other'
};

/** The label of a document type, or undefined when the record has none. */
export function documentTypeLabel(type: string | undefined): string | undefined {
	return type ? (documentTypeLabels[type] ?? undefined) : undefined;
}
