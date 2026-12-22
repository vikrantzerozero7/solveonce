"""Generate the synthetic SolveOnce dataset (tickets, playbook, KB docs).

Everything in this file is fictional and deterministic. No real customer data
is used anywhere. Run with:

    python scripts/generate_dataset.py
"""

from __future__ import annotations

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
KB = DATA / "knowledge"

COMPANIES = [
    "Acme Robotics",
    "Blue Harbor Health",
    "Cedar & Finch",
    "Driftline Logistics",
    "Evergreen Labs",
    "Fable Retail",
    "Granite Works",
    "Helio Energy",
    "Ironwood Legal",
    "Juniper Travel",
    "Kite Financial",
    "Lumen Studios",
    "Maple Analytics",
    "Northstar Freight",
    "Opal Fashion",
    "Pinecrest Schools",
]
PLANS = ["Growth", "Business", "Enterprise"]
PEOPLE = [
    "Dana Whitfield",
    "Marcus Lee",
    "Priya Raman",
    "Sofia Alvarez",
    "Tom Becker",
    "Aisha Khan",
    "Liam O'Connor",
    "Mei Chen",
    "Noah Williams",
    "Ravi Patel",
    "Elena Petrova",
    "Jonas Weber",
    "Grace Kim",
    "Omar Haddad",
    "Chloe Martin",
    "Ethan Brooks",
]


def _email(name: str, company: str) -> str:
    first = name.split()[0].lower()
    slug = "".join(ch for ch in company.lower() if ch.isalpha())[:10]
    return f"{first}@{slug}.example"


