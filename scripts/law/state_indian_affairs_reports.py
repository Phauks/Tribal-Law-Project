#!/usr/bin/env python3
"""Reports of state Indian affairs commissions and offices, and state agencies' tribal consultation and government-to-government
reports, as link-only source records (corpus gap 18, state agency law, third part; research/analyses/2026-12-13-corpus-gaps.md).
The first two parts are the state rules sweep (scripts/law/state_rules/) and the attorney general opinions
(scripts/law/state_attorney_general_opinions.py). The survey of Dec. 15, 2026 names each state's report series in its last
column (research/acquisition/state-agency-law/attorney-general-survey.md on the project files mount).

One record per report: per year, and per agency where a series is per agency. Each record links the official copy; nothing is
stored or uploaded. The listing's own words give each title, year and agency; no report's text was read for a record.

Each state's route:
  MN  The Minnesota Legislative Reference Library's mandated reports database (lrl.mn.gov/mndocs/mandates_results.aspx,
      agency 659, the Minnesota Indian Affairs Council), and the detail page of each of the council's own report mandates,
      which lists every report received with its title, publication date, coverage and the library's copy
      (lrl.mn.gov/docs/<year>/mandated/<number>.pdf). The database starts in 2012 for the council; older reports are only
      in the library's catalog (Primo), which was not read.
  MT  The Governor's Office of Indian Affairs reports page (tribalnations.mt.gov/Reports): the Governor's annual Tribal
      Relations Report under MCA 2-15-143, 2005-2026, and the Tribal Financial Assistance Report. Files on gov.mt.gov.
  NM  The Indian Affairs Department's State-Tribal Collaboration Act annual reports page (iad.nm.gov/programs-and-funding/
      tribal-collaboration/annual-reports/): the department's own yearly report (2009-2026), each agency's 2025 report, the
      agencies' 2026 reports ("Reports from Other Agencies"), and the department's compilation reports (2020-2024). The
      2022 agency reports are offered only as one zip file, which is left out.
  WA  The Governor's Office of Indian Affairs Centennial Accord page (goia.wa.gov/state-tribal-relations-centennial-accord)
      and its home page: Centennial Accord Agency Highlights, 2007-2026, one compiled report a year. The 2023 link answers 404.
  OR  The Legislative Commission on Indian Services' library of agencies' government-to-government annual reports under
      ORS 182.166 (oregonlegislature.gov/cis/GovToGovReports/, a SharePoint list paged by 30), 2006-2025, one per agency a year.
  ME  The Maine Indian Tribal-State Commission's library (mitsc.org/tags/annual-reports and each report's library page, which
      gives the publication date and the commission's file), and the Maine State Law and Legislative Reference Library's
      directory of state reports (lldc.mainelegislature.org/Open/Rpts/), whose e78_m2m38_<year>_<agency> files are the
      agencies' biennial reports under the Tribal-State Collaboration Act, 5 M.R.S. section 11055 (2023, 2025).
  NC  The Department of Administration's American Indian Affairs page of statistics, reports and documents
      (doa.nc.gov/divisions/american-indian-affairs/stats-reports-documents): the Commission of Indian Affairs' annual
      reports, 2003-04 to 2024-25.
  AZ  The Governor's Office on Tribal Relations annual reports page (gotr.azgovernor.gov/gotr/annual-reports, robots.txt
      Crawl-delay 10): each agency's tribal consultation annual report under A.R.S. 41-2051 (FY2023-FY2025), the State
      Museum's annual reports of discoveries under A.R.S. 41-844 (2022-2025), and the office's annual reports, 2005-2015.
  CA  The Governor's Office of Tribal Affairs reports page (tribalaffairs.ca.gov/reports/, Crawl-delay 10): the Tribal Affairs
      annual reports (2020, 2021) and the Tribal Nation Grant Fund annual report (FY 2020-21).
  UT  The Division of Indian Affairs resources page (indian.utah.gov/resources/): its 2018 annual report, the only one online.
  ND  The Indian Affairs Commission's media and publications page (indianaffairs.nd.gov/media-and-publications): its 1999
      fifty-year anniversary report and its 1985 tribal court study.
  WI  The Department of Children and Families' tribal consultation page (dcf.wisconsin.gov/node/750): the department's
      Agency Highlights for each yearly consultation (2024-2026).

Not read: Colorado (ccia.colorado.gov answers 403 to robots.txt), the California Native American Heritage Commission
(nahc.ca.gov answers 403), Michigan and Nebraska (portal terms forbid scripts; no request sent), and states with no report
series on their office's site (Nevada, South Dakota, Idaho, Oklahoma, Connecticut, Kansas, New York, Alaska); see the
session note research/sessions/2026/2026-12-15-state-indian-affairs-reports.md.

Every request names itself "TribalLawProject/1.0 (research archive)", honors robots.txt and its Crawl-delay (at least a second
between requests to one host), and stops at a 403 or a bot challenge (the attorney general script's Fetcher). Every page read is
kept in --work/cache/, so a second run reads nothing again.

Usage:
  python3 scripts/law/state_indian_affairs_reports.py list OR [--work DIR]   # write research/state-indian-affairs-reports/or/reports.csv
  python3 scripts/law/state_indian_affairs_reports.py write OR              # write the records from reports.csv
  python3 scripts/law/state_indian_affairs_reports.py list all / write all
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/law'))
from state_attorney_general_opinions import Fetcher, Refused, date_parts, long_date, plain, read_csv, slug, write_csv  # noqa: E402

SOURCES = ROOT / 'content/sources'
RESEARCH = ROOT / 'research/state-indian-affairs-reports'
SESSION = '2026-12-15-state-indian-affairs-reports'
SCRIPT = 'scripts/law/state_indian_affairs_reports.py'
TODAY = '2026-12-15'
KIND = 'state-agency-document'
DEFAULT_WORK = Path('/tmp/state-indian-affairs-reports')

REPORT_FIELDS = ['title', 'year', 'date', 'agency', 'url', 'series', 'listing', 'printed']


@dataclass
class Report:
    title: str      # the title the listing prints (or, where it prints only a file name, a plain description; see `printed`)
    year: str       # the year the listing gives: YYYY, or YYYY-YYYY for a report that covers more than one year
    date: str       # the publication date, where the listing prints one (ISO)
    agency: str     # the agency's name, for citation.author
    url: str        # the official copy
    series: str     # a key in SERIES
    listing: str    # the page that lists it
    printed: str = ''  # what the listing prints, where the title or agency above is not its exact words


@dataclass
class Series:
    name: str        # for each record's notes: what the series is
    genre: str
    per_agency: bool = False  # one report per agency a year: the agency's name ends the record's key
    topics: list[str] = field(default_factory=list)


SERIES: dict[str, Series] = {}


def series(key: str, name: str, genre: str = 'Annual report', consultation: bool = False, per_agency: bool = False) -> str:
    SERIES[key] = Series(name, genre, per_agency, ['state-indian-law', 'state-indian-affairs-reports'] + (['tribal-consultation'] if consultation else []))
    return key


def absolute(base: str, href: str) -> str:
    return urllib.parse.urljoin(base, html.unescape(href.strip()))


def links(page: str) -> list[tuple[str, str]]:
    """Every link on a page: (address, text)."""
    return [(href, plain(text)) for href, text in re.findall(r'<a\b[^>]*?href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', page, re.S | re.I)]


def span(text: str) -> str:
    """'2024-25' or '2024 - 2025' or 'FY 2020-21' to '2024-2025'; a lone year to itself; '' when no year."""
    match = re.search(r'((?:19|20)\d\d)\s*[-–/&]\s*((?:19|20)?\d\d)\b', text)
    if match:
        first, last = match.group(1), match.group(2)
        last = first[:2] + last if len(last) == 2 else last
        return first if first == last else f'{first}-{last}'
    years = re.findall(r'\b(?:19|20)\d\d\b', text)
    return years[0] if years else ''


def printed_date(text: str) -> str:
    """'November 15, 2014' to 2014-11-15, 'February 2022' to 2022-02, '2024' to 2024; '' for anything else."""
    if re.search(r'[A-Z][a-z]+\.? \d{1,2}, \d{4}', text):
        return long_date(text)
    match = re.fullmatch(r'\s*([A-Z][a-z]+)\s+((?:19|20)\d\d)\s*', text)
    months = ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december']
    if match and match.group(1).lower() in months:
        return f'{match.group(2)}-{months.index(match.group(1).lower()) + 1:02d}'
    match = re.fullmatch(r'\s*((?:19|20)\d\d)\s*', text)
    return match.group(1) if match else ''


def last_year(year: str) -> int:
    return int(year.split('-')[-1])


# --------------------------------------------------------------------------------------------------------------------
# Minnesota

MINNESOTA = 'https://www.lrl.mn.gov/mndocs/'
MINNESOTA_RESULTS = f'{MINNESOTA}mandates_results.aspx?g=g&agency=659&child=1'  # agency 659: Minn. Indian Affairs Council
# The council's own report mandates in the results (left out: its affirmative action plan, the workplace violence plan, the
# legislative auditor's audit, the colocation study, the appropriation transfer reports of other agencies, the Legacy funding
# report, whose only report received is the Minnesota Humanities Center's, and a mandate with no report received yet).
MINNESOTA_MANDATES = {
    '2642': series('indian-affairs-council-report', 'the Minnesota Indian Affairs Council\'s annual report to the Governor and Legislature (Minn. Stat. 3.922, subd. 11)'),
    '2367': series('indian-affairs-council-report', 'the Minnesota Indian Affairs Council\'s annual report to the Governor and Legislature (Minn. Stat. 3.922, subd. 11)'),
    '2088': series('indian-affairs-council-language-revitalization-report', 'the Minnesota Indian Affairs Council\'s report of the working group on Dakota and Ojibwe language revitalization (2009 Minn. Laws ch. 172, art. 4, sec. 9, subd. 5)', 'Report'),
    '2369': series('indian-affairs-council-sunset-review-report', 'the Minnesota Indian Affairs Council\'s report to the Legislature for the Sunset Advisory Commission\'s review (Minn. Stat. 3D.06)', 'Report'),
}


def list_minnesota(fetcher: Fetcher) -> list[Report]:
    fetcher.text(MINNESOTA_RESULTS)  # the council's mandates; the ones read are in MINNESOTA_MANDATES
    reports: dict[str, Report] = {}
    for order, key in MINNESOTA_MANDATES.items():
        page_url = f'{MINNESOTA}mandates_detail.aspx?orderid={order}'
        page = fetcher.text(page_url)
        tables = re.findall(r'<table.*?</table>', page, re.S)
        for row in re.findall(r'<tr.*?</tr>', tables[1] if len(tables) > 1 else '', re.S):
            cells = [plain(cell) for cell in re.findall(r'<td.*?</td>', row, re.S)]
            link = re.search(r"href=['\"](https://www\.lrl\.mn\.gov/docs/[^'\"]+\.pdf)['\"]", row)
            if len(cells) < 6 or not link:
                continue
            title, publisher, published, coverage, received = cells[:5]
            if 'Indian Affairs Council' not in publisher:
                continue
            year = span(coverage) or span(published) or span(received)
            date = printed_date(published)
            reports.setdefault(link.group(1), Report(title, year, date, 'Minnesota Indian Affairs Council', link.group(1), key, page_url,
                                                     f'publication date "{published}", coverage "{coverage}", received {received}'))
    return sorted(reports.values(), key=lambda report: (report.series, report.year, report.url))


# --------------------------------------------------------------------------------------------------------------------
# Montana

MONTANA = 'https://tribalnations.mt.gov/Reports'
series('tribal-relations-report', "the Governor's annual Tribal Relations Report to the Indian Nations of Montana (MCA 2-15-143)")
series('tribal-financial-assistance-report', "the Governor's Office of Indian Affairs' Tribal Financial Assistance Report", 'Report')


def list_montana(fetcher: Fetcher) -> list[Report]:
    reports = []
    for href, text in links(fetcher.text(MONTANA)):
        if '/_docs/tribalnations/' not in href or not re.search(r'Report|Appendix', text):
            continue
        key = 'tribal-financial-assistance-report' if 'Financial Assistance' in text else 'tribal-relations-report'
        reports.append(Report(text, span(text), '', "Montana Governor's Office of Indian Affairs", absolute(MONTANA, href), key, MONTANA))
    return reports


# --------------------------------------------------------------------------------------------------------------------
# New Mexico

NEW_MEXICO = 'https://www.iad.nm.gov/programs-and-funding/tribal-collaboration/annual-reports/'
series('state-tribal-collaboration-act-report', "the yearly report each state agency makes under the State-Tribal Collaboration Act (NMSA 1978, section 11-18-4(C)), as the Indian Affairs Department lists them", consultation=True, per_agency=True)
series('state-tribal-collaboration-act-compilation-report', "the Indian Affairs Department's compilation of the agencies' State-Tribal Collaboration Act reports", consultation=True)


def new_mexico_agency(text: str) -> tuple[str, str]:
    """'Department of Agriculture (NMDA)' to ('New Mexico Department of Agriculture', 'NMDA')."""
    match = re.match(r'(.*?)\s*\(([^)]+)\)\s*$', text)
    name, letters = (match.group(1), match.group(2)) if match else (text, '')
    name = name.replace('&', 'and').replace('’', "'").strip()
    return (name if name.startswith('New Mexico') else f'New Mexico {name}'), letters


def list_new_mexico(fetcher: Fetcher) -> list[Report]:
    page = fetcher.text(NEW_MEXICO)
    start = page.find('State-Tribal Collaboration Act Agency Reports')
    agencies_2025 = page.find('2025 State-Tribal Collaboration Act Reports')
    others = page.find('Reports from Other Agencies')
    reports: dict[str, Report] = {}

    def add(report: Report) -> None:
        reports.setdefault(report.url, report)

    # The department's own report for each year: list items whose text is only a year.
    for href, text in links(page[start:agencies_2025]):
        if re.fullmatch(r'(19|20)\d\d', text):
            add(Report(f'State-Tribal Collaboration Act Annual Report, {text}', text, '', 'New Mexico Indian Affairs Department',
                       absolute(NEW_MEXICO, href), 'state-tribal-collaboration-act-report', NEW_MEXICO, f'year tab "{text}" under State-Tribal Collaboration Act Agency Reports'))
    block = page[agencies_2025:others]
    for href, text in links(block):
        if not text or not href.lower().endswith(('.pdf', '.docx')):
            continue
        if 'Compilation Report' in text:
            year = span(text)
            add(Report(re.sub(r'\s+IAD$', '', text), year, '', 'New Mexico Indian Affairs Department', absolute(NEW_MEXICO, href),
                       'state-tribal-collaboration-act-compilation-report', NEW_MEXICO, text))
        elif re.search(r'/uploads/2025/', href):
            name, letters = new_mexico_agency(text)
            add(Report(f'State-Tribal Collaboration Act Report, 2025: {name}', '2025', '', name, absolute(NEW_MEXICO, href),
                       'state-tribal-collaboration-act-report', NEW_MEXICO, f'"{text}" under 2025 State-Tribal Collaboration Act Reports'))
    for href, text in links(page[others:page.find('instagram.com', others)]):
        if not href.lower().endswith('.pdf'):
            continue
        name, _ = new_mexico_agency(text)
        file_name = href.rsplit('/', 1)[-1]
        fiscal = re.search(r'FY[-_ ]?(\d{2,4})', file_name, re.I)
        full_year = re.search(r'(?<!\d)20\d\d(?!\d)', file_name)
        year = ('20' + fiscal.group(1)[-2:]) if fiscal else full_year.group(0) if full_year else re.search(r'/uploads/(\d{4})/', href).group(1)
        add(Report(f'State-Tribal Collaboration Act Report, {year}: {name}', year, '', name, absolute(NEW_MEXICO, href),
                   'state-tribal-collaboration-act-report', NEW_MEXICO,
                   f'"{text}" under Reports from Other Agencies (no year printed; the year is from the file name or, failing that, the upload folder)'))
    return list(reports.values())


# --------------------------------------------------------------------------------------------------------------------
# Washington

WASHINGTON = 'https://goia.wa.gov'
WASHINGTON_ACCORD = f'{WASHINGTON}/state-tribal-relations-centennial-accord'
series('centennial-accord-agency-highlights', "the Governor's Office of Indian Affairs' yearly Centennial Accord Agency Highlights, which compile the state agencies' reports of their work with tribes under the Centennial Accord and RCW 43.376", consultation=True)


def list_washington(fetcher: Fetcher) -> list[Report]:
    reports: dict[str, Report] = {}
    for listing in (WASHINGTON_ACCORD, f'{WASHINGTON}/'):
        for href, text in links(fetcher.text(listing)):
            if not re.search(r'Agency Highlights', text) or not re.search(r'\.pdf$', href, re.I):
                continue
            year = span(text)
            title = text if 'Centennial Accord' in text else text.replace('Agency Highlights', 'Centennial Accord Agency Highlights')
            reports.setdefault(year, Report(title, year, '', "Washington Governor's Office of Indian Affairs", absolute(listing, href),
                                            'centennial-accord-agency-highlights', listing, text))
    return sorted(reports.values(), key=lambda report: report.year)


# --------------------------------------------------------------------------------------------------------------------
# Oregon

OREGON = 'https://www.oregonlegislature.gov/cis/GovToGovReports/Forms/AllItems.aspx'
series('government-to-government-report', "the annual report each Oregon state agency gives the Governor and the Legislative Commission on Indian Services on its government-to-government relations with the tribes (ORS 182.166), as the commission's library lists them", consultation=True, per_agency=True)

# The library's agency names (Department column, or the words after "Annual Report - " in the title), in the order tried, and
# the agency's full name. A name not matched is kept as the library prints it.
OREGON_AGENCIES = [
    (r'criminal justice commis|^cjc$', 'Oregon Criminal Justice Commission'),
    (r'higher education coordinating|^hecc$', 'Oregon Higher Education Coordinating Commission'),
    (r'chief education office', 'Oregon Chief Education Office'),
    (r'student assistance', 'Oregon Student Assistance Commission'),
    (r'teachers?[ _]standards', 'Oregon Teacher Standards and Practices Commission'),
    (r'community colleges', 'Oregon Department of Community Colleges and Workforce Development'),
    (r'early learning council', 'Oregon Early Learning Council'),
    (r'^delc$', 'Oregon Department of Early Learning and Care'),
    (r'military|^omd$', 'Oregon Military Department'),
    (r'emergency management|^oem$', 'Oregon Office of Emergency Management'),
    (r'travel oregon', 'Travel Oregon'),
    (r'travel (experience|info)|^tic$', 'Oregon Travel Information Council'),
    (r'administrative services|^das$', 'Oregon Department of Administrative Services'),
    (r'agriculture|^oda$', 'Oregon Department of Agriculture'),
    (r'aviation', 'Oregon Department of Aviation'),
    (r'^boli$', 'Oregon Bureau of Labor and Industries'),
    (r'dentistry|^obd$', 'Oregon Board of Dentistry'),
    (r'economic & community development', 'Oregon Economic and Community Development Department'),
    (r'business oregon', 'Business Oregon'),
    (r'columbia river gorge', 'Columbia River Gorge Commission'),
    (r'commission for the blind', 'Oregon Commission for the Blind'),
    (r'children & families', 'Oregon Commission on Children and Families'),
    (r'consumer (and |& )?busines|^dcbs$', 'Oregon Department of Consumer and Business Services'),
    (r'corrections|^doc$', 'Oregon Department of Corrections'),
    (r'environmental quality|^deq$', 'Oregon Department of Environmental Quality'),
    (r'human services|^o?dhs$', 'Oregon Department of Human Services'),
    (r'land conservation|^dlcd$', 'Oregon Department of Land Conservation and Development'),
    (r'geology|^dogami$', 'Oregon Department of Geology and Mineral Industries'),
    (r'justice|^doj$', 'Oregon Department of Justice'),
    (r'revenue|^dor$', 'Oregon Department of Revenue'),
    (r'public safety standards|^dpsst$', 'Oregon Department of Public Safety Standards and Training'),
    (r'state lands|^dsl$', 'Oregon Department of State Lands'),
    (r'education|^ode$', 'Oregon Department of Education'),
    (r'employment|^oed$', 'Oregon Employment Department'),
    (r'energy|^odoe$', 'Oregon Department of Energy'),
    (r'fish (& |and )?wildlife|^odfw$', 'Oregon Department of Fish and Wildlife'),
    (r'forestry|^odf$', 'Oregon Department of Forestry'),
    (r'health authority|^oha$', 'Oregon Health Authority'),
    (r'housing|^ohcs$', 'Oregon Housing and Community Services'),
    (r'library', 'Oregon State Library'),
    (r'lottery', 'Oregon State Lottery'),
    (r'^mhra$', 'Oregon Mental Health Regulatory Agency'),
    (r'marine board|^osmb$', 'Oregon State Marine Board'),
    (r'advocacy commissions|^oaco$', 'Oregon Advocacy Commissions Office'),
    (r'^obmi$', 'Oregon Board of Medical Imaging'),
    (r'^obnm$', 'Oregon Board of Naturopathic Medicine'),
    (r'^obpt$', 'Oregon Board of Physical Therapy'),
    (r'transportation|^odot$', 'Oregon Department of Transportation'),
    (r'veteran|^odva$', "Oregon Department of Veterans' Affairs"),
    (r'^ogec$', 'Oregon Government Ethics Commission'),
    (r'medical board|^omb$', 'Oregon Medical Board'),
    (r'public records advocate|^opra$', 'Oregon Public Records Advocate'),
    (r'parks|^oprd$', 'Oregon Parks and Recreation Department'),
    (r'racing commission|^orc$', 'Oregon Racing Commission'),
    (r'real estate|^orea$', 'Oregon Real Estate Agency'),
    (r'^osbn$', 'Oregon State Board of Nursing'),
    (r'^osfm$', 'Oregon State Fire Marshal'),
    (r'state police|^osp$', 'Oregon State Police'),
    (r'^ovmeb$', 'Oregon Veterinary Medical Examining Board'),
    (r'watershed|^oweb$', 'Oregon Watershed Enhancement Board'),
    (r'water resou|^owrd$', 'Oregon Water Resources Department'),
    (r'youth authority|^oya$', 'Oregon Youth Authority'),
    (r'youth develop\w* council', 'Oregon Youth Development Council'),
    (r'youth develop|^ydd$', 'Oregon Youth Development Division'),
    (r'public utility|^puc$', 'Oregon Public Utility Commission'),
    (r'secretary of state|^sos$', 'Oregon Secretary of State'),
    (r'university system', 'Oregon University System'),
]


def oregon_agency(title: str, department: str, year: str) -> tuple[str, str]:
    """The agency's full name and the label the library prints for it."""
    title = title.replace('​', '').strip()
    match = re.match(r'^\d{4} Annual Rep\w+ - (.+)$', title)
    label = match.group(1) if match else re.sub(r'^\d{4}\s+|\s+\d{4}$', '', title)
    label = re.sub(r'^(OR|Oregon)\s+(?=Dept|Department)', '', label).strip(" ’'")
    for candidate in (label, department):
        if not candidate:
            continue
        if re.search(r'liquor|^olcc$', candidate, re.I):  # renamed the Liquor and Cannabis Commission in 2021
            return ('Oregon Liquor and Cannabis Commission' if int(year) >= 2021 else 'Oregon Liquor Control Commission'), label
        for pattern, name in OREGON_AGENCIES:
            if re.search(pattern, candidate, re.I):
                return name, label
    return label, label


