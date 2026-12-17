# Prompt to paste into Claude on the MacBook (Mac SuperAI, Swift)

Copy `ITDESK_SYNC_SPEC.md` and `google_client.json` from this USB into the Mac SuperAI project folder first. Then paste this:

---

Add a **Shared IT Desk** to my Mac SuperAI so it uses the SAME help desk data as my Windows SuperAI through Google Drive. Follow `ITDESK_SYNC_SPEC.md` exactly. The Windows app already uses that format, so do not change the format.

1. **Google sign-in** with `google_client.json` (project superai-510509, Desktop client, loopback + PKCE, scope `drive.file email`). Token in Keychain. A "Sign in to Google" button in the help desk settings.
2. **Sync engine** (Swift, URLSession, Drive REST v3):
   * read `SuperAI IT Desk/itdesk_workspace.json` and every file in `devices/`
   * newest `_mod` wins per `_uid`
   * write ONLY this Mac's own `devices/device_<id>.json`
   * deletes as tombstones
   * the natural keys for the first join
   * the same ticket-number rule
   * attachments in `files/`
   Run it every 60 s, at start, and when the app closes. Map the shared field names to my Mac data model, and keep unknown fields.
3. **After sign-in / at start**:
   * no IT desk on Drive → create it from the Mac data
   * IT desk found, Mac not joined → ask "📂 Use old data / 🆕 Start new IT desk / Later"
   * IT desk was started new on another computer → ask "Join the new IT desk?" (save the Mac's old data as Excel in `Archive/` first)
4. **Start new IT desk**: old data (all device files, newest wins) → `.xlsx` in Drive `SuperAI IT Desk/Archive/` (Summary sheet + one sheet per table). Also export the Mac's own data. Move the old raw files into Archive. Clear the local IT desk. Create the new workspace.
5. **Settings box "Shared IT desk"**: status line ("✓ synced 10:42 – 3 received"), and buttons Sync now / Check / choose data / Start new IT desk / Open in Google Drive.
6. **Mac does NOT create tickets from Outlook e-mails anymore.** The Windows laptop collects them, so there are no duplicates. The Mac shows, edits, answers and closes tickets from the shared data.
7. **Test**, then tell me the results:
   * sign in → "Use old data" → the same tickets, assets, licences and staff counts as Windows
   * change a ticket on the Mac → it shows on Windows within 1–2 minutes, and the other way round
   * delete a note → it is gone on both
   * "Start new" → the Excel file is in Drive Archive, and Windows asks to join
