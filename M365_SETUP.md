# Connect SuperAI to Microsoft 365 / Intune (read-only) – one time, ~10 minutes

SuperAI only **reads** (devices, compliance, licences, MFA, users). The permissions below are all `Read`, so it
cannot change anything in your tenant.

1. Open **https://entra.microsoft.com** → **Identity → Applications → App registrations → New registration**
   - Name: `SuperAI (read-only)`
   - Supported account types: **Accounts in this organizational directory only**
   - Redirect URI: leave empty → **Register**
2. On the app's **Overview** page copy:
   - **Application (client) ID**
   - **Directory (tenant) ID**
3. **Authentication** → at the bottom **Allow public client flows = Yes** → **Save**
   (needed for the "device code" sign-in).
4. **API permissions** → **Add a permission** → **Microsoft Graph** → **Delegated permissions** → tick:
   - `User.Read`, `User.Read.All`, `Directory.Read.All`, `Device.Read.All`
   - `DeviceManagementManagedDevices.Read.All`
   - `Reports.Read.All`, `AuditLog.Read.All`, `Organization.Read.All`

   → **Add permissions** → **Grant admin consent for <your company>** → Yes.
5. In SuperAI: **🎫 IT desk → 🔗 Connections**: paste the Tenant ID and Client ID → **Sign in to Microsoft 365**.
   A browser opens at microsoft.com/devicelogin – type the code SuperAI shows, sign in with your admin account.
6. Done. Use the **☁ Microsoft 365 / Intune** tab, or ask in chat:
   "which laptops are not in Intune?", "who has no MFA?", "how many licences are unused?"

Notes
- "Inactive users" (last sign-in) and "MFA status" need an **Entra ID P1** licence (included in Microsoft 365
  Business Premium / E3 / E5). Without it these two reports show a permission message – the others still work.
- "AD PCs not in Intune" also needs the RSAT **Active Directory** PowerShell module on your laptop and the laptop on
  the company network.
- The sign-in is stored only on your laptop (`data\m365_token.json`). Delete that file to sign out.