def list_oregon(fetcher: Fetcher) -> list[Report]:
    url, first, rows = OREGON, 1, {}
    while url:
        page = fetcher.text(url)
        for row in re.findall(r'<tr[^>]*class="[^"]*ms-itmhover[^"]*".*?</tr>', page, re.S):
            link = re.search(r'href="(/cis/GovToGovReports/[^"]+)"', row)
            cells = [plain(cell) for cell in re.findall(r'<td.*?</td>', row, re.S)]
            if link and len(cells) >= 10:
                rows.setdefault(html.unescape(link.group(1)), (cells, url))
        url = None
        # The next page: the paging address with a higher first row (the list also prints the previous page's address).
        for candidate in re.findall(r'(\?Paged=TRUE[^"\\]*?)(?:&quot;|"|\\u0027)', page):
            candidate = html.unescape(candidate).replace('\\u0026', '&')
            number = re.search(r'PageFirstRow=(\d+)', candidate)
            if 'PagedPrev' in candidate or not number or int(number.group(1)) <= first:
                continue
            first, url = int(number.group(1)), OREGON + candidate
            break
    reports = []
    for path, (cells, listing) in rows.items():
        # Columns: (edit), (type), Document Title, Modified, Modified By, Report Subject Area, Department, Archive, Year, Name
        title, department, year = cells[2].replace('​', '').strip(), cells[6], cells[8]
        name, label = oregon_agency(title, department, year)
        printed = f'Document Title "{title}"; Department "{department}"; Report Subject Area "{cells[5]}"; Year {year}'
        reports.append(Report(title, year, '', name, absolute(OREGON, path), 'government-to-government-report', OREGON, printed))
    return sorted(reports, key=lambda report: (report.year, report.agency, report.url))


