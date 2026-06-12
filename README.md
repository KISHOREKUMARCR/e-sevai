# PAN e-Service Portal

Web application for PAN card services — new registration, updation/correction, and the new Smart PAN card — with separate **client** and **admin** dashboards.

Frontend: HTML, CSS, JavaScript, jQuery, AJAX
Backend: Python, FastAPI
Database: PostgreSQL (auto-falls back to SQLite for quick local testing)

---

## 1. Setup

```bash
cd backend
pip install -r requirements.txt
```

### PostgreSQL
Create the database, then point the app at it (or edit `backend/database.py`):

```sql
CREATE DATABASE pan_eservice;
```

```bash
# Windows (PowerShell):  $env:DATABASE_URL="postgresql://postgres:yourpassword@localhost:5432/pan_eservice"
export DATABASE_URL="postgresql://postgres:yourpassword@localhost:5432/pan_eservice"
```

If PostgreSQL isn't reachable, the app falls back to a local SQLite file so you can still test it.

### Email notification to admin (payment alerts)
Set these (e.g. with a Gmail **app password**):

```bash
export SMTP_HOST=smtp.gmail.com
export SMTP_PORT=587
export SMTP_USER=yourgmail@gmail.com
export SMTP_PASS=your-app-password
export ADMIN_EMAIL=admin@gmail.com
```

If SMTP isn't configured, the email content is printed in the server console instead (handy during development).

## 2. Run

```bash
cd backend
uvicorn main:app --reload --port 8000
```

Open **http://localhost:8000**

## 3. Logins

| Role   | How |
|--------|-----|
| Admin  | `admin@gmail.com` / `admin@123` (seeded automatically — change it from Admin → Profile) |
| Client | Register from the home page, then log in |

## 4. Replace the Google Pay QR
A sample QR image is at `frontend/img/gpay-qr.svg`.
Save your real Google Pay scanner image as `frontend/img/gpay-qr.svg` (or drop in a PNG and update the `src` in `frontend/client.html`, payment modal section).

## 5. Flow

**Client:** Register → log in → fill profile → pick a service → fill the form and upload documents (Aadhaar*, photo*, signature, bank proof — PNG/JPG/PDF) → pay via the GPay QR modal → upload screenshot → **OK — Payment Done** → admin gets an email. If admin requests a correction (e.g. *"Aadhaar image not clear — retake"*), the message appears in My Applications (and by email) with a **Re-upload** button. When the card is issued, a **Download card** button appears.

**Admin:** Log in → approve/reject payments (Overview or Payments tab). Approving a payment opens the **review screen** automatically: all applicant details, every uploaded document previewed inline (click to enlarge; PDFs open in a tab), and the payment screenshot. From there the admin can either **send a correction message** to the client (sets status to *needs correction*, emails the client) or **upload the final PAN / Smart card** (PNG/JPG/PDF), which marks the application *completed* and emails the client. Also: profile/password update, module management, full payment list.

**Status flow:** `payment_pending → paid → in_process → (needs_correction ⇄ in_process) → completed`

## Project structure

```
pan-eservice/
├── backend/
│   ├── main.py          # FastAPI app + all API routes
│   ├── database.py      # PostgreSQL connection (SQLite fallback)
│   ├── models.py        # users, modules, applications, payments
│   ├── auth.py          # bcrypt + JWT
│   ├── email_utils.py   # admin payment notification
│   └── requirements.txt
├── frontend/
│   ├── index.html       # login / registration
│   ├── client.html      # client dashboard
│   ├── admin.html       # admin dashboard
│   ├── css/style.css
│   ├── js/{common,index,client,admin}.js
│   └── img/gpay-qr.svg  # REPLACE with your real GPay QR
└── uploads/             # photos & payment screenshots (auto-created)
```
# e-sevai
