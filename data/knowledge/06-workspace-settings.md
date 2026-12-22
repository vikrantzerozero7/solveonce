# Workspace Settings, Members & Directory Sync (NimbusDesk)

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