# --------------------------------------------------------------------------------------------------------------------
# Maine

MAINE_COMMISSION = 'https://www.mitsc.org/tags/annual-reports'
MAINE_LIBRARY = 'https://lldc.mainelegislature.org/Open/Rpts/'
series('indian-tribal-state-commission-annual-report', "the Maine Indian Tribal-State Commission's annual report, as the commission's library lists it")
series('tribal-state-collaboration-act-report', "the biennial report each agency named in the Tribal-State Collaboration Act files with the Legislature's committees and the Maine Indian Tribal-State Commission (5 M.R.S. section 11055)", consultation=True, per_agency=True)
MAINE_AGENCIES = {
    'DACF': 'Maine Department of Agriculture, Conservation and Forestry',
    'DAFS': 'Maine Department of Administrative and Financial Services',
    'DDVEM': 'Maine Department of Defense, Veterans and Emergency Management',
    'DECD': 'Maine Department of Economic and Community Development',
    'DEP': 'Maine Department of Environmental Protection',
    'DHHS': 'Maine Department of Health and Human Services',
    'DIFW': 'Maine Department of Inland Fisheries and Wildlife',
    'DMR': 'Maine Department of Marine Resources',
    'DOC': 'Maine Department of Corrections',
    'DOE': 'Maine Department of Education',
    'DOL': 'Maine Department of Labor',
    'DOT': 'Maine Department of Transportation',
    'DPFR': 'Maine Department of Professional and Financial Regulation',
    'DPS': 'Maine Department of Public Safety',
    'OPA': 'Maine Office of the Public Advocate',
    'PUC': 'Maine Public Utilities Commission',
}


