# DBeaver setup — view the database with a click-and-browse GUI

This is for anyone on the team who wants to see the data in D2's Postgres database
without writing SQL or Python. Follow each step in order.

> **Password**:
> _<owner: paste the current `doadmin` password here, or leave blank and share it over a private channel>_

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

## Step 3 — Fill in the Main tab

Use these exact values:

| Field | Value |
|---|---|
| Connect by | **Host** (already selected) |
| Host | `d2-vitals-db-do-user-36533485-0.m.db.ondigitalocean.com` |
| Port | `25060` |
| Database | `defaultdb` |
| Username | `doadmin` |
| Password | _<see password section at the top of this file>_ |
| Save password | ✅ checked |

---

## Step 4 — Enable SSL (this connection will fail without it)

1. At the top of the dialog, click the **`+ SSH, SSL, ...`** dropdown → choose **SSL**.
2. A new **SSL** tab appears. Switch to it.
3. Set **SSL mode** to **`require`** from the dropdown.
4. Leave **CA Certificate**, **Client Certificate**, **Client Private Key**, and
   **SSL Factory** all blank. (DigitalOcean uses a publicly trusted CA chain — no
   manual cert needed.)

---

## Step 5 — Test and save

1. Click **Test Connection ...** at the bottom-left of the dialog.
2. You should see a green **"Connected (XXX ms)"** popup. Click OK.
   - If you get an SSL error, double-check Step 4.
   - If you get an authentication error, double-check the password.
3. Click **Finish** to save the connection.

---

## Step 6 — Browse the data

1. The new connection appears in the **Database Navigator** panel on the left.
2. Expand: **defaultdb → Schemas → public → Tables**.
3. You'll see two tables:
   - **`vitals_readings`** — one row per second per device (raw + scored vitals).
   - **`alerts`** — subset of readings that tripped a warning/critical threshold.
4. **Right-click any table → View Data → All Rows** to open it in a spreadsheet view.
   You can sort columns by clicking headers, filter, edit cells (don't), and export
   to CSV from the right-click menu.

---

## Step 7 — Run a custom SQL query (optional)

1. Top toolbar: **SQL Editor → New SQL Editor** (or `Ctrl+Alt+Enter`).
2. Make sure the dropdown at the top of the editor says **defaultdb**.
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
Technically yes (you have admin creds), but **don't** — the worker is constantly
inserting rows and any rogue change will confuse downstream services. Treat this as
read-only.

**The connection times out.**
Either:
- Your home internet is slow / VPN is interfering — try again on a different network.
- DigitalOcean has firewall rules blocking your IP. Ask the DB owner to add `0.0.0.0/0`
  under **Cluster → Settings → Trusted Sources** (already enabled in this project).

**I get "FATAL: password authentication failed".**
The DB owner has rotated the `doadmin` password. Ask them for the new one and update
DBeaver: right-click the connection → **Edit Connection** → paste the new password.
