# DBeaver setup — view the database with a click-and-browse GUI

This is for anyone on the team who wants to see the data in D2's Postgres database
(**Supabase** or any Postgres host) without writing SQL or Python. Follow each step in order.

> **Credentials**  
> Use the **database password** from **Supabase → Project Settings → Database** (reset there if unsure). Prefer sharing secrets over a private channel, never in public repos.

---

## Step 1 — Download and install DBeaver

1. Go to https://dbeaver.io/download/
2. Download **DBeaver Community Edition** for Windows / macOS / Linux (it's free).
3. Run the installer. When it asks about installer options:

   | Option | Pick | Why |
   |---|---|---|
   | **Associate .sql files** | ✅ Yes | Lets you double-click any `.sql` file (like our migration) to open it in DBeaver. |
   | **Associate .sqlite files** | ❌ No | We don't use SQLite. Skip. |
   | **Add Windows Defender exclusion** | ❌ No | Tiny startup speedup not worth the security tradeoff. |

4. Finish the install and launch DBeaver.

---

## Step 2 — Create a new connection

1. In DBeaver, top-left menu: **Database → New Database Connection** (or click the
   plug-with-+ icon in the toolbar).
2. In the picker, select **PostgreSQL**, then click **Next**.
3. If DBeaver asks to **download driver files**, click **Download** and wait
   ~5 seconds. This installs the PostgreSQL JDBC driver.

---

## Step 3 — Fill in the Main tab (Supabase)

Copy values from **Supabase → Connect → Database → Connection string** (or Connection pooling URI and split into fields). Typical pooler/session settings:

| Field | Value |
|---|---|
| Connect by | **Host** |
| Host | Your **pooler** host, e.g. `aws-0-<REGION>.pooler.supabase.com` (see dashboard) |
| Port | **`5432`** (session pooler) or **`6543`** if you use transaction pooler — match the URI Supabase gives you |
| Database | **`postgres`** (unless your project uses another DB name) |
| Username | Often **`postgres.<project-ref>`** for the pooler; use exactly what Supabase prints |
| Password | Database password from project settings |
| Save password | ✅ checked |

Direct host `db.<project-ref>.supabase.co` is **IPv6-only** in many regions; the **pooler** usually behaves better from IPv4‑only networks.

---

## Step 4 — Enable SSL

Managed Postgres (**Supabase**) requires TLS.

1. At the top of the dialog, click the **`+ SSH, SSL, ...`** dropdown → choose **SSL**.
2. Switch to the **SSL** tab.
3. Set **SSL mode** to **`require`** from the dropdown.
4. You can leave CA / client cert fields blank unless your org mandates them (Supabase uses a public PKI chain for server verification).

---

## Step 5 — Test and save

1. Click **Test Connection ...** at the bottom-left of the dialog.
2. You should see a green **"Connected (XXX ms)"** popup. Click OK.
   - If you get authentication errors, re-copy user/password from Supabase (**no stray `@`** in password field — paste carefully).
   - If SSL fails, confirm **SSL mode = require**.
3. Click **Finish** to save the connection.

---

## Step 6 — Browse the data

1. The new connection appears in the **Database Navigator** panel on the left.
2. Expand: **postgres → Schemas → public → Tables**.
3. Important tables include:
   - **`vitals_readings`** — ingested + scored vitals (main stream output).
   - **`alerts`** — alert rows from the scoring path.
   - **`patients`**, **`devices`**, **`patient_device_assignments`** — domain data for REST `/api` routes.
4. **Right-click any table → View Data → All Rows** to open it in a spreadsheet view.
   You can sort columns by clicking headers, filter, and export to CSV from the right-click menu.

---

## Step 7 — Run a custom SQL query (optional)

1. Top toolbar: **SQL Editor → New SQL Editor** (or `Ctrl+Alt+Enter`).
2. Make sure the editor is bound to **`postgres`** (or your DB name).
3. Paste a query, e.g.:

   ```sql
   -- Device summary
   SELECT device_id,
          COUNT(*)        AS readings,
          MIN(ts)         AS first_seen,
          MAX(ts)         AS last_seen,
          AVG(pulse)      FILTER (WHERE contact_ok) AS avg_pulse,
          AVG(blood_oxygen) FILTER (WHERE contact_ok) AS avg_spo2
   FROM vitals_readings
   GROUP BY device_id
   ORDER BY last_seen DESC;
   ```

4. Press **Ctrl+Enter** (or click the orange ▶ button) to run.

---

## Common questions

**Can I edit the data?**  
Technically yes if your role allows it, but **avoid manual edits** on hot paths — the worker inserts constantly; use seed scripts or the app for controlled changes.

**The connection times out.**  
Try the **pooler** host, another network, or disable VPN. Confirm the password was not rotated.

**I get "FATAL: password authentication failed".**  
Reset the database password in Supabase and update DBeaver: right-click the connection → **Edit Connection** → paste the new password.
