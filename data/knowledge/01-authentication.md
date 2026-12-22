# Authentication & SSO (NimbusDesk Admin Guide)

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