def list_maine(fetcher: Fetcher) -> list[Report]:
    reports = []
    seen = set()
    for href, text in links(fetcher.text(MAINE_COMMISSION)):
        if not href.startswith('/library/') or not text or href in seen:
            continue
        seen.add(href)
        page_url = absolute(MAINE_COMMISSION, href)
        page = fetcher.text(page_url)
        files = [file for file, label in links(page) if 'DOWNLOAD' in label.upper() and file.lower().endswith('.pdf')]
        if not files:
            continue
        published = re.search(r'Publication Date\s+([A-Z][a-z]+ \d{1,2}, \d{4})', plain(page))
        short_dates = re.findall(r'\d{1,2}/\d{1,2}/(\d\d)\b', text)  # "(4/19/03 – 6/30/06)"
        fiscal = re.search(r'July 1, (\d{4}).*June 30, (\d{4})', text)
        if short_dates:
            year = f'20{short_dates[0]}-20{short_dates[-1]}'
        elif fiscal:
            year = f'{fiscal.group(1)}-{fiscal.group(2)}'
        else:
            year = span(text)
        reports.append(Report(re.sub(r'\s*\(\s*', ' (', text).replace('Commission(', 'Commission ('), year, long_date(published.group(1)) if published else '',
                              'Maine Indian Tribal-State Commission', files[0], 'indian-tribal-state-commission-annual-report', page_url))
    for href, text in links(fetcher.text(MAINE_LIBRARY)):
        match = re.fullmatch(r'e78_m2m38_(\d{4})_([A-Z]+)\.pdf', text)
        if not match:
            continue
        year, letters = match.groups()
        agency = MAINE_AGENCIES[letters]
        reports.append(Report(f'Report under the Tribal-State Collaboration Act, 5 M.R.S. section 11055, {year}: {agency}', year, '', agency,
                              absolute(MAINE_LIBRARY, href), 'tribal-state-collaboration-act-report', MAINE_LIBRARY,
                              f'file name {text} only (the directory prints no title; the title here describes the series)'))
    return sorted(reports, key=lambda report: (report.series, report.year, report.agency))