FAMILIES = [
    {
        "key": "sso_login_loop",
        "title": "SSO / SAML login loop",
        "category": "Authentication",
        "priority": "high",
        "kb_doc": "01-authentication.md",
        "symptoms": "identity provider users bounce between IdP and NimbusDesk sign-in, SAML assertion expired, login loop after redirect",
        "fix": "In Admin → Security → Single Sign-On, enable the 5-minute SSO clock skew tolerance and re-sync the IdP metadata from the identity provider. Confirm the ACS URL is https://app.nimbusdesk.example/sso/saml/acs and the Entity ID matches, save, then ask an affected user to retry in a private window.",
        "memory_summary": "Enable the 5-minute SSO clock skew tolerance in Admin → Security → Single Sign-On, re-sync IdP metadata, and verify the ACS URL https://app.nimbusdesk.example/sso/saml/acs. Ask the user to retry in a private window.",
        "markers": ["clock skew", "re-sync", "ACS URL"],
        "diagnostics": [
            {
                "tool": "admin_get_sso_settings",
                "finding": "SAML assertion validity window is 60 seconds and clock skew tolerance is 0. IdP server time is 4m12s ahead of NimbusDesk.",
            },
            {
                "tool": "admin_get_idp_metadata",
                "finding": "ACS URL matches the workspace. IdP metadata was last synced 63 days ago and the IdP signing certificate was rotated 5 days ago.",
            },
            {
                "tool": "auth_get_login_events",
                "finding": "14 failed assertions in the last 30 minutes, all with reason=assertion_expired; password fallback logins succeed.",
            },
        ],
        "variants": [
            {
                "details": {"idp": "Okta"},
                "subject": "Users stuck in a login loop after SSO redirect",
                "body": "Hi team, since this morning everyone at {company} who signs in through {idp} gets bounced back to the NimbusDesk login page with 'SAML assertion expired'. Nothing changed on our side and our workspace owner can still use a backup password. Can you help us get SSO working again? We are on the {plan} plan.",
            },
            {
                "details": {"idp": "Microsoft Entra ID"},
                "subject": "SAML assertion expired when staff open NimbusDesk",
                "body": "Our {company} staff authenticate with {idp}. Starting yesterday, clicking the NimbusDesk tile in the app launcher redirects to the IdP and then straight back to the login page with an 'assertion expired or clock skew' message. It happens to everyone in the tenant, including on a brand new laptop. Our IdP admin says nothing changed. Can you advise? Account is on {plan}.",
            },
            {
                "details": {"idp": "Google Workspace"},
                "subject": "SSO redirects back to sign-in page",
                "body": "Hello support, users at {company} cannot get into NimbusDesk via {idp} SSO today. They see the Google sign-in screen, get authenticated, and end up back on our login page with a SAML assertion expired error. Our IT lead checked the IdP certificate and it was renewed a few days ago. Is there a setting on the NimbusDesk side that needs updating? Plan: {plan}.",
            },
        ],
    },
    {
        "key": "webhook_signature_401",
        "title": "Webhook deliveries failing with 401",
        "category": "Integrations",
        "priority": "high",
        "kb_doc": "03-webhooks-and-api.md",
        "symptoms": "outbound webhook deliveries fail with 401 unauthorized, X-Nimbus-Signature mismatch, signing secret rotated, receiver rejects webhook",
        "fix": "Copy the current signing secret from Settings → Developer → Webhooks into the receiving service and verify the HMAC-SHA256 signature over the raw request body using the timestamp header. Redeploy the receiver, then replay the failed deliveries from the webhook delivery log.",
        "memory_summary": "Copy the current signing secret from Settings → Developer → Webhooks, verify HMAC-SHA256 over the raw request body (not parsed JSON) with the timestamp header, redeploy the receiver, and replay failed deliveries from the delivery log.",
        "markers": ["signing secret", "raw request body", "HMAC", "replay"],
        "diagnostics": [
            {
                "tool": "webhook_get_endpoint_status",
                "finding": "Endpoint https://hooks.{domain}/nimbus responds 401 to 84% of deliveries. NimbusDesk receives the 401 within 120 ms, before the event payload is processed.",
            },
            {
                "tool": "webhook_get_recent_deliveries",
                "finding": "401 responses contain receiver header x-signature-status=invalid. Deliveries signed with the previous secret returned 200 until yesterday.",
            },
            {
                "tool": "webhook_check_signing_secret_rotation",
                "finding": "Signing secret was rotated 2 days ago. Rotation keeps the previous secret valid for 24 hours only; the grace window has expired.",
            },
        ],
        "variants": [
            {
                "details": {"domain": "acmerobotics"},
                "subject": "All our webhook deliveries started returning 401",
                "body": "Our ticketing sync at {company} suddenly fails for every NimbusDesk webhook. The receiver logs show HTTP 401 and 'X-Nimbus-Signature mismatch'. We did not change the receiver code, but our security team did rotate a token in NimbusDesk a couple of days ago. Deliveries are piling up in the dashboard. How do we restore them without losing events? ({plan} plan)",
            },
            {
                "details": {"domain": "blueharbor"},
                "subject": "Webhook signature verification failing after secret rotation",
                "body": "Hi, we use NimbusDesk webhooks to create tickets in our own service. Since rotating the webhook secret in Settings, every callback returns 401 unauthorized. I copied the new secret into our .env and restarted, but the signature check still fails. Maybe we are hashing the wrong value? Could you confirm how the signature is computed and how to replay the missed events? Account: {company}, {plan}.",
            },
            {
                "details": {"domain": "cedarfinch"},
                "subject": "NimbusDesk webhooks return 401 to our endpoint",
                "body": "All events from our {company} workspace are failing with 401 at our receiver. The raw delivery shows X-Nimbus-Signature 't=...,v1=...' but our HMAC check does not match. We rotated the signing secret 48 hours ago and suspect stale configuration. We are on {plan} and need the failed deliveries replayed.",
            },
        ],
    },
    {
        "key": "invoice_vat_address",
        "title": "Invoice shows wrong billing address / VAT ID",
        "category": "Billing",
        "priority": "medium",
        "kb_doc": "02-billing.md",
        "symptoms": "invoice PDF has old billing address or missing VAT tax ID, need corrected invoice, legal entity changed, reissue invoice",
        "fix": "Update the legal name, billing address and VAT/tax ID under Organization → Billing → Billing details. Then open Billing → Invoices, choose the affected invoice and click Reissue invoice: NimbusDesk automatically creates a credit note for the old invoice and issues a corrected one with the new details.",
        "memory_summary": "Update legal name, address and VAT ID in Organization → Billing → Billing details, then reissue the invoice from Billing → Invoices. NimbusDesk creates a credit note automatically; existing invoices are not edited in place.",
        "markers": ["Billing details", "Reissue", "credit note"],
        "diagnostics": [
            {
                "tool": "billing_get_profile",
                "finding": "Billing profile still holds the pre-move street address and an empty VAT ID field; the finance contact email is current.",
            },
            {
                "tool": "billing_get_invoice",
                "finding": "Invoice status is PAID and finalized. Issued invoices are immutable; NimbusDesk uses credit notes plus a reissued invoice to correct them.",
            },
            {
                "tool": "billing_check_tax_fields",
                "finding": "Workspace country is DE, so a VAT ID is required for reverse-charge invoicing. Validation accepts EU VAT format and verifies it with VIES on save.",
            },
        ],
        "variants": [
            {
                "details": {"invoice": "INV-2026-0841"},
                "subject": "Invoice {invoice} has our old address and no VAT ID",
                "body": "Hi billing, we moved offices last month and our paid invoice {invoice} still shows the old Hamburg address. It is also missing our VAT ID DE{company} so our finance team cannot reclaim the tax. What is the fastest way to get a corrected invoice without losing our payment record? We are on {plan}.",
            },
            {
                "details": {"invoice": "INV-2026-0917"},
                "subject": "Need VAT ID added to invoices for {company}",
                "body": "Our accounts payable team rejected invoice {invoice} because the legal entity name is shortened and the VAT number field is blank. Can you update our billing profile and send a new PDF? If the old invoice needs to be cancelled first, please tell us the exact steps so our side can approve it. Plan: {plan}.",
            },
            {
                "details": {"invoice": "INV-2026-0773"},
                "subject": "Wrong billing address on PDF invoice",
                "body": "Hello, the invoice PDF we downloaded for {company} lists our previous registered office and an outdated tax number. I already tried editing it in the invoice view but there is no edit button. How do we correct our billing details and reissue the document for our auditor? ({plan} subscription)",
            },
        ],
    },
    {
        "key": "seat_count_sync",
        "title": "Seat count out of sync after removing users",
        "category": "Billing",
        "priority": "medium",
        "kb_doc": "02-billing.md",
        "symptoms": "billing seat count still high after removing or deactivating users, SCIM directory sync, seat usage not updated, overcharged for seats",
        "fix": "Permanently delete the removed members under Settings → Members (deactivated members still hold a seat) and click Sync seat count in Settings → Billing → Subscriptions. If SCIM is connected, run a directory sync from Settings → Directory Sync first. Seat usage reconciles within 15 minutes and unused seat time is prorated on the next invoice.",
        "memory_summary": "Permanently delete removed members in Settings → Members, run Directory Sync if SCIM is connected, then click Sync seat count in Settings → Billing → Subscriptions. Usage reconciles in 15 minutes and unused seats are prorated next cycle.",
        "markers": ["Members", "Sync seat count", "prorated"],
        "diagnostics": [
            {
                "tool": "billing_get_subscription",
                "finding": "Subscription has 50 growth seats, 47 active, 6 deactivated members still marked as seat_holders=true.",
            },
            {
                "tool": "scim_get_directory_status",
                "finding": "SCIM directory sync last ran 9 days ago and is enabled. Deactivated users in the IdP were soft-deactivated, not removed.",
            },
            {
                "tool": "billing_get_usage_events",
                "finding": "Seat usage meter counts deactivated members until they are deleted; no automatic sync has run since the plan change.",
            },
        ],
        "variants": [
            {
                "details": {"seats": "12"},
                "subject": "Billed for {seats} seats even though we removed people",
                "body": "We removed {seats} contractors from {company} last week, but Billing still shows the higher seat count and our latest invoice includes all of them. In the members list they appear as deactivated rather than gone. Is there a way to force the seat count to sync before the next invoice runs? We are on {plan}.",
            },
            {
                "details": {"seats": "8"},
                "subject": "Seat usage not updating after offboarding",
                "body": "Our Admin → Members page shows {seats} fewer people after offboarding, yet the subscription page reports the old quantity. We use SCIM with Entra ID and users were disabled there too. How do we reconcile the seat usage and make sure next month's bill is right? ({company}, {plan})",
            },
            {
                "details": {"seats": "15"},
                "subject": "Overcharged for seats after team restructure",
                "body": "Hello, {company} reduced its team by {seats} seats this month. I deactivated the accounts but the usage meter never moved. We need to release those {seats} seats and get the unused portion prorated. Could you share the exact steps to sync seat count? Plan: {plan}.",
            },
        ],
    },
    {
        "key": "email_notifications_missing",
        "title": "Notification emails not arriving",
        "category": "Notifications",
        "priority": "high",
        "kb_doc": "05-notifications-and-email.md",
        "symptoms": "users do not receive NimbusDesk notification emails, custom sending domain not verified, SPF DKIM DMARC records missing, emails quarantined or suppressed",
        "fix": "Add the DNS records for the sending domain under Settings → Email → Sending domain (SPF include spf.nimbusdesk.example, DKIM CNAME, DMARC), click Verify domain, then check Settings → Email → Suppression list for blocked recipients. Resend any missed notifications from the Email delivery log.",
        "memory_summary": "Add SPF (include spf.nimbusdesk.example), DKIM CNAME and DMARC records in Settings → Email → Sending domain, click Verify domain, clear the Suppression list if needed, then resend from the Email delivery log.",
        "markers": ["SPF", "DKIM", "Verify domain", "Suppression list"],
        "diagnostics": [
            {
                "tool": "email_get_sending_domain",
                "finding": "Sending domain status is pending_verification. SPF and DKIM records are missing; DMARC record exists.",
            },
            {
                "tool": "email_get_delivery_log",
                "finding": "Emails to customer domain were accepted, then deferred with dkim=none spf=none. Notification events themselves were generated correctly.",
            },
            {
                "tool": "email_get_suppression_list",
                "finding": "Two recipients on the affected domain were auto-suppressed after repeated bounces during a previous outage.",
            },
        ],
        "variants": [
            {
                "details": {"domain": "blueharborhealth.example"},
                "subject": "No one is receiving NimbusDesk notification emails",
                "body": "In-app notifications work, but none of our agents at {company} get the email alerts since we added our own sending domain {domain}. Our mail admin checked the DNS zone and could not find SPF or DKIM entries for NimbusDesk. Some addresses may also be blocked from an earlier bounce storm. How do we fix delivery and resend the missed emails? We are on {plan}.",
            },
            {
                "details": {"domain": "driftline.example"},
                "subject": "Customer notification emails land in spam / missing",
                "body": "Hello support, customer replies and ticket notifications from our {company} workspace are not reaching users at {domain}. The delivery log says dkim=none and spf=none for our custom sending domain. Could you tell us which DNS records to add and whether suppressed recipients need to be cleared manually? ({plan} plan)",
            },
            {
                "details": {"domain": "lumenstudios.example"},
                "subject": "Email notifications stopped after adding custom sender domain",
                "body": "We configured our own sender domain {domain} for {company} last week and since then notification emails are silent. The settings page shows 'pending verification'. Our IT team needs the exact SPF, DKIM and DMARC values to add, plus how to resend the backlog once verified. Plan: {plan}.",
            },
        ],
    },
    {
        "key": "csv_import_date_format",
        "title": "CSV import fails on date format",
        "category": "Imports",
        "priority": "medium",
        "kb_doc": "04-imports-and-files.md",
        "symptoms": "CSV import validation error invalid date DD/MM/YYYY, Excel serial date, encoding error, rows rejected during contacts import",
        "fix": "In the import wizard, map the date column explicitly and choose the custom format DD/MM/YYYY (or whichever format your file uses) instead of Auto-detect. Export the file as UTF-8 CSV, replace Excel serial dates with ISO 8601 (YYYY-MM-DD) if any remain, then upload and click Retry failed rows.",
        "memory_summary": "Map the date column manually in the import wizard (custom format DD/MM/YYYY instead of Auto-detect), save the CSV as UTF-8, convert Excel serial dates to ISO 8601 YYYY-MM-DD, and retry failed rows.",
        "markers": ["date column", "DD/MM/YYYY", "UTF-8", "Retry failed rows"],
        "diagnostics": [
            {
                "tool": "import_get_job",
                "finding": "Import job failed validation on 418 of 620 rows with error invalid_date. Auto-detect guessed MM/DD/YYYY, but the file uses DD/MM/YYYY.",
            },
            {
                "tool": "import_inspect_failed_rows",
                "finding": "Failed rows include dates up to 31/12/2025 and a few Excel serial numbers such as 45658. File encoding is Windows-1252.",
            },
            {
                "tool": "import_get_options",
                "finding": "The wizard supports explicit column formats per import; encoding must be UTF-8 for reliable parsing.",
            },
        ],
        "variants": [
            {
                "details": {"rows": "620"},
                "subject": "CSV contact import rejects {rows} rows as invalid date",
                "body": "Trying to import {rows} contacts into {company}. The wizard finishes mapping, then fails validation on most rows with 'invalid date'. Our spreadsheet shows dates like 05/03/2026 and 21/02/2026, which should be day/month/year. Can you tell us how to get the importer to accept these? We are on {plan}.",
            },
            {
                "details": {"rows": "1,150"},
                "subject": "Date format error during contact import from Excel",
                "body": "Hi, we exported an Excel sheet to CSV and the NimbusDesk import says invalid date on {rows} lines. Some date cells in the CSV look like 45998 instead of normal dates, probably Excel serial numbers. Also the names with accents show as garbled characters. What should we change in the wizard and the file? ({plan} plan)",
            },
            {
                "details": {"rows": "340"},
                "subject": "Imported CSV only partially succeeds - date column rejected",
                "body": "Our lead list import for {company} accepted 80 rows and rejected {rows} with invalid_date. The dates in the CSV are DD/MM/YYYY and some rows contain text accents. The wizard left the date column on automatic detection. Is there a manual format option or a template we should follow? Account: {plan}.",
            },
        ],
    },
    {
        "key": "api_rate_limit_429",
        "title": "API rate limit 429 after plan upgrade",
        "category": "API",
        "priority": "high",
        "kb_doc": "03-webhooks-and-api.md",
        "symptoms": "REST API returns 429 rate_limit_exceeded, limits seem too low for plan, calls fail in bursts after upgrading, missing Retry-After handling",
        "fix": "Regenerate the workspace API key in Settings → API keys so the upgraded plan entitlements sync, then update your client to honor the Retry-After header with exponential backoff and use the /batch endpoints for bulk writes. Confirm the new per-minute limit on the response X-RateLimit-Limit header; the plan change can take up to 10 minutes to propagate.",
        "memory_summary": "After an upgrade, regenerate the API key in Settings → API keys to refresh plan entitlements (can take up to 10 minutes), honor Retry-After with exponential backoff, and use /batch endpoints for bulk writes.",
        "markers": ["Retry-After", "exponential backoff", "/batch", "API key"],
        "diagnostics": [
            {
                "tool": "api_get_key_metadata",
                "finding": "API key was created 74 days ago under the old Growth plan; entitlement cache still reports 120 requests/min instead of the Business limit of 600.",
            },
            {
                "tool": "api_get_rate_limit_events",
                "finding": "Bursts of 240 requests in 10 seconds hit 429 with code=rate_limit_exceeded. Retry-After header was returned, but client retried immediately 4 times.",
            },
            {
                "tool": "api_get_endpoint_usage",
                "finding": "92% of calls are single-record PATCH requests; /batch endpoints allow up to 100 records per request.",
            },
        ],
        "variants": [
            {
                "details": {"limit": "120"},
                "subject": "API still limited to {limit} requests/minute after upgrade",
                "body": "We upgraded {company} to {plan} two days ago, but our integration still gets HTTP 429 rate_limit_exceeded and the response header says X-RateLimit-Limit: {limit}. Our sync also retries immediately when it sees a 429. Is there something we need to refresh on the API credentials, and what is the recommended retry approach?",
            },
            {
                "details": {"limit": "240"},
                "subject": "429 errors during bulk contact sync",
                "body": "Hello, our nightly job for {company} started failing with 429 Too Many Requests after we moved to {plan}. The docs say the new plan should be much higher than {limit} requests per minute. We reuse an old API token. How do we get the higher quota and what is the cleanest way to send thousands of updates without getting throttled?",
            },
            {
                "details": {"limit": "300"},
                "subject": "rate_limit_exceeded on all endpoints since upgrade",
                "body": "Support, we are on the {plan} plan at {company} and still hitting a limit of {limit} calls per minute with code rate_limit_exceeded. Nothing changed in the token since last quarter. Also, when a 429 happens our worker just loops and makes it worse. Please advise on refreshing the entitlement and batching requests. Plan: {plan}.",
            },
        ],
    },
    {
        "key": "dashboard_timezone",
        "title": "Dashboard timestamps in wrong timezone",
        "category": "Settings",
        "priority": "low",
        "kb_doc": "06-workspace-settings.md",
        "symptoms": "dashboard charts and ticket timestamps off by hours, reports in UTC instead of local time, scheduled report timezone mismatch",
        "fix": "Set the workspace default under Settings → General → Time zone and any personal override under Profile → Preferences → Display time zone. Reports and exports use the workspace time zone, so choose the same zone there and reload the dashboard to clear the cached date bucket.",
        "memory_summary": "Update Settings → General → Time zone for the workspace and Profile → Preferences → Display time zone for personal overrides, keep reports in the same zone, then reload the dashboard to clear cached date buckets.",
        "markers": ["Time zone", "Profile → Preferences", "workspace"],
        "diagnostics": [
            {
                "tool": "settings_get_workspace",
                "finding": "Workspace time zone is UTC. Ticket created_at values are stored in UTC as documented.",
            },
            {
                "tool": "settings_get_user_preferences",
                "finding": "Three users have a personal Display time zone override set to Asia/Kolkata; the dashboard date-bucket cache is keyed to the workspace zone.",
            },
            {
                "tool": "report_get_schedule",
                "finding": "Scheduled weekly report is configured for 08:00 UTC and displays the same UTC buckets; no issue with data freshness.",
            },
        ],
        "variants": [
            {
                "details": {"city": "Bengaluru", "offset": "+5:30"},
                "subject": "Dashboard times off by {offset} hours",
                "body": "Our team in {city} at {company} sees dashboard timestamps and 'today' counts shifted by {offset} hours compared with our local clock. Ticket detail pages show the right time for some people but not others. Scheduled exports also cut off at the wrong point in the day. Is this a workspace setting or a per-user preference? ({plan} plan)",
            },
            {
                "details": {"city": "Berlin", "offset": "+1"},
                "subject": "Analytics charts showing UTC instead of local time",
                "body": "Since we started using scheduled reports at {company}, every chart buckets conversations by UTC instead of our {city} time ({offset}). Some teammates already set a personal timezone but the dashboard still looks wrong, especially around midnight. How do we align workspace, users and reports to the same time zone? Plan: {plan}.",
            },
        ],
    },
    {
        "key": "two_factor_reset",
        "title": "2FA reset / lost authenticator",
        "category": "Authentication",
        "priority": "high",
        "kb_doc": "01-authentication.md",
        "symptoms": "user lost phone or authenticator app, TOTP code rejected, cannot sign in due to two-factor authentication, new employee phone, recovery codes lost",
        "fix": "The workspace owner signs in and resets the member's 2FA from Settings → Members → select user → Security → Reset two-factor. The user then signs in with their password and re-enrolls TOTP by scanning the new QR code. Support cannot bypass 2FA without the workspace owner's written approval.",
        "memory_summary": "Workspace owner resets the member's 2FA in Settings → Members → [user] → Security → Reset two-factor; the member signs in and re-enrolls TOTP with the new QR code. Requires workspace owner approval.",
        "markers": ["Reset two-factor", "workspace owner", "re-enroll"],
        "diagnostics": [
            {
                "tool": "auth_get_user_mfa",
                "finding": "User has TOTP enrolled on a device from March; recovery codes count is 0. MFA is required by workspace policy.",
            },
            {
                "tool": "auth_get_workspace_roles",
                "finding": "Workspace has two owners; the user requesting the reset is not an owner but their manager is.",
            },
            {
                "tool": "auth_get_support_policy",
                "finding": "Support cannot clear MFA factors directly. Owner self-service reset is logged in the audit trail and forces the member to enroll again.",
            },
        ],
        "variants": [
            {
                "details": {"device": "iPhone"},
                "subject": "Locked out after losing my {device} - need 2FA reset",
                "body": "Hi, I replaced my {device} and the NimbusDesk authenticator codes are gone. My recovery codes were in a drawer that got lost during an office move. I am a sales manager at {company}; our workspace owner is traveling today. What is the process to reset two-factor authentication so I can log in again? Plan: {plan}.",
            },
            {
                "details": {"device": "Android phone"},
                "subject": "Authenticator app wiped - cannot complete sign in",
                "body": "One of our new hires at {company} factory-reset their {device} and lost the TOTP authenticator setup. NimbusDesk rejects every code and asks for a recovery code we do not have. We have workspace owner access on our side. Can you tell us how the owner resets 2FA for this member, and what the user must do afterwards? Account plan: {plan}.",
            },
            {
                "details": {"device": "old laptop"},
                "subject": "Need to reset two-factor for a team member",
                "body": "A billing admin at {company} saved their TOTP secret only on an {device} that no longer boots. They are locked out of NimbusDesk and our support chat. We do not want to disable 2FA for the whole workspace. Is there a targeted reset an owner can do, and will the user need to re-enroll? ({plan})",
            },
        ],
    },
    {
        "key": "password_reset_expired",
        "title": "Password reset link expired or invalid",
        "category": "Authentication",
        "priority": "medium",
        "kb_doc": "01-authentication.md",
        "symptoms": "password reset link says expired or invalid, user clicked reset email too late, reset link already used, SSO enforced so local reset not applicable",
        "fix": "Password reset links are single-use and expire after 30 minutes. Ask the user to request a fresh link from the sign-in page using Forgot password and open it in the same browser within 30 minutes. If the workspace enforces SSO, they must reset through the identity provider instead; an admin can also resend a fresh reset email from Settings → Members → Send password reset.",
        "memory_summary": "Reset links are single-use and expire after 30 minutes. Have the user request a new link via Forgot password (or an admin resend it from Settings → Members) and open it within 30 minutes; with SSO enforced, reset at the IdP instead.",
        "markers": ["30 minutes", "single-use", "Forgot password", "identity provider"],
        "diagnostics": [
            {
                "tool": "auth_get_password_reset_tokens",
                "finding": "Last token for the user was issued 74 minutes ago and already consumed once. TTL is 30 minutes and tokens are single-use.",
            },
            {
                "tool": "auth_get_workspace_sso",
                "finding": "Workspace has SSO enabled with 'Enforce SSO' OFF, so local password login is allowed.",
            },
            {
                "tool": "auth_get_email_suppression",
                "finding": "User's email domain is not suppressed and recent reset email was delivered 74 minutes ago.",
            },
        ],
        "variants": [
            {
                "details": {"minutes": "74"},
                "subject": "Password reset link expired before I could use it",
                "body": "I requested a password reset for my {company} NimbusDesk account {minutes} minutes ago because I was away from my desk. When I clicked the email link just now it said 'this reset link is invalid or has expired'. I tried clicking it twice in case it was a glitch. How do I get a working link? We are on {plan}.",
            },
            {
                "details": {"minutes": "45"},
                "subject": "Reset password email link says invalid",
                "body": "Hello, our office manager at {company} received a password reset email {minutes} minutes after requesting it and the link shows 'expired or already used'. We do have SSO configured but not enforced, and they normally use a NimbusDesk password. Can an admin send a new reset email, or how long are these links valid? ({plan} plan)",
            },
        ],
    },
    {
        "key": "attachment_upload_limit",
        "title": "Attachment upload fails over size limit",
        "category": "Files",
        "priority": "medium",
        "kb_doc": "04-imports-and-files.md",
        "symptoms": "attachment upload fails with 413 or file too large, PDF over plan limit, upload stuck at 100%, plan quota not reflecting after upgrade",
        "fix": "Check the plan attachment limit (Starter 10 MB, Growth 25 MB, Business 100 MB, Enterprise 250 MB). Have an admin sign out and back in so the new limit applies after an upgrade, then retry the upload. For files above the limit, split the PDF or share a link via the attachment URL field instead.",
        "memory_summary": "Plan attachment limits are Starter 10 MB, Growth 25 MB, Business 100 MB, Enterprise 250 MB. After an upgrade, have an admin refresh their session, retry the upload, or split the PDF / use an attachment link.",
        "markers": ["attachment limit", "refresh", "split", "link"],
        "diagnostics": [
            {
                "tool": "files_get_plan_limits",
                "finding": "Plan limits: Starter 10 MB, Growth 25 MB, Business 100 MB, Enterprise 250 MB. Workspace was upgraded from Growth to Business 20 minutes ago.",
            },
            {
                "tool": "files_get_upload_attempts",
                "finding": "Three uploads of a 42 MB PDF returned 413 file_too_large; the admin session still carries the cached Growth entitlement of 25 MB.",
            },
            {
                "tool": "files_get_storage_usage",
                "finding": "Workspace storage is 3.1 GB of 100 GB; no storage quota issue. Attachment URL field accepts external links.",
            },
        ],
        "variants": [
            {
                "details": {"size": "42 MB"},
                "subject": "Uploading a {size} PDF fails with 413 error",
                "body": "We upgraded {company} to {plan} this morning so we could attach larger customer contracts, but uploading a {size} PDF to a ticket still fails with HTTP 413 'file exceeds attachment limit'. The plan comparison says our new tier should allow much larger files. Do I need to change a setting or wait for something to refresh? ({plan})",
            },
            {
                "details": {"size": "30 MB"},
                "subject": "File too large error on {size} attachment after upgrade",
                "body": "Hi support, our team at {company} cannot upload {size} scan bundles to conversations. We were on a lower plan and just upgraded to {plan}, yet the error still says the limit is 25 MB. I already tried from two browsers. Is there a way to apply the new attachment limit right away, or a workaround for today's deadline?",
            },
        ],
    },
    {
        "key": "duplicate_charge_refund",
        "title": "Duplicate charge / refund request",
        "category": "Billing",
        "priority": "high",
        "kb_doc": "02-billing.md",
        "symptoms": "charged twice for same month, duplicate invoice paid by card, need refund for duplicate payment, proration charge looked like duplicate",
        "fix": "Check Billing → Payments for two settled charges in the same billing period. If one is a legitimate proration charge from added seats, explain it; otherwise confirm the duplicate charge, void the duplicate invoice, and issue a refund from Billing → Payments → Refund. Card refunds settle in 5–10 business days and a receipt is emailed automatically.",
        "memory_summary": "Verify duplicate settled charges in Billing → Payments (distinguish seat proration), then issue a refund from Billing → Payments → Refund, void the duplicate invoice, and note refunds settle in 5–10 business days.",
        "markers": ["duplicate charge", "refund", "5–10 business days", "void"],
        "diagnostics": [
            {
                "tool": "billing_get_payments",
                "finding": "Two settled card charges of $2,388.00 on 2026-12-04 with different payment IDs, both linked to the same invoice period and no seat-change proration events.",
            },
            {
                "tool": "billing_get_invoices",
                "finding": "Invoice INV-2026-0991 was charged by both the scheduled retry job and a manual pay action; both payments settled.",
            },
            {
                "tool": "billing_get_refund_policy",
                "finding": "Duplicate payments are refunded to the original card; support can issue the refund and void the duplicate invoice in one flow. Settlement takes 5–10 business days.",
            },
        ],
        "variants": [
            {
                "details": {"amount": "$2,388.00"},
                "subject": "Charged {amount} twice this month",
                "body": "Our card statement shows two settled charges of {amount} from NimbusDesk on the same day for {company}. We only have one active subscription on the {plan} plan and did not add seats. The Billing → Payments page lists both payments with different IDs. Please refund the duplicate as soon as possible; our finance close is on Friday.",
            },
            {
                "details": {"amount": "$1,194.00"},
                "subject": "Duplicate payment on invoice - refund needed",
                "body": "Hello billing, invoice INV-2026-1022 for {company} was paid twice by corporate card ({amount} each). One was our scheduled payment and I think the other was a manual retry that also went through. Can you confirm it is a duplicate charge, cancel or void the extra invoice, and refund it to the same card? How long will the refund take? ({plan} plan)",
            },
        ],
    },
]

