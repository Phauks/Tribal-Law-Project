#!/bin/bash
# Probe: save the Illinois Compiled Statutes' index pages as served, to learn the site's layout before the full download.
set -u
cd state-code-download
mkdir -p probe
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
i=0
for url in \
  'https://www.ilga.gov/legislation/ilcs/ilcs.asp' \
  'https://www.ilga.gov/Legislation/ILCS/Chapters' \
  'https://www.ilga.gov/legislation/ilcs/ilcs2.asp?ChapterID=2' \
  'https://www.ilga.gov/legislation/ilcs/ilcs3.asp?ActID=1&ChapterID=2' \
  'https://www.ilga.gov/legislation/ilcs/ilcs5.asp?ActID=1&ChapterID=2' \
  'https://www.ilga.gov/ftp/ILCS/' \
  'https://ilga.gov/ftp/ILCS/' \
  'https://www.ilga.gov/robots.txt'; do
  i=$((i+1))
  curl -sS -L -m 60 -A "$UA" -o "probe/$i.html" -w "$i %{http_code} %{size_download} %{url_effective}\n" "$url" >> probe/index.txt 2>&1 || echo "$i failed $url" >> probe/index.txt
  sleep 2
done
cat probe/index.txt