# --------------------------------------------------------------------------------------------------------------------
# North Carolina

NORTH_CAROLINA = 'https://www.doa.nc.gov/divisions/american-indian-affairs/stats-reports-documents'
series('commission-of-indian-affairs-annual-report', "the North Carolina Commission of Indian Affairs' annual report")


def list_north_carolina(fetcher: Fetcher) -> list[Report]:
    page = fetcher.text(NORTH_CAROLINA)
    start = page.find('Annual Reports<') if 'Annual Reports<' in page else page.find('Annual Reports')
    block = page[start:page.find("Governor's Interstate Indian Council", start)]
    reports = []
    for href, text in links(block):
        if re.fullmatch(r'(19|20)\d\d-\d\d', text):
            reports.append(Report(f'North Carolina Commission of Indian Affairs Annual Report, {text}', span(text), '', 'North Carolina Commission of Indian Affairs',
                                  absolute(NORTH_CAROLINA, href), 'commission-of-indian-affairs-annual-report', NORTH_CAROLINA, f'"{text}" under Annual Reports'))
    return sorted(reports, key=lambda report: report.year)


# --------------------------------------------------------------------------------------------------------------------
# Arizona

ARIZONA = 'https://gotr.azgovernor.gov/gotr/annual-reports'
series('tribal-consultation-annual-report', "the annual progress report on tribal consultation each Arizona state agency submits to the Governor's Office on Tribal Relations (A.R.S. 41-2051(C)(5))", consultation=True, per_agency=True)
series('state-museum-discoveries-report', "the Arizona State Museum's annual report under A.R.S. 41-844 (duty to report discoveries of human remains and funerary objects)")
series('tribal-relations-annual-report', "the annual report the Governor's Office on Tribal Relations (formerly the Commission of Indian Affairs) published until fiscal 2015")
ARIZONA_AGENCIES = {
    'AACIHC': 'Arizona Advisory Council on Indian Health Care', 'ACA': 'Arizona Commerce Authority',
    'ADCRR': 'Arizona Department of Corrections, Rehabilitation and Reentry', 'DCRR': 'Arizona Department of Corrections, Rehabilitation and Reentry',
    'ADEQ': 'Arizona Department of Environmental Quality', 'ADES': 'Arizona Department of Economic Security', 'DES': 'Arizona Department of Economic Security',
    'ADG': 'Arizona Department of Gaming', 'ADOG': 'Arizona Department of Gaming', 'ADHS': 'Arizona Department of Health Services',
    'ADJC': 'Arizona Department of Juvenile Corrections', 'ADOA': 'Arizona Department of Administration', 'ADOH': 'Arizona Department of Housing',
    'ADOR': 'Arizona Department of Revenue', 'ADOT': 'Arizona Department of Transportation', 'ADRE': 'Arizona Department of Real Estate',
    'AZRE': 'Arizona Department of Real Estate', 'ADVS': "Arizona Department of Veterans' Services", 'ADWR': 'Arizona Department of Water Resources',
    'AGFD': 'Arizona Game and Fish Department', 'AZGFD': 'Arizona Game and Fish Department', 'AHCCCS': 'Arizona Health Care Cost Containment System',
    'AOT': 'Arizona Office of Tourism', 'ARTS': 'Arizona Commission on the Arts', 'AZARTS': 'Arizona Commission on the Arts',
    'ASLD': 'Arizona State Land Department', 'ASPT': 'Arizona State Parks and Trails', 'AZDA': 'Arizona Department of Agriculture',
    'DCS': 'Arizona Department of Child Safety', 'DEMA': 'Arizona Department of Emergency and Military Affairs',
    'DFFM': 'Arizona Department of Forestry and Fire Management', 'DIFI': 'Arizona Department of Insurance and Financial Institutions',
    'DLLC': 'Arizona Department of Liquor Licenses and Control', 'DOHS': 'Arizona Department of Homeland Security', 'AZDOHS': 'Arizona Department of Homeland Security',
    'DPS': 'Arizona Department of Public Safety', 'FTF': 'First Things First', 'GOHS': "Arizona Governor's Office of Highway Safety",
    'GOYFF': "Arizona Governor's Office of Youth, Faith and Family", 'ICA': 'Industrial Commission of Arizona', 'LOTTERY': 'Arizona Lottery',
    'OEO': 'Arizona Office of Economic Opportunity', 'OOR': "Arizona Governor's Office of Resiliency", 'ROC': 'Arizona Registrar of Contractors',
    'AZROC': 'Arizona Registrar of Contractors', 'RUCO': 'Arizona Residential Utility Consumer Office',
}