KNOWLEDGE_DOCS = {
    "01-authentication.md": """# Authentication & SSO (NimbusDesk Admin Guide)

NimbusDesk supports local email/password sign-in, SAML 2.0 single sign-on (Okta, Microsoft Entra ID, Google Workspace), and TOTP two-factor authentication.

## Single sign-on
Configure SSO under Admin → Security → Single Sign-On. NimbusDesk expects:
- ACS URL: https://app.nimbusdesk.example/sso/saml/acs
- Entity ID: https://app.nimbusdesk.example/saml/metadata
- NameID format: emailAddress

IdP metadata can be uploaded or fetched from a metadata URL. Both the IdP signing certificate and the metadata should be refreshed whenever the identity provider rotates keys. SAML assertions are validated against the NotBefore and NotOnOrAfter conditions. Workspaces with short-lived assertions may see failures when IdP clocks and NimbusDesk clocks differ; the SSO settings page exposes a clock skew tolerance option for this reason.

When "Enforce SSO" is enabled, all members must sign in through the identity provider and local password sign-in is disabled. SSO enforcement is off by default.

## Two-factor authentication
Workspace owners can require TOTP 2FA for all members under Admin → Security → Authentication policy. Members enroll a TOTP authenticator app and receive ten single-use recovery codes at enrollment. Recovery codes can be regenerated from Profile → Security and old codes are invalidated immediately.

Workspace owners and admins with the Security permission can manage member factors from Settings → Members. Security policy requires that support staff never clear an MFA factor directly; only a workspace owner can initiate a reset for a member after verifying the request in the admin UI. Reset operations are written to the audit log.

## Password reset
The sign-in page's "Forgot password?" flow sends a time-limited email link. Reset links are single-use and short-lived. Links opened in a different browser session or after their lifetime are rejected with an "invalid or expired" message. Workspace admins can trigger a reset email for a member from Settings → Members.

## Login event log
Admins can review authentication events under Admin → Security → Login events. Events include SAML failures (assertion_expired, invalid_signature, clock_skew) and password login outcomes.
""",
    "02-billing.md": """# Billing, Plans & Invoices (NimbusDesk)

## Plans and metering
NimbusDesk is billed per active seat on monthly or annual terms. Plans: Starter, Growth, Business, Enterprise. Seat counts are reconciled nightly and whenever an admin triggers a manual sync.

Adding seats mid-cycle creates a prorated one-time charge for the remaining days of the current billing period. Removing seats creates a prorated credit on the next invoice. Seat usage counts active members and deactivated members that still hold a seat assignment; permanently deleted members release their seat.

## Billing profile and tax
The legal name, registered address, billing email and VAT/tax ID live under Organization → Billing → Billing details. Tax IDs for EU workspaces are validated against VIES when saved. Changing billing details affects future invoices. Finalized invoices are immutable and are never edited in place: to correct details on an issued invoice, NimbusDesk issues a credit note for the old invoice and reissues the invoice with the current profile.

## Invoices and payments
Invoices are available under Billing → Invoices as PDFs. Payment methods can be cards or ACH/wire with invoice terms. Automatic payment retries run up to three times over five days. In rare cases a scheduled charge and a manual payment action can both settle; these appear as two distinct payment IDs within the same billing period. Card refunds are sent to the original payment method and usually settle in 5 to 10 business days. Voided invoices remain visible with a VOID watermark for audit purposes.

## Subscriptions
The Subscriptions page displays the current plan, seat quantity and renewal date. The Sync seat count action asks the billing service to recompute seat usage immediately; changes are typically reflected within 15 minutes. Discounts, coupons and trial extensions are configured under Subscriptions → Discounts.

## Refund policy
Duplicate payments, accidental upgrades within 24 hours without usage, and billing errors are eligible for refund by support or billing admins. Seat proration charges are not refunds; they can be explained and, if needed, offset by removing seats. Refund requests are logged with the approver and reason code.
""",
    "03-webhooks-and-api.md": """# Webhooks & REST API (NimbusDesk Developer Guide)

## Outbound webhooks
Register endpoints under Settings → Developer → Webhooks. Each endpoint has a signing secret (whsec_...) that can be rotated. During rotation the previous secret remains valid for 24 hours, after which only the new secret signs deliveries.

Deliveries include:
- X-Nimbus-Signature: t=<unix timestamp>,v1=<hex digest>
- X-Nimbus-Event: event type
- X-Nimbus-Delivery: unique delivery ID

The signature is HMAC-SHA256 over the string `<timestamp>.<raw request body>` using the signing secret. Receivers must compute the digest over the raw request body bytes, before JSON parsing or middleware that rewrites the payload. A signature mismatch should be answered with 401. Deliveries that receive non-2xx responses are retried with exponential backoff for 24 hours and can be replayed manually from Settings → Developer → Webhook delivery logs, either individually or all failed deliveries for an endpoint.

## REST API authentication
Create API keys under Settings → API keys. Keys inherit the workspace plan entitlements. Plan changes can take up to 10 minutes to propagate to existing keys; rotating/creating a new key forces immediate entitlement refresh. Send the key as `Authorization: Bearer nk_live_...`.

## Rate limits and retries
Rate limits are applied per workspace per minute and are listed in response headers:
- X-RateLimit-Limit
- X-RateLimit-Remaining
- X-RateLimit-Reset
- Retry-After (included on 429 responses)

Clients should honor Retry-After using exponential backoff with jitter and should not retry immediately. Bulk operations should use the /batch endpoints (up to 100 records per request) instead of sending individual requests in parallel. 429 responses return error code rate_limit_exceeded.

## Webhook event types
ticket.created, ticket.updated, conversation.message_added, contact.created, contact.updated, import.completed. Payloads are JSON:API style with a top-level data object and metadata containing event ID and workspace ID.
""",
    "04-imports-and-files.md": """# Imports, Attachments & Files (NimbusDesk)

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
""",
    "05-notifications-and-email.md": """# Notifications & Email Delivery (NimbusDesk)

## Notification channels
In-app notifications are always enabled. Email notifications, mobile push and Slack/Teams integrations are configured under Settings → Notifications. Per-agent notification preferences are under Profile → Notifications.

## Custom sending domain
By default email is sent from notify@mail.nimbusdesk.example. Workspaces on Business and Enterprise plans can add a custom sending domain under Settings → Email → Sending domain. To improve deliverability, publish three DNS records at your domain provider:
- SPF TXT record that includes spf.nimbusdesk.example
- DKIM CNAME records generated by NimbusDesk for your domain
- DMARC TXT record (start with p=none)

After DNS records are visible, click Verify domain. Verification can take up to 48 hours due to DNS propagation but usually completes in minutes. Until verification completes, outbound email uses the shared NimbusDesk sender and may show dkim=none and spf=none for the custom domain in the delivery log.

## Delivery log and suppression list
The Email delivery log lists every outbound message with status delivered, deferred, bounced or rejected and includes authentication results (SPF/DKIM/DMARC). Hard bounces and spam complaints add addresses to the Suppression list automatically. Suppressed addresses are skipped until removed manually from Settings → Email → Suppression list. Missed notifications can be resent from the delivery log (single message or all failed messages in a time range).

## Troubleshooting checklist
Check notification settings and event subscriptions, verify the sending domain records, inspect the delivery log for authentication results and suppression, and confirm the recipient's mail server is not greylisting. NimbusDesk retries soft bounces for 72 hours.
""",
    "06-workspace-settings.md": """# Workspace Settings, Members & Directory Sync (NimbusDesk)

## Members and roles
Members are managed under Settings → Members. Roles are owner, admin, agent and viewer. Owners can manage billing and security; admins can manage members and channels. Removing a member can be done in two ways:
- Deactivate: blocks sign-in immediately, keeps history, and retains the seat assignment so that work can be reassigned.
- Delete permanently: removes the account from the workspace and releases the seat. Reassign open tickets first.

## SCIM directory sync
Workspaces on Business and Enterprise can connect Okta or Microsoft Entra ID via SCIM under Settings → Directory Sync. Directory sync runs hourly by default and can be triggered manually with Run sync now. Disabling a user in the identity provider soft-deactivates the NimbusDesk account; it does not delete it, so the member continues to occupy a seat until deleted or offboarded in NimbusDesk. Deprovisioning events from the IdP are logged under Directory Sync → Sync log.

## Time zones and locale
Date storage is UTC everywhere. The workspace default time zone is configured under Settings → General → Time zone. Each member can override their display zone under Profile → Preferences → Display time zone. Dashboards aggregate data into date buckets using the viewer's effective time zone (personal override if set, otherwise workspace default); buckets are cached for 10 minutes. Scheduled reports and CSV exports always use the workspace time zone. Changing a time zone does not move underlying timestamps; reload the dashboard after changing the setting to rebuild cached buckets.

## Audit log
Administrative actions including member changes, SSO configuration updates, MFA resets and billing profile edits are recorded in Admin → Audit log with actor, timestamp and before/after values.
""",
    "07-support-playbook.md": """# SolveOnce Support Operations Playbook (Fictional)

This playbook describes how support agents at a NimbusDesk customer use the SolveOnce workflow.

## Principles
1. Search before solving. Check shared memory and the knowledge base before running diagnostics or asking the customer for more information.
2. One verified fix becomes every agent's memory. When a resolution is confirmed, save it to the Meko datapack as a durable learning.
3. Human in the loop for new learnings. First-time fixes are reviewed by a human support lead before they are written to shared memory. Reused fixes that were already verified do not need re-approval.
4. Show your work. Every ticket stores a decision trace with the searches, diagnostic tool calls, approvals and token usage behind the reply.

## Escalation matrix
- Priority high: first response within 1 hour; escalation to the on-call engineer after 4 hours without a verified fix.
- Priority medium: first response within 4 hours; escalation after 1 business day.
- Priority low: first response within 1 business day.
- Security or 2FA lockout requests require workspace owner confirmation before any reset.

## Learning format
Approved fixes are stored with a family tag, the symptom description, the concrete step-by-step resolution and the approving agent. Example: `[SOLUTION][family: sso_login_loop] When SSO users loop ... Fix: ...`

## Metrics we track
- First-time vs repeat resolution: steps, latency and tokens.
- Memory reuse rate: percentage of repeat tickets auto-resolved from a prior verified fix.
- Escalation rate and customer satisfaction.
- Token spend per resolved ticket, measured by the context engine.
""",
}


