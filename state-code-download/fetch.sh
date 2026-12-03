#!/bin/bash
# Probe: save the Illinois Compiled Statutes' index pages as served, to learn the site's layout before the full download.
# ilga.gov omits its intermediate certificate (as cga.ct.gov does), so fetch it from the address the server's certificate names.
set -u
cd state-code-download
mkdir -p probe
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
echo | openssl s_client -connect www.ilga.gov:443 -servername www.ilga.gov 2>/dev/null | openssl x509 -noout -text > probe/cert.txt
issuer=$(grep -o 'CA Issuers - URI:[^ ]*' probe/cert.txt | head -1 | sed 's/CA Issuers - URI://')
echo "issuer certificate: $issuer" > probe/index.txt
curl -sS -m 60 -o probe/intermediate.der "$issuer"
(openssl x509 -inform DER -in probe/intermediate.der -out probe/intermediate.pem 2>/dev/null || cp probe/intermediate.der probe/intermediate.pem)
cat /etc/ssl/certs/ca-certificates.crt probe/intermediate.pem > probe/bundle.pem
i=0
for url in \
  'https://www.ilga.gov/legislation/ilcs/ilcs.asp' \
  'https://www.ilga.gov/Legislation/ILCS/Chapters' \
  'https://www.ilga.gov/legislation/ilcs/ilcs2.asp?ChapterID=2' \
  'https://www.ilga.gov/legislation/ilcs/ilcs3.asp?ActID=1&ChapterID=2' \
  'https://www.ilga.gov/legislation/ilcs/ilcs5.asp?ActID=1&ChapterID=2' \
  'https://www.ilga.gov/ftp/ILCS/' \
  'https://www.ilga.gov/robots.txt'; do
  i=$((i+1))
  curl -sS -L -m 60 --cacert probe/bundle.pem -A "$UA" -o "probe/$i.html" -w "$i %{http_code} %{size_download} %{url_effective}\n" "$url" >> probe/index.txt 2>&1 || echo "$i failed $url" >> probe/index.txt
  sleep 2
done
rm -f probe/bundle.pem
cat probe/index.txt