def list_arizona(fetcher: Fetcher) -> list[Report]:
    reports = []
    for href, text in links(fetcher.text(ARIZONA)):
        url = absolute(ARIZONA, href)
        consultation = re.fullmatch(r'(\S+) Tribal Consultation Annual Report FY(\d{4})', text)
        museum = re.fullmatch(r'(\d{4}-\d{4}) ASM Report', text)
        archive = re.fullmatch(r'Annual Report (\d\d)', text)
        if consultation:
            letters, year = consultation.groups()
            agency = ARIZONA_AGENCIES[letters]
            reports.append(Report(f'{agency} Tribal Consultation Annual Report FY{year}', year, '', agency, url, 'tribal-consultation-annual-report', ARIZONA, text))
        elif museum:
            reports.append(Report(f'Duty to Report Discoveries: Annual Report by State Museum, {museum.group(1)}', span(museum.group(1)), '', 'Arizona State Museum',
                                  url, 'state-museum-discoveries-report', ARIZONA, f'"{text}" under "Duty to Report Discoveries - Annual Report by State Museum"'))
        elif archive:
            year = f'20{archive.group(1)}'
            reports.append(Report(f"Governor's Office on Tribal Relations Annual Report, {year}", year, '', "Arizona Governor's Office on Tribal Relations",
                                  url, 'tribal-relations-annual-report', ARIZONA, f'"{text}" under "2005-2015 Report Archive"'))
    return reports


