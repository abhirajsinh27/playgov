# PlayGov — Gujarat Municipal Sports & Attendance Portal

**PlayGov** is a modern, full-stack web application designed for residents of Ahmedabad (and municipal areas across Gujarat) to discover public sports complexes, register for sporting disciplines by uploading certified doctor's fitness clearance letters, and check-in/check-out digitally with automated attendance tracking.

---

## 🚀 Key Features

1. **Authentication & Role-Based Access Control**:
   - **`super_admin`** (System Owner): Full control. Can manage accounts, complexes, sports, and registrations; destructive removals also remove linked operational records.
   - **`admin`** (Sports Officers): Can review pending citizen registrations, inspect doctor clearance letters, approve/reject applications, and view attendance reports. Cannot operate the entry kiosk or alter staff roles.
   - **`complex_manager`**: Operates the attendance kiosk and manages the details, sport catalog, and schedules for their assigned sports complex only.
   - **`citizen`** (Athletes & Residents): Can explore complexes, register for sports, upload doctor fitness certificates, and view their attendance history. Citizens cannot check themselves in or out.
   - **Zero Privilege Escalation**: Public registration is strictly locked to `citizen`. Government staff & admin accounts can only be provisioned by the Super Admin.
   - Access JWTs expire after 15 minutes; rotating, opaque refresh tokens are held in an HttpOnly cookie and can be revoked per session or account. The frontend keeps access state in memory only.
2. **Facility & Sports Catalog**:
   - Public directory of Ahmedabad Municipal Corporation (AMC) sports arenas (e.g. Sardar Patel Stadium, Sabarmati Riverfront, Kankaria Sports Complex, Vastrapur Arena).
   - Expandable disciplines list (Badminton, Swimming, Cricket, Tennis, Skating, Squash, etc.).
   - Complex managers can edit basic complex details, add sports, edit sport names/descriptions/prices, and set attendance schedules from the Facilities catalog in the admin dashboard. The backend prevents managing another complex. Super admins can delete complexes and sports; linked attendance, registrations, and uploaded registration letters are removed, while managers assigned to a deleted complex are unassigned.
3. **Registration with Medical Fitness Clearance**:
   - Citizen selects facility and sport.
   - Uploads certified medical clearance certificate issued by an MBBS doctor (JPEG/PNG/PDF ≤ 2 MiB).
   - Real-time status tracker (`pending`, `approved`, `rejected`).
   - A citizen may submit one application per sport and complex in each India calendar month. Once approved and paid, that enrollment is active for one calendar month from payment; expired enrollments are removed from the manager's active-member list and kiosk eligibility. Citizens see an expiry reminder during the final seven days and can renew after expiry.
   - Each sport has one monthly membership price. Checkout charges that price for the full monthly membership; hourly and per-session pricing are not used.
   - Super admins can create a citizen application with a medical clearance upload. It still starts pending and unpaid and follows the normal approval and payment workflow.
   - Super admins can delete registrations and accounts. Deleting an account also deletes its registrations and attendance; the acting super admin cannot delete their own account.
4. **Admin Review & Decision Workflow**:
   - Municipal admin reviews pending applications and views uploaded medical certificates directly via a high-resolution viewer/modal.
   - Instant 1-click **Approve** or **Reject** actions with notification alerts.
5. **Automated Digital Attendance**:
   - Each sport has a daily India Standard Time attendance window. The complex manager kiosk can record entry only during that window, and the server records an automatic check-out timestamp at the scheduled end when attendance next syncs.
   - The app logs attendance; physical exit enforcement requires facility staff or access-control equipment.
   - During sport registration, citizens choose face-kiosk entry (explicit consent and webcam capture required for this method) or staff-verified entry. The original webcam capture is discarded after an embedding is generated; the encrypted embedding is kept outside public media.
   - A complex-manager-only webcam kiosk identifies face-enrolled, approved, paid members for a selected sport at the manager's assigned facility. If face matching is declined or unavailable, the manager can record entry after verifying the person in person.
   - This educational prototype is spoofable and does not prove liveness or identity. It has no physical gate integration and must not be used as production access control.
   - Each event logs: `user_id`, `facility_id`, `sport_id`, `type` (`in`/`out`), and server `timestamp`.
