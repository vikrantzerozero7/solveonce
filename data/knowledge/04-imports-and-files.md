# Imports, Attachments & Files (NimbusDesk)

## CSV import wizard
Contacts and ticket imports use a five-step wizard: upload, preview, column mapping, validation and commit. Supported file types are CSV and TSV. Files must be UTF-8 encoded; legacy encodings such as Windows-1252 are accepted only if the wizard can transcode them cleanly, and accented characters may otherwise be garbled.

Dates are the most common validation failure. By default the wizard runs Auto-detect on date columns, which assumes US-style MM/DD/YYYY when values are ambiguous. For each date column, users can switch from Auto-detect to a fixed format such as DD/MM/YYYY, MM/DD/YYYY, YYYY-MM-DD or a custom pattern. Spreadsheets sometimes store dates as serial numbers (for example 45658); those are not recognized as dates by the importer and should be converted to ISO 8601 before upload.

Partially failed imports keep successfully validated rows and let the user download a CSV of failed rows. After fixing the file, the Retry failed rows action re-validates only those rows. Import runs appear under Data → Import history with status, duration and row counts.

## Attachments
Attachments can be added to tickets, conversations and knowledge articles. Per-file limits depend on the plan:
- Starter: 10 MB
- Growth: 25 MB
- Business: 100 MB
- Enterprise: 250 MB

Limits are cached in the user session when it is created. After a plan change or upgrade, admins should sign out and back in to pick up new entitlement limits before retrying large uploads. Files over the limit are rejected with HTTP 413 (file_too_large). Users can split large PDFs or paste an external link into the attachment URL field.

## Storage and retention
Workspace storage starts at 50 GB on Growth and scales with seat count. Deleted attachments are moved to Trash and permanently removed after 30 days. Audit exports include attachment metadata but not file contents.