# --------------------------------------------------------------------------------------------------------------------
# California, Utah, North Dakota, Wisconsin: a few reports each

CALIFORNIA = 'https://tribalaffairs.ca.gov/reports/'
series('tribal-affairs-annual-report', "the Governor's Office of Tribal Affairs' annual report on the administration's work with California Native American tribes")
series('tribal-nation-grant-fund-annual-report', "the annual report of the Tribal Nation Grant Fund, as the Governor's Office of Tribal Affairs lists it")


def list_california(fetcher: Fetcher) -> list[Report]:
    reports = []
    for href, text in links(fetcher.text(CALIFORNIA)):
        if '/wp-content/uploads/' not in href or 'Annual Report' not in text:
            continue
        grant = 'TNGF' in href
        title = f'Tribal Nation Grant Fund {text}' if grant else text
        reports.append(Report(title, span(text), '', "California Governor's Office of Tribal Affairs", absolute(CALIFORNIA, href),
                              'tribal-nation-grant-fund-annual-report' if grant else 'tribal-affairs-annual-report', CALIFORNIA, text))
    return reports


UTAH = 'https://indian.utah.gov/resources/'
series('indian-affairs-annual-report', "the Utah Division of Indian Affairs' annual report")


def list_utah(fetcher: Fetcher) -> list[Report]:
    return [Report(f'Utah Division of Indian Affairs {text}', span(text), '', 'Utah Division of Indian Affairs', absolute(UTAH, href), 'indian-affairs-annual-report', UTAH, text)
            for href, text in links(fetcher.text(UTAH)) if re.fullmatch(r'\d{4} Annual Report', text)]


NORTH_DAKOTA = 'https://www.indianaffairs.nd.gov/media-and-publications'
series('indian-affairs-commission-report', "a report of the North Dakota Indian Affairs Commission, as its publications page lists it", 'Report')
TITLED_SERIES = {'indian-affairs-commission-report'}  # one-off reports: the title ends the record's key


def list_north_dakota(fetcher: Fetcher) -> list[Report]:
    reports = []
    for href, text in links(fetcher.text(NORTH_DAKOTA)):
        if href.lower().endswith('.pdf') and re.search(r'\b(Report|Study)\b', text):
            reports.append(Report(re.sub(r'\s*\(published \d{4}\)', '', text), span(text), '', 'North Dakota Indian Affairs Commission',
                                  absolute(NORTH_DAKOTA, href), 'indian-affairs-commission-report', NORTH_DAKOTA, text))
    return reports


WISCONSIN = 'https://dcf.wisconsin.gov/node/750'
series('children-and-families-tribal-consultation-agency-highlights', "the Department of Children and Families' Agency Highlights prepared for its yearly tribal consultation", 'Report', consultation=True)


def list_wisconsin(fetcher: Fetcher) -> list[Report]:
    reports = []
    for href, text in links(fetcher.text(WISCONSIN)):
        match = re.search(r'(?:dcf-)?(?:agency-)?highlights-(\d{2,4})\.pdf$', href)
        if match and 'Highlights' in text:
            year = '20' + match.group(1)[-2:]
            reports.append(Report(f'Agency Highlights, {year} Tribal Consultation', year, '', 'Wisconsin Department of Children and Families',
                                  absolute(WISCONSIN, href), 'children-and-families-tribal-consultation-agency-highlights', WISCONSIN, text))
    return reports


# --------------------------------------------------------------------------------------------------------------------
# States, records


@dataclass
class State:
    code: str
    name: str
    lister: object
    where: str   # for each record's notes: the listing


STATES: dict[str, State] = {}


def state(code: str, name: str, where: str):
    def register(function):
        STATES[code] = State(code, name, function, where)
        return function
    return register