6. **Razorpay Checkout**:
   - Citizens pay after their sport registration is approved. The server creates the Razorpay order, verifies Checkout's signature, confirms/captures the payment, and marks the registration paid only after provider confirmation.
   - Razorpay credentials and webhook signing secret are backend-only settings. Configure Test Mode keys and a `payment.captured` webhook before testing; never put the Key Secret in frontend code or commit it.
7. **Enrollment Status Discovery**:
   - Citizens can search enrolled sports by sport or complex and filter registrations by pending, approved, or rejected status.
8. **Executive Admin Reports & Analytics**:
   - KPI metrics: Total attendances, approved memberships, pending clearances, footfall.
   - Recharts visual dashboards: 7-day attendance footfall trends, attendances by sport, footfall by facility, and approval distribution.
   - Searchable and filterable real-time attendance audit log.

---

## 🛠️ Tech Stack

- **Frontend**:
  - React 18 (Plain JavaScript) + Vite + Tailwind CSS
  - State Management: **Zustand** (`useAuthStore`)
  - Data Fetching & Caching: **TanStack React Query**
  - Forms & Validation: **React Hook Form** + **Yup**
  - File Uploads: **react-dropzone**
  - Routing: **React Router v7** with role-based route guards
  - UI & Feedback: **react-hot-toast**, **Lucide React** icons
  - Charts & Visualizations: **Recharts**

- **Backend**:
  - **FastAPI** (Python 3.12 / 3.14 compatible)
  - **SQLAlchemy 2.1** ORM + **Alembic** migrations
  - **Pydantic v2** schemas & settings
  - Authentication: **python-jose** JWT + **bcrypt** password hashing, rotating refresh-cookie sessions, and token-version revocation
  - **OpenCV contrib** with YuNet detection and SFace embeddings for opt-in, demo-only face matching
  - Database: **PostgreSQL** (connection via `DATABASE_URL` env var; supports SQLite fallback for instant offline testing)
  - Private Document Hosting: Doctor letters are stored outside the public media tree and served only through an authenticated, facility-scoped API endpoint

---

## 📂 Project Structure

