# Billing, Plans & Invoices (NimbusDesk)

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