state('MN', 'Minnesota', "the Minnesota Legislative Reference Library's mandated reports database (lrl.mn.gov/mndocs/), on the detail page of the mandate, which gives each report's title, publisher, publication date, coverage and date received, and links the library's copy")(list_minnesota)
state('MT', 'Montana', "the Montana Governor's Office of Indian Affairs reports page (tribalnations.mt.gov/Reports)")(list_montana)
state('NM', 'New Mexico', "the New Mexico Indian Affairs Department's State-Tribal Collaboration Act annual reports page (iad.nm.gov/programs-and-funding/tribal-collaboration/annual-reports/)")(list_new_mexico)
state('WA', 'Washington', "the Washington Governor's Office of Indian Affairs Centennial Accord page (goia.wa.gov/state-tribal-relations-centennial-accord) or its home page")(list_washington)
state('OR', 'Oregon', "the Oregon Legislative Commission on Indian Services' library of government-to-government reports (oregonlegislature.gov/cis/GovToGovReports/), which gives each report's title, department, subject area and year")(list_oregon)
state('ME', 'Maine', "the Maine Indian Tribal-State Commission's library (mitsc.org) or the Maine State Law and Legislative Reference Library's directory of state reports (lldc.mainelegislature.org/Open/Rpts/)")(list_maine)
state('NC', 'North Carolina', "the North Carolina Department of Administration's American Indian Affairs page of statistics, reports and documents (doa.nc.gov)")(list_north_carolina)
state('AZ', 'Arizona', "the Arizona Governor's Office on Tribal Relations annual reports page (gotr.azgovernor.gov/gotr/annual-reports)")(list_arizona)
state('CA', 'California', "the California Governor's Office of Tribal Affairs reports page (tribalaffairs.ca.gov/reports/)")(list_california)
state('UT', 'Utah', "the Utah Division of Indian Affairs resources page (indian.utah.gov/resources/)")(list_utah)
state('ND', 'North Dakota', "the North Dakota Indian Affairs Commission's media and publications page (indianaffairs.nd.gov/media-and-publications)")(list_north_dakota)
state('WI', 'Wisconsin', "the Wisconsin Department of Children and Families' tribal consultation page (dcf.wisconsin.gov/node/750)")(list_wisconsin)


def state_folder(code: str) -> Path:
    return RESEARCH / code.lower()


def run_list(code: str, fetcher: Fetcher) -> dict:
    reports = STATES[code].lister(fetcher)
    folder = state_folder(code)
    write_csv(folder / 'reports.csv', REPORT_FIELDS, reports)
    by_series: dict[str, int] = {}
    for report in reports:
        by_series[report.series] = by_series.get(report.series, 0) + 1
    summary = {'state': code, 'reports': len(reports), 'series': by_series, 'read': TODAY}
    (folder / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    return summary


def record_for(entry: State, row: dict, key: str) -> dict:
    kind = SERIES[row['series']]
    citation: dict = {'type': 'report', 'title': row['title'], 'author': [{'literal': row['agency']}], 'genre': kind.genre}
    if row['date']:
        citation['issued'] = {'date-parts': [date_parts(row['date'])]}
    elif row['year']:
        citation['issued'] = {'date-parts': [[last_year(row['year'])]]}
    citation['URL'] = row['url']
    citation['accessed'] = {'date-parts': [date_parts(TODAY)]}
    printed = f" The listing prints: {row['printed'].rstrip('.')}." if row['printed'] else ''
    span_note = ' The year given is the last year of the period the listing names.' if '-' in row['year'] and not row['date'] else ''
    notes = (f"Part of a series: {kind.name}. Listed in {entry.where}.{printed}{span_note} Linked, not copied: the report is read on the state's site. "
             f"The report's text was not read for this record. Written by {SCRIPT}; Unverified.")
    return {
        'key': key,
        'kind': KIND,
        'citation': citation,
        'original_link': row['url'],
        'retrieved': TODAY,
        'rights': {'status': 'no-permission-needed', 'basis': 'link-only',
                   'basis_note': "A state agency's official report, cited and linked on the state's own site. Linked, not served: state agency law stays link only.",
                   'redistribution': False},
        'jurisdictions': [{'level': 'state', 'state': entry.code}],
        'topics': kind.topics,
        'access': {'open': True, 'pull_from': ['free-web']},
        'found_in': [SESSION],
        'notes': notes,
        'review': {'status': 'unverified', 'by': SCRIPT, 'date': TODAY, 'checks': [
            {'check': "Report in the state's official series: title, year and agency as the listing gives them", 'result': 'missing',
             'detail': "the listing was read; the report's text was not"}]},
    }


def run_write(code: str) -> int:
    entry = STATES[code]
    rows = read_csv(state_folder(code) / 'reports.csv')
    state_slug = slug(entry.name)
    # Records this script wrote before for the state's series are replaced, so a key that changes leaves no stale file.
    for key in {row['series'] for row in rows} | set(SERIES):
        for path in SOURCES.glob(f'*/{state_slug}-{key}-*.yaml'):
            if SESSION in path.read_text():
                path.unlink()
    used: set[str] = set()
    for row in rows:
        base = f"{state_slug}-{row['series']}-{row['year'] or 'undated'}"
        if SERIES[row['series']].per_agency:
            base += '-' + slug(re.sub(rf'^{entry.name}\s+', '', row['agency']), 8, 60)
        elif row['series'] in TITLED_SERIES:
            base += '-' + slug(row['title'], 6, 50)
        if re.search(r'\bAppendix\b', row['title']):
            base += '-appendix'
        row = {**row, 'url': urllib.parse.quote(row['url'], safe=':/?=&%#~')}
        key, count = base, 2
        while key in used:
            key, count = f'{base}-{count}', count + 1
        used.add(key)
        path = SOURCES / key[0] / f'{key}.yaml'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(record_for(entry, row, key), sort_keys=False, allow_unicode=True, width=10_000))
    return len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('step', choices=['list', 'write'])
    parser.add_argument('state', help='a postal code (OR, NM, ...) or "all"')
    parser.add_argument('--work', type=Path, default=DEFAULT_WORK, help='where pages read are cached')
    arguments = parser.parse_args()
    codes = list(STATES) if arguments.state.lower() == 'all' else [arguments.state.upper()]
    fetcher = Fetcher(arguments.work)
    for code in codes:
        if arguments.step == 'list':
            try:
                print(json.dumps(run_list(code, fetcher)))
            except Refused as refusal:
                print(json.dumps({'state': code, 'refused': str(refusal)}))
        else:
            print(json.dumps({'state': code, 'records': run_write(code)}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
