# Importing scanner results

ReportX can import findings from four scanners, plus assets and services from Nmap. Every import has two steps: a **preview**, which saves nothing, and a confirmation. The preview is produced by the same code as the real import (it is rolled back), so it cannot disagree with what is saved.

## Supported exports

| Tool | Export as | Typical file |
|---|---|---|
| Nessus | the Nessus (v2) export | `.nessus` |
| Burp Suite Professional | an XML issues report (requests and responses are ignored whether or not they are included) | `.xml` |
| OWASP ZAP | the XML or JSON report | `.xml` / `.json` |
| Nuclei | `nuclei -jsonl -o results.jsonl` (a JSON array also works) | `.jsonl` |
| Nmap (assets only) | `nmap -oX scan.xml` | `.xml` |

Menu names differ between tool versions, so look for the XML/JSON export of each tool's report. Choose the tool in the dialog or leave it on automatic detection.

## What the import does

- **One finding per scanner rule** (Nessus plugin, Burp issue type, ZAP alert, Nuclei template), linked with an "affects" relationship to every host, service or site where it appeared. A rule seen on ten hosts is one finding that lists ten assets.
- Findings start as **Needs review**. Scanners produce false positives; nothing is marked confirmed for you, and the scanner's severity is only a starting point.
- Title, description, severity, CWE, CVSS vector (the score is recomputed from the vector), references and the scanner's suggested fix (kept as a remediation) are copied. Reference links are kept only if they are `http(s)` links or CVE ids.
- **Unknown hosts and sites are added as `Discovered`**, never `In scope`, so a scan cannot widen the scope you declared. Assets you already have are reused (matched by name, then address) and keep their type, status and notes.
- Web issues are grouped by site (scheme, host and port). The individual URLs and parameters are listed in the finding's reproduction steps.
- **Informational results are skipped** unless you tick the box. They are most of a typical Nessus or Nuclei export.
- **Re-importing is safe.** A rule imported before is recognised, and only new links are added. Anything you edited (title, status, severity, text) is left alone.

## What it deliberately does not import

HTTP requests and responses, Nessus plugin output, ZAP attack strings and evidence, Nuclei request/response dumps. They can contain credentials and client data. Attach curated evidence to a finding yourself.

## Safety limits

Files are parsed with `defusedxml` (entities and external references are refused). Maximum 25 MB, 5,000 distinct rules, 50,000 rule/location pairs in a file and 2,000 locations per rule. Text is stripped of control characters, HTML is converted to plain text and nothing from a scan is stored as markup. Imports require a signed-in owner of the assessment and are refused on archived assessments (previews still work).

## Known limits

- The importers were built and tested against synthetic files that follow each tool's documented format. Export formats change between tool versions, so try a small real export first and report anything that does not parse.
- Nessus: only the `NessusClientData_v2` format. Burp: the XML report, not the HTML one. ZAP: the traditional XML and JSON reports.
- Nmap script (NSE) output is not imported.
