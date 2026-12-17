# Shared IT Desk on Google Drive — format for the Mac SuperAI (Swift)

The Windows SuperAI (`D:\SuperAI\tools\itdesk_sync.py`) already uses this format.
The Mac SuperAI must do **exactly the same**, so both computers (and any new one) show the same IT desk.

---

## 1. Google sign-in

* Use an OAuth client of the **same Google Cloud project `superai-510509`**. Google's `drive.file` permission only shows files made by the same project, so a client from another project sees nothing.
* Easiest: use the same **Desktop app** client as Windows (`google_client.json`, copied next to this file). The loopback sign-in works on macOS: open the browser, listen on `http://127.0.0.1:<port>`, use PKCE, then exchange the code. This is the same flow as `tools/phone_sync.py → login()`.
* Scope: `https://www.googleapis.com/auth/drive.file email`
* Store the token in the macOS Keychain, never on Drive.

## 2. Files on Google Drive

```
SuperAI IT Desk/                         (folder, in My Drive)
├── itdesk_workspace.json                which IT desk this is
├── devices/
│   ├── device_<id>.json                 ONE file per computer (Windows laptop, Mac, ...)
│   └── ...
├── files/                               attachments, flat; file NAME = relative path
│   ├── tickets/4/photo_1_20261008_090125.jpg
│   ├── signatures/sig_2_1791207021.png
│   └── contracts/7/LPO 145 BAY GROVE BIMAGE.pdf
└── Archive/                             old IT desks: Excel + "raw files" folders
```

**Rule 1: a computer writes ONLY its own `devices/device_<id>.json`.** It reads everyone's files. This means two computers can never overwrite each other.

`<id>` is a random 12-character hex string. Create it once per computer and keep it in local settings. If the app finds it is running on a different computer than the one that created the id (for example after restoring a backup), it must make a new id.

### itdesk_workspace.json
```json
{"id": "9e1b3f7687aa4be19a2da532ad20a3d0", "name": "METAC IT Desk 2026", "created": 1792472692700,
 "created_by": "Windows REHAN-LAPTOP", "format": 1}
```

### devices/device_<id>.json
```json
{
  "format": 1,
  "workspace": "9e1b3f7687aa4be19a2da532ad20a3d0",
  "device": "Mac Rehan-MacBook-Air",
  "device_id": "4b43584250f4",
  "platform": "mac",
  "updated": 1792472900123,
  "rows": {
    "tickets":      { "<uid>": { ...record... }, ... },
    "ticket_notes": { ... },
    "assets": { ... }, "software": { ... }, "asset_history": { ... }, "software_assign": { ... },
    "people": { ... }, "contracts": { ... }, "vendors": { ... }, "checklists": { ... },
    "network_targets": { ... }, "remote_pcs": { ... }, "remote_sessions": { ... }
  }
}
```
Ignore any device file whose `workspace` is not the current workspace id.

### A record
Every record has three special fields:

| field | meaning |
|---|---|
| `_uid` | 32-character hex, the same on every computer. Make a new one when a record is created. |
| `_mod` | time of the last change, in milliseconds since 1970 (UTC) |
| `_by`  | name of the computer that made that change, e.g. `"Mac Rehan-MacBook-Air"` |

A deleted record: `{"_uid": "...", "_mod": 1792..., "_by": "...", "_deleted": true}`. Keep deleted records for 60 days, then drop them.

All other fields are the record's columns. Their names are listed in section 5. Rules:

* Times (`created`, `updated`, `due`, `closed`, `time`, `received`) are **seconds** since 1970, as numbers (e.g. `1791435839.0`).
* `id` is the record number. For tickets this is the **ticket number** people see.
* Links to other records use **two fields**: the number (`"ticket_id": 12`) **and** the link by uid (`"ticket_id_uid": "<uid of the ticket>"`). **Always resolve links with `<field>_uid`.** The number can differ between computers for a moment.
* File paths are written as `"{DATA}/tickets/4/photo_1.jpg"`. Replace `{DATA}/` with the local data folder. `tickets.files` is a JSON list as a string: `"[\"{DATA}/tickets/4/a.jpg\"]"`. `contract.files` uses `||` between paths.
* **Fields you don't know: keep them** and write them back unchanged. Windows does the same with Mac-only fields.

## 3. Sync (every 60 seconds, at start, and when the app closes)

1. Download `itdesk_workspace.json`. If its id is not the one this Mac joined, stop and ask the user (section 4).
2. List `devices/`. Download the files whose `modifiedTime` changed (cache the rest).
3. **Newest wins.** For every `_uid`, take the version with the highest `_mod` across all device files. If two versions have the same `_mod`, take the copy from the file whose `device` equals the record's `_by`.
4. **Local changes.** Keep for every record the hash of how it looked at the last sync and the `_mod` of that version. Then:
   * a record was changed here → `_mod = now`, `_by = this Mac`
   * a new record here → new `_uid`, `_mod = now`
   * a record was deleted here → tombstone with `_mod = now`
   * **Safety:** if a whole table is suddenly empty here, treat it as lost data, NOT as deletes. Download it again.