```
sport-complex-app/
├─ backend/
│   ├─ app/
│   │   ├─ api/
│   │   │   ├─ v1/
│   │   │   │   ├─ auth.py                # register, login, current user
│   │   │   │   ├─ facilities.py          # list facilities & their sports
│   │   │   │   ├─ registrations.py       # applications, review, and Razorpay checkout
│   │   │   │   ├─ attendance.py          # in/out endpoints, query attendance
│   │   │   │   └─ admin.py               # reports, analytics, dashboard stats
│   │   │   └─ deps.py                    # JWT authentication & admin dependencies
│   │   ├─ core/
│   │   │   ├─ config.py                  # BaseSettings (DATABASE_URL, JWT_SECRET, MEDIA_ROOT, CORS_ORIGINS)
│   │   │   ├─ db.py                      # SQLAlchemy engine + SessionLocal
│   │   │   └─ security.py                # bcrypt password hashing, JWT helpers
│   │   ├─ models/
│   │   │   ├─ types.py                   # Platform-independent GUID/UUID type
│   │   │   ├─ user.py                    # User model
│   │   │   ├─ facility.py                # Facility model + sports relation
│   │   │   ├─ sport.py                   # Sport model
│   │   │   ├─ registration.py            # Registration model + status & letter
│   │   │   └─ attendance.py              # Attendance model (in/out events)
│   │   ├─ schemas/
│   │   │   ├─ auth.py
│   │   │   ├─ facility.py
│   │   │   ├─ sport.py
│   │   │   ├─ registration.py            # registration and payment schemas
│   │   │   └─ attendance.py
│   │   ├─ cli.py                         # Super-admin, demo-data, retention, and key-management commands
│   │   └─ main.py                        # FastAPI application entrypoint
│   ├─ alembic/                           # Alembic migrations (latest: UTC timestamps and operational indexes)
│   ├─ scripts/
│   │   ├─ download_face_models.py         # Checksum-verifying OpenCV YuNet/SFace model setup
│   │   └─ encrypt_face_references.py      # Encrypt existing face templates at rest
│   ├─ models/face/                        # Downloaded ONNX files (gitignored) and licenses
│   ├─ requirements.txt
│   └─ .env.example                       # Environment variables template
│
├─ frontend/
│   ├─ src/
│   │   ├─ components/
│   │   │   ├─ Button.js                  # Modular button with variants & loading state
│   │   │   ├─ Card.js                    # Modern Tailwind card component
│   │   │   ├─ Modal.js                   # Accessible dialog modal
│   │   │   ├─ DropzoneImage.js           # Drag-and-drop doctor letter uploader
│   │   │   ├─ Avatar.js                  # User initials avatar generator
│   │   │   └─ Navbar.js                  # Responsive header navigation
│   │   ├─ pages/
│   │   │   ├─ Home.js                    # Landing page & Ahmedabad sports initiative
│   │   │   ├─ Login.js                   # Login form
│   │   │   ├─ Register.js                # Citizen registration form
│   │   │   ├─ FacilityList.js            # Expandable facilities & sports catalog
│   │   │   ├─ RegisterSport.js           # Sport enrollment, webcam choice, and Razorpay checkout
│   │   │   ├─ Attendance.js              # Digital Check-in / Check-out & personal history
│   │   │   ├─ FaceKiosk.js                # Staff webcam entry kiosk
│   │   │   └─ AdminDashboard.js          # Review pending letters, approve/reject, analytics
│   │   ├─ routes/
│   │   │   └─ AppRoutes.js               # React Router v7 with role-based guards
│   │   ├─ services/
│   │   │   └─ api.js                     # Fetch wrapper with JWT injection & error handling
│   │   ├─ store/
│   │   │   └─ useAuthStore.js            # In-memory Zustand auth state and BroadcastChannel sync
│   │   ├─ App.js
│   │   ├─ index.css
│   │   └─ main.jsx
│   ├─ index.html
│   ├─ tailwind.config.js
│   ├─ vite.config.js
│   └─ package.json
│
├─ public/                                # Favicon and web assets
├─ .gitignore
├─ README.md
└─ jsconfig.json
```

---

## ⚡ Quick Start Guide (No Docker Required)

### 1. Backend Setup

```powershell
# Navigate into backend directory
cd backend

# Create and activate Python virtual environment
python -m venv .venv
.\.venv\Scripts\activate          # On Windows (PowerShell)
# source .venv/bin/activate       # On Linux / macOS

# Install Python dependencies
pip install -r requirements.txt

# Download the official YuNet/SFace models and verify their SHA-256 checksums
python scripts\download_face_models.py

# Create your .env file
copy .env.example .env

# Apply migrations before starting the API (required in all environments).
alembic upgrade head

# Create the initial super-admin; the password is requested securely.
python -m app.cli create-super-admin --email owner@your-domain.com

# Generate a face-encryption key; put its output in FACE_ENCRYPTION_KEY in .env
python -m app.cli generate-fernet-key

# Run FastAPI backend with Uvicorn
uvicorn app.main:app --reload --port 8000
```

### Development demo data

Run migrations and seed the development database:

```powershell
cd backend
python -m app.cli seed-demo
```

If `DEMO_PASSWORD` is omitted, the seed command generates a password and prints
it once. The generated password is not written to audit logs or files. Run the
command again to verify idempotence; it will not duplicate the demo accounts or
registrations.

To choose a local demo password in PowerShell, set it with
`$env:DEMO_PASSWORD = "your-local-demo-password"` before running the command.

Remove only the demo accounts and demo-created operational records:

```powershell
python -m app.cli reset-demo
```