def slugify(text: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else "-" for ch in text).strip("-")[:40]


def main() -> None:
    rng = random.Random(20261207)
    DATA.mkdir(parents=True, exist_ok=True)
    KB.mkdir(parents=True, exist_ok=True)

    # deterministic assignments without repeats for the first pass
    company_cycle = COMPANIES[:]
    people_cycle = PEOPLE[:]
    rng.shuffle(company_cycle)
    rng.shuffle(people_cycle)

    tickets = []
    ground_truth = {}

    # Build first-occurrence tickets first (ids 1001..1012), then second and third
    # variants interleaved across families.
    first_tickets = []
    second_tickets = []
    third_tickets = []
    for fam_idx, fam in enumerate(FAMILIES):
        for v_idx, variant in enumerate(fam["variants"]):
            company = company_cycle[(fam_idx * 2 + v_idx) % len(company_cycle)]
            person = people_cycle[(fam_idx // 2 + fam_idx + v_idx) % len(people_cycle)]
            plan = PLANS[(fam_idx + v_idx) % len(PLANS)]
            details = {
                "company": company,
                "plan": plan,
                "requester": person,
                "first": person.split()[0],
                **variant["details"],
            }
            body = variant["body"].format(**details)
            subject = variant["subject"].format(**details)
            rec = {
                "ticket_id": "",
                "family": fam["key"],
                "subject": subject,
                "body": body,
                "customer": company,
                "requester_name": person,
                "requester_email": _email(person, company),
                "plan": plan,
                "channel": ["email", "portal", "chat"][(fam_idx + v_idx) % 3],
                "priority": fam["priority"],
                "first_occurrence": v_idx == 0,
                "variant": v_idx + 1,
                "details": variant["details"],
            }
            if v_idx == 0:
                first_tickets.append(rec)
            elif v_idx == 1:
                second_tickets.append(rec)
            else:
                third_tickets.append(rec)

    ordered = first_tickets + second_tickets + third_tickets
    for idx, rec in enumerate(ordered, start=1):
        rec["ticket_id"] = f"TCK-{1000 + idx}"
        tickets.append(rec)
        ground_truth[rec["ticket_id"]] = {
            "family": rec["family"],
            "title": next(f["title"] for f in FAMILIES if f["key"] == rec["family"]),
            "markers": next(f["markers"] for f in FAMILIES if f["key"] == rec["family"]),
            "fix": next(f["fix"] for f in FAMILIES if f["key"] == rec["family"]),
            "first_occurrence": rec["first_occurrence"],
        }

    playbook = []
    for fam in FAMILIES:
        playbook.append(
            {
                "family": fam["key"],
                "title": fam["title"],
                "category": fam["category"],
                "priority": fam["priority"],
                "kb_doc": fam["kb_doc"],
                "symptoms": fam["symptoms"],
                "fix": fam["fix"],
                "memory_text": f"[SOLUTION][family:{fam['key']}] Verified fix for {fam['title'].lower()}. Symptoms: {fam['symptoms']}. Resolution: {fam['memory_summary']}",
                "markers": fam["markers"],
                "diagnostics": fam["diagnostics"],
            }
        )

    (DATA / "tickets.json").write_text(json.dumps(tickets, indent=2), encoding="utf-8")
    (DATA / "ground_truth.json").write_text(json.dumps(ground_truth, indent=2), encoding="utf-8")
    (DATA / "playbook.json").write_text(json.dumps(playbook, indent=2), encoding="utf-8")

    for name, content in KNOWLEDGE_DOCS.items():
        (KB / name).write_text(content.strip() + "\n", encoding="utf-8")

    print(f"Wrote {len(tickets)} tickets ({sum(1 for t in tickets if t['first_occurrence'])} first, "
          f"{sum(1 for t in tickets if not t['first_occurrence'])} repeat), "
          f"{len(playbook)} playbook families, {len(KNOWLEDGE_DOCS)} knowledge docs.")


if __name__ == "__main__":
    main()