5. **Apply the other computers' changes.** For every best record whose `_mod` is newer than the version this Mac has, insert it, update it, or delete it locally.
6. **First time together.** A local record without a `_uid` that matches a not-yet-linked Drive record by its natural key gets that Drive record's `_uid`, and the Drive version wins. Natural keys:

   | table | natural key (first one that has values) |
   |---|---|
   | tickets | `source_id`, else `created`+`subject` |
   | ticket_notes | `ticket_id_uid`+`time`+`text` |
   | assets | `serial`, else `tag` |
   | software | `name` |
   | asset_history | `asset_id_uid`+`time`+`action` |
   | software_assign | `software_id_uid`+`asset_id_uid`+`given` |
   | people | `email` |
   | contracts | `source_id`, else `provider`+`account`+`name` |
   | vendors | `source_id`, else `company`+`subject` |
   | checklists | `kind`+`person`+`day` |
   | network_targets | `host`+`port` |
   | remote_pcs | `name` |
   | remote_sessions | `pc`+`started` |

7. **Ticket numbers must be the same everywhere.** Sort all live tickets by (`created`, `_uid`). Go through them in that order. Each ticket keeps the number it wants (the `id` of its best version). If that number is already taken by an earlier ticket in the list, it gets the next free number (the highest wanted number + 1, counting up). Then renumber local tickets to those numbers, and also update `notes.ticket_id` and `tickets.parent`. Every computer computes the same result.
8. **Upload.** If anything changed or was received, write this Mac's full record set (every live record + tombstones, with their `_mod`/`_by`) to its own `devices/device_<id>.json`.
9. **Attachments.** Every 10 minutes, or after a change: upload local files under tickets/, signatures/, contracts/, vendors/ that are not yet in `files/`. Download the ones that are missing here. The Drive file name is the relative path. Skip files over 60 MB.

## 4. New computer / Start new — the questions to the user

After Google sign-in (and at every start):

| What Drive has | What to do |
|---|---|
| no `SuperAI IT Desk/itdesk_workspace.json` | Create a workspace from this computer's data (no question). |
| a workspace, this computer not joined yet | Ask **"📂 Use old data" / "🆕 Start new IT desk" / "Later"**. Show the name, record counts, and last change (time and computer). |
| a workspace with a different id than this computer joined | Someone pressed "Start new" on another computer. Ask **"Join the new IT desk?"** First save this computer's old data as Excel in `Archive/` (name: `<Computer> (before joining the new IT desk) <yyyy-mm-dd HHMM>.xlsx`), then clear the local IT desk and join. |

**Use old data:** remember the workspace id, clear the uid map, then sync (step 6 links the same records, so nothing is duplicated).

**Start new IT desk** (ask for a name, then confirm):
1. Combine all device files (newest wins), drop deleted records, and export to Excel: a Summary sheet plus one sheet per table, with dates readable. Upload it to `Archive/<old name> - archive <yyyy-mm-dd HHMM>.xlsx`.
2. Move the old device files and the old `itdesk_workspace.json` into `Archive/<old name> - raw files <yyyy-mm-dd HHMM>/`.
3. Export this computer's own data to Excel as well: `Archive/<Computer> (this computer) <date>.xlsx`. Keep a local backup copy too.
4. Clear the local IT desk tables. Ticket numbers start again at 1.
5. Write a new `itdesk_workspace.json` (new id, name, created, created_by), then sync. This uploads this Mac's empty device file.

The other computers see the new id and ask "Join the new IT desk?".

## 5. Tables and fields (names as used on Windows)

Use these names in the JSON. The Mac can store them however it likes.

**tickets**: id, created, updated, requester, email, dept, subject, details, category, priority, status, assigned, due, solution, source, source_id, closed, device, advice, files, phone, location, acked, gps, place, csat, parent (+parent_uid)

**ticket_notes**: id, ticket_id (+ticket_id_uid), time, author, text

**assets**: id, tag, type, brand, model, serial, name, purchase, warranty, price, supplier, status, user, email, dept, location, since, condition, os, cpu, ram, disk, notes, source, last_seen, created, updated, emp_id, mobile, job, holder_type, company, return_due

**software**: id, name, vendor, kind, seats, start, expiry, cost, currency, reference, portal, account, contact, notes, detect, installed, created, updated

**asset_history**: id, asset_id (+asset_id_uid), time, action, user, by, note, software, form_no, details, sig

**software_assign**: id, software_id (+uid), asset_id (+uid), user, email, given, removed

**people**: email (key), name, project, licence, created, source

**contracts**: id, provider, name, account, ctype, start, expiry, cost, note, renewed_count, last_renewed, source_id, files, main_account, location, service_no

**vendors**: id, company, email, category, subject, received, folder, files, advice, rating, notes, source_id

**checklists**: id, kind, person, email, dept, day, created, items (JSON text), done, notes

**network_targets**: id, name, host, kind, port, site, important, enabled. Live state (state/since/fails/last_ms/last_check) is NOT shared.

**remote_pcs**: id, name, person, addr, note

**remote_sessions**: id, pc, person, addr, method, started, note

## 6. E-mail tickets: only ONE computer collects them

Windows and Mac both read the same Outlook mailbox, but Outlook's message ids are different on Windows and on Mac. If both collect `[IT-TICKET]` e-mails, every e-mail becomes **two** tickets.

So choose one collector. Recommended: the Windows laptop (IT desk > ticket inbox auto-scan on). On the Mac, turn **off** "create tickets from Outlook". The Mac shows, answers and closes tickets from the shared data, and its replies and solutions sync back.