Demo seeding and reset are blocked outside `ENVIRONMENT=development`. In the
frontend, demo-payment mode is controlled only by
`DEMO_PAYMENTS_ENABLED=false` in `backend/.env`; restart the backend after
changing it. Keep it `false` outside local development and production.

> **API Documentation**: Once running, open [http://localhost:8000/docs](http://localhost:8000/docs) in your browser for interactive Swagger API documentation.
> `/ready` reports database connectivity and whether both face-model files are present. The API refuses to start unless the database is at the current Alembic head. Existing sports need a daily schedule set before attendance is enabled.
> Never commit or share the generated key. Back it up securely and keep the same key available to every backend instance; losing or changing it makes stored face templates unreadable.

### Production deployment checklist

- Set `ENVIRONMENT=production`, use PostgreSQL, and provide a non-default
  `JWT_SECRET` with at least 32 characters plus a valid `FACE_ENCRYPTION_KEY`.
- Serve the app over HTTPS; set `COOKIE_SECURE=true`, choose a suitable
  `COOKIE_SAMESITE`, configure `COOKIE_DOMAIN` if required, and list only HTTPS
  frontend origins in `CORS_ORIGINS`.
- Set `RATE_LIMIT_REDIS_URL` to a protected Redis connection URL in production.
  Production startup fails if it is missing, and `/ready` returns 503 while
  Redis is unreachable. Development can omit it and uses process-local limits.
  See [docs/CHANGES.md](docs/CHANGES.md) for deployment and storage notes.
- Back up the face-encryption key securely; losing it makes existing face
  templates unreadable. Keep Razorpay credentials backend-only and disable demo
  payments.
- Keep `UPLOAD_ROOT` outside `MEDIA_ROOT` and `PRIVATE_FACE_ROOT`. For S3,
  configure the private bucket and credentials before running migrations; do
  not enable public-read ACLs. See [docs/CHANGES.md](docs/CHANGES.md) for
  migration, storage, and retention details.
- Run `alembic upgrade head` before deploying the backend. Startup verifies the
  database is at the current migration head in every environment.
- Build and lint the frontend with `npm run lint` and `npm run build`.

### Razorpay setup

- In Razorpay Dashboard Test Mode, create a Key ID and Key Secret. Set `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` in `backend/.env`; the Key Secret must stay on the backend.
- Configure a Razorpay webhook for `payment.captured` pointing to `https://YOUR_BACKEND/api/v1/registrations/payment/webhook`, then set the webhook signing secret in `RAZORPAY_WEBHOOK_SECRET`.
- Run `alembic upgrade head` for existing databases to apply payment and monthly sport-pricing schema changes. Restart the backend after editing `.env`.
- Use Razorpay Test Mode and test credentials before any live transaction. Live payments require a verified merchant account and HTTPS. Do not send payment credentials in chat or commit them.
- For local face-attendance testing without a real charge, set `DEMO_PAYMENTS_ENABLED=true` in `backend/.env` and restart the backend. The UI will show **Simulate demo payment** and record a clearly labeled `demo-...` payment reference so the registration can be tested at the kiosk. This does not contact Razorpay. Set it back to `false` before using real Razorpay or deploying; the setting is disabled by default.

Existing plaintext SFace `.bin` templates can be encrypted after setting `FACE_ENCRYPTION_KEY`:

```powershell
python -m scripts.encrypt_face_references
```

The migration is idempotent and only updates `.bin` face templates in `PRIVATE_FACE_ROOT`. Older LBPH `.png` references are incompatible and must be re-enrolled.

### Face kiosk prototype

- Sign in with a `complex_manager` account and open **Entry Kiosk**. The manager is limited to their assigned facility; choose a sport with an administrator-configured schedule. `admin` and `super_admin` accounts cannot open or call the kiosk.
- Use a webcam on `localhost` or HTTPS, allow browser camera permission, and supervise the scan. The server verifies that the identified member opted in and has an approved, paid registration for that sport.
- Members optionally provide a face-only selfie during sport registration. They do not scan themselves or manually check in/out; the citizen attendance page is read-only. Older LBPH `.png` references cannot be matched by SFace and require a new enrollment.
- The downloaded ONNX model binaries are gitignored; the setup script verifies the expected checksums and saves their licenses in `backend/models/face/`. Model files need to be downloaded separately in each environment.
- Camera frames and enrollment selfies are processed in memory and not saved. Only encrypted face embeddings are stored outside public media. Do not use real member images without informed consent, and do not treat a laptop-webcam match as proof of liveness, identity, or authorization to physically enter/exit.
- This is a hardened, staff-supervised pilot, not production access control. Its Fernet key is supplied through the local backend environment, not a managed KMS; protect the `.env` file and host disk, and use managed key storage plus liveness-capable hardware before any real facility deployment.
- The example SFace similarity threshold is not calibrated for this facility's population, camera, or lighting. Evaluate false accepts/rejects with consented test data before any real-world pilot; retain staff verification and the facility's approved fallback procedure.

### 2. Frontend Setup

Use Node.js 18 or newer (required by the Vite toolchain).

```powershell
# Open a new terminal and navigate to frontend
cd frontend

# Install npm dependencies
npm install

# Start the Vite development server
npm run dev
```

> **Application Portal**: Visit [http://localhost:5173](http://localhost:5173) to access the application.
> Protected routes wait for a silent cookie refresh. Access tokens and user state are memory-only; dashboard tabs and attendance filters are URL parameters. Admin and kiosk pages sign out after 30 minutes idle.

---

## 🔑 Local Accounts and Facility Setup

- The backend no longer creates demo citizens, sports, attendance, or complexes on startup.
- Startup never creates tables or seeds users. Apply schema migrations explicitly with `alembic upgrade head`.
- Create the initial administrator with `python -m app.cli create-super-admin --email owner@your-domain.com`; omit `--password` to enter it through a hidden prompt.
- In development, `python -m app.cli seed-demo` creates an idempotent demo dataset. It generates and displays one demo password only on first run; set `DEMO_PASSWORD` to provide one. `python -m app.cli reset-demo` removes only the named demo accounts and unreferenced demo facilities, and is restricted to development.
- Schedule `python -m app.cli purge-expired-data` to enforce the medical-letter retention period (180 days by default). `--retention-days` overrides that value.
- Citizens create their own accounts through the public signup page. Sign in as super admin to create and manage complex managers, deactivate/reactivate accounts, create complexes and sports, and manage applications. Manual applications still require normal clearance review and payment.

---

## 📡 API Reference Summary (`/api/v1`)

| Endpoint | Method | Role | Description |
|---|---|---|---|
| `/auth/register` | `POST` | Public | Register new citizen account |
| `/auth/login` | `POST` | Public | Authenticate user, return a 15-minute JWT, and set the HttpOnly refresh cookie |
| `/auth/refresh` | `POST` | Cookie + CSRF header | Rotate the refresh cookie and return a new access token |
| `/auth/logout` | `POST` | Cookie + CSRF header | Revoke the current refresh session |
| `/auth/logout-all` | `POST` | Authenticated | Revoke all sessions and invalidate access tokens |
| `/auth/change-password` | `POST` | Authenticated | Verify old password, change password, and revoke sessions |
| `/auth/me` | `GET` | Authenticated | Retrieve current user profile |
| `/facilities/` | `GET` | Public | List all sports complexes with nested sports |
| `/facilities/` | `POST` | Super Admin | Create a new sports complex |
| `/facilities/{id}` | `PATCH` | Complex Manager / Super Admin | Update basic details; complex managers are restricted to their assigned complex |
| `/facilities/{id}` | `DELETE` | Super Admin | Delete a complex and its sports, registrations, attendance, and uploaded letters |
| `/facilities/{id}/sports` | `POST` | Complex Manager / Super Admin | Add a sport to a managed complex |
| `/facilities/{facility_id}/sports/{sport_id}` | `PATCH` | Complex Manager / Super Admin | Edit sport name, description, and pricing within a managed complex |
| `/facilities/{facility_id}/sports/{sport_id}` | `DELETE` | Super Admin | Delete a sport and its registrations, attendance, and uploaded letters |
| `/facilities/sports/{id}/schedule` | `PATCH` | Complex Manager / Super Admin | Set the daily attendance window for a sport at a managed complex |
| `/admin/users` | `GET` | Super Admin / Complex Manager | List users within the caller's permitted scope |
| `/admin/users/{id}/active` | `PATCH` | Super Admin | Deactivate or reactivate an account |
| `/admin/citizens` | `GET` | Super Admin | Search and list citizen accounts |
| `/admin/managers` | `GET` | Super Admin | List complex manager accounts |
| `/admin/managers` | `POST` | Super Admin | Create a complex manager for a facility |
| `/admin/managers/{id}` | `PATCH` | Super Admin | Update manager name or assigned facility |
| `/admin/managers/{id}/active` | `PATCH` | Super Admin | Deactivate or reactivate a manager |
| `/admin/managers/{id}/reset-password` | `POST` | Super Admin | Issue a temporary manager password |
| `/registrations/all` | `GET` | Admin | List registrations in the admin's permitted scope |
| `/registrations/` | `POST` | Citizen | Submit registration with medical clearance and optional consented webcam face enrollment |
| `/registrations/admin` | `POST` | Super Admin | Create a pending, unpaid citizen registration with required medical clearance |
| `/registrations/{id}` | `DELETE` | Super Admin | Delete a registration and its uploaded medical clearance |
| `/registrations/manager/applications` | `GET` | Complex Manager | View applications to verify and approved applications waiting for payment |
| `/registrations/my` | `GET` | Citizen | View personal registrations and statuses |
| `/registrations/{id}/doctor-letter.{extension}` | `GET` | Owner, assigned manager, or Super Admin | View the private medical certificate |
| `/registrations/{id}/approve` | `PATCH` | Admin | Approve citizen's registration |
| `/registrations/{id}/reject` | `PATCH` | Admin | Reject registration |
| `/registrations/{id}/payment/order` | `POST` | Citizen | Create or reuse a server-side Razorpay order after approval |
| `/registrations/{id}/payment/verify` | `POST` | Citizen | Verify the Checkout signature and captured payment |
| `/registrations/payment/mode` | `GET` | Citizen | Select the demo-only payment button or real Razorpay Checkout based on backend configuration |
| `/registrations/{id}/payment/demo` | `POST` | Citizen | Record a test-only paid status when `DEMO_PAYMENTS_ENABLED=true`; no money is charged |
| `/attendance/in` | `POST` | Disabled | Self-service check-in is disabled |
| `/attendance/face/in` | `POST` | Disabled | Self-service face scanning is disabled |
| `/attendance/face/status` | `GET` | Citizen | Check whether a face reference is enrolled |
| `/attendance/face/reference` | `POST` | Citizen | Opt in and create/replace a face embedding |
| `/attendance/face/reference` | `DELETE` | Citizen | Withdraw consent and delete the stored face reference |
| `/attendance/kiosk/in` | `POST` | Complex Manager | Identify an opted-in member at the manager's assigned complex and record scheduled entry |
| `/attendance/kiosk/members` | `GET` | Complex Manager | List eligible members for staff-verified fallback at the assigned complex |
| `/attendance/kiosk/manual-in` | `POST` | Complex Manager | Record entry after in-person identity verification; schedule and registration checks still apply |
| `/attendance/out` | `POST` | Disabled | Check-out is recorded automatically at the configured sport-session end |
| `/attendance/my` | `GET` | Citizen | View personal attendance log |
| `/attendance/report` | `GET` | Admin | Query attendance logs with filters |
| `/admin/reports` | `GET` | Admin | Get executive dashboard analytics and chart trends |
| `/admin/audit-logs` | `GET` | Super Admin | Browse paginated security and business audit events |

---

## 📄 License
No software license has been selected yet. Add a `LICENSE` file before describing this project as open source.
