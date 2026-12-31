# Python Weekend

Python Weekend is an open-source web platform (operated by Code Campus International) for organizing, managing, and hosting free, mentor-supported community Python & AI workshops worldwide. It provides end-to-end tooling for in-person and online event management, attendee applications, a dedicated Participant Portal, organizer onboarding, sponsor & partner showcases, newsletters, and beginner learning resources.

---

## Key Features

### 1. Events & Workshop Management (In-Person & Online)
- **In-Person & Online / Remote Formats**: Workshops support both physical venues (`In-Person`) and live virtual sessions (`Online / Remote`), inherited automatically from the organizer's approved application.
- **Smart Format Field Locking**: Online workshops unlock a dedicated **Online meeting URL** field while disabling physical venue/street/GPS inputs (`location`, `venue_name`, `latitude`, `longitude`); In-Person workshops lock the meeting URL field and enable venue & map fields. Live meeting links remain private to approved attendees to prevent unauthorized joiners.
- **Workshops Directory, Photo Galleries & Maps**: Showcase multi-day schedules, mentors/coaches, local sponsors, bulk-uploaded event photo galleries (card grid or animated marquee with lightbox), interactive Leaflet maps (`/events/map/`), and inline `.ics` / Google Calendar integration.
- **Global Browser Timezone Detection**: Automatically detects each visitor's and admin's local IANA timezone (`BrowserTimezoneMiddleware` + `pw_tz` cookie across 400+ global zones, with `Africa/Lagos` / `WAT` `UTC+1` year-round fallback) and displays explicit timezone abbreviations (`WAT`, `EST`, `GMT`, etc.).

### 2. Dedicated Participant Portal (`/portal/`)
- **Approval-Gated Account Provisioning**: Non-staff participant accounts (`is_staff=False`) are provisioned automatically only when an attendee's workshop application is approved, keeping `/admin/` strictly isolated from attendees.
- **Confirmed Digital Attendee Pass**: Personalized first-time vs. returning workspace (`Welcome` / `Welcome back`), confirmed check-in pass, day-by-day workshop schedules, tailored in-person or online prep checklists, **`Join Online Workshop ↗`** links (or venue directions), and mobile/iOS-ready inline `.ics` & Google Calendar exports.
- **In-Portal Learning Hub**: Browse and read structured Python & AI workshop tutorial chapters and extensions directly inside the attendee workspace (`/portal/resources/`).
- **Targeted Portal Notifications**: Real-time unread notification bell and inbox (`/portal/notifications/`) supporting announcements scoped to all approved participants, a specific workshop's attendees, or an individual participant.
- **Account, Avatar & Security Controls**: Profile photo upload (validated JPG/PNG/WebP up to 4 MB with automatic initials fallback), username customization, temporary-password security reminders, password change, and self-service password reset (`/portal/password-reset/`).

### 3. Applications & 5-Step Organizer Onboarding
- **Dynamic Attendee Application Forms**: Event-specific forms with customizable question types (short text, paragraph, multiple choice, email, URL, number), duplicate-submission prevention, organizer/co-organizer self-application blocking on their own workshops, and locked status protection once finalized.
- **5-Step Organizer Application Wizard**: Guides prospective organizers through team roster setup, programme prerequisites, workshop format (`In-Person` or `Remote`) & target capacity, organizer commitment, and dynamic country/state selection.
- **Automated Organizer Provisioning**: Approving an organizer application automatically creates or links `Organizers` group accounts for lead and co-organizers, provisions a pre-configured draft `Event` matching their chosen workshop format, scopes permissions, and dispatches personalized credential emails.

### 4. Role-Based Admin Dashboard
- **Super Admin Overview**: Full platform administration, organizer approvals, curated homepage sponsors, blog publishing with subscriber alerts, website content/menu management, and targeted portal notifications.
- **Scoped Organizer Admin**: Organizers manage only their owned or co-organized events, event photos, forms, questions, local sponsors/coaches, and attendee applications (with `owner` and `workshop_type` protected as read-only).
- **Interactive Event Applications Hub**: Workshop-grouped capacity progress bars, hover answer previews, status breakdowns, and one-click Approve / Reject actions.

### 5. Community, Content, Newsletter & Security
- **Structured Blog & Subscriber Alerts**: Multi-section blog posts (`BlogSection` with optional section images and syntax-highlighted code blocks) that automatically email active newsletter subscribers once upon first publication.
- **Python Weekend Dispatch Newsletter**: Inline AJAX subscription, past edition archives with expandable cards, 1-click signed-token unsubscribe, and token-verified self-service re-subscription.
- **Tiered Sponsors & Dedicated Partners**: Platinum, Gold, Silver, and Community sponsor tiers alongside Global Partners, Event Partners, and Community Supporters.
- **Layered Anti-Bot & Abuse Protection**: Honeypot decoy fields, cryptographically signed form-timestamp speed traps, lightweight JS challenge tokens, duplicate/spam keyword filtering, and per-IP + global burst rate limiting.

---

## Tech Stack

- **Backend**: Python 3.12+, Django 5.x, `tzdata` (IANA timezone support)
- **Frontend**: Tailwind CSS + Custom Neo-Brutalist CSS theme (`pythonweekend-theme.css`), Leaflet.js (Esri World Street Map tiles)
- **Database**: SQLite (Development) / PostgreSQL via `dj-database-url` (Production / Neon)
- **Media & Static Assets**: WhiteNoise (static files), Cloudinary (`django-cloudinary-storage`, optional in production) or local filesystem media storage
- **Email Delivery**: Resend HTTPS REST API (`api.resend.com` over port 443) with SMTP fallback & `EMAIL_ENABLED` kill-switch
- **Configuration**: `python-decouple` (`.env`)

---

## Project Structure

```
PYTHON-WEEKEND/
├── applications/        # Dynamic forms, attendee & organizer apps, Participant Portal (/portal/)
├── coach/               # Coach and mentor spotlight profiles
├── content/             # Events (in-person & online), photo galleries, blog posts, CMS content, iCal
├── core/                # Home, About, Contact, Support, timezone middleware, anti-bot security, email
├── newsletter/          # Python Weekend Dispatch newsletter editions & admin dispatch
├── partners/            # Global, Event, and Community Supporter partner directory
├── sponsors/            # Tiered corporate & community sponsor profiles
├── subscribers/         # Newsletter subscriber records & active status tracking
├── tutorials/           # Structured Python & AI tutorials, manuals, and extensions
├── scripts/             # Idempotent seeding scripts for menus and legal/community FlatPages
├── templates/           # Django HTML templates (public site, Participant Portal, custom Admin overrides)
├── static/              # Compiled Tailwind CSS, Neo-Brutalist theme CSS, Admin JS helpers, media assets
├── pythonweekend/       # Project settings, root URL routing, WSGI/ASGI entrypoints
├── build.sh             # Production build, static collection, migration, and seeding script
├── manage.py
├── requirements.txt
└── README.md
```

---

## Quick Start

### 1. Clone & Set Up Virtual Environment

```bash
git clone https://github.com/SKY-MORALES7/PYTHON-WEEKEND.git
cd PYTHON-WEEKEND

# Create virtual environment
python -m venv venv

# Activate virtual environment
venv\Scripts\activate       # Windows PowerShell / CMD
# source venv/bin/activate  # macOS / Linux
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables

Create a `.env` file in the project root:

```ini
DEBUG=True
SECRET_KEY=your-secret-django-key-here
ALLOWED_HOSTS=localhost,127.0.0.1
TIME_ZONE=Africa/Lagos

# Email (Resend HTTPS API)
EMAIL_ENABLED=True
RESEND_API_KEY=re_your_api_key_here
DEFAULT_FROM_EMAIL=Python Weekend <hello@pythonweekend.org>
SITE_URL=http://127.0.0.1:8000

# Optional: Production Database & Cloudinary Media Storage
# DATABASE_URL=postgres://user:password@host:5432/dbname
# CLOUDINARY_CLOUD_NAME=your_cloud_name
# CLOUDINARY_API_KEY=your_api_key
# CLOUDINARY_API_SECRET=your_api_secret
```

### 4. Run Migrations, Seed Pages & Start Server

```bash
python manage.py migrate
python scripts/populate_flatpages.py
python manage.py createsuperuser
python manage.py runserver
```

Open **http://127.0.0.1:8000/** in your browser.

---

## Core URL Routes

| Path | Description |
|------|-------------|
| `/` | Homepage featuring upcoming workshops, impact stats, full-color sponsors, partners, and newsletter |
| `/events/` | Upcoming and archived workshops directory |
| `/events/map/` | Interactive global map of in-person workshops |
| `/events/ical/` | Inline `.ics` calendar feed of upcoming published workshops |
| `/organize/` | 5-step Organizer Application Wizard (`In-Person` or `Remote`) |
| `/portal/` | Approved Attendee Participant Portal (Home, Attendee Pass, Learning Hub, Notifications, Settings) |
| `/portal/login/` | Dedicated Participant Portal sign-in and password reset flow |
| `/coaches/` | Community coaches & mentors directory |
| `/sponsors/` | Tiered corporate & community sponsors directory |
| `/partners/` | Global, Event, and Community Supporter partners directory |
| `/support/` | Workshop sponsorship and community support overview |
| `/resources/` | Open-source Python & AI tutorial, Organiser's Manual, Mentoring Guide, and Extensions |
| `/blog/` | Multi-section community blog and announcements |
| `/newsletter/` | Python Weekend Dispatch subscription and past editions archive |
| `/faq/` | Frequently Asked Questions |
| `/code-of-conduct/` | Community Code of Conduct |
| `/terms/` | Terms and Conditions |
| `/privacy/` | Privacy and Cookies Policy |
| `/admin/` | Super Admin & Scoped Organizer Management Dashboard |

---

## Documentation

- **[Participant Portal Guide](docs/PARTICIPANT_PORTAL_GUIDE.md)** — How approved attendees sign in, use their digital check-in pass, access online meeting links & schedules, browse the Learning Hub, manage notifications, and update profile/security settings (`/portal/`).
- **[Organizer & Superadmin Dashboard Guide](docs/ORGANIZER_ADMIN_GUIDE.md)** — End-to-end guide to role permissions, 5-step organizer onboarding, managing in-person & online workshops, building application forms, reviewing applicants & answers, curating community resources, and Superadmin CMS, blog, newsletter, and notification tools (`/admin/`).

---

## Acknowledgments & Design Attribution

- Python Weekend was inspired by community workshop models like **[Django Girls](https://djangogirls.org/)**, building on lessons of patient mentorship and accessible beginner learning.
- **Trademark Notice**: *Python Weekend is an independent initiative developed and operated by Code Campus International. It is not affiliated with, endorsed by, or an official programme of Django Girls, Python Software Foundation or the Django Software Foundation.*

---

## License & Brand Protection

This project's source code is licensed under the **[MIT License](LICENSE)**:

- **Code Use**: You are free to view, learn from, fork, and adapt the code for open-source or commercial purposes, provided the original copyright notice is preserved.
- **Brand & Trademark Restriction**: The name **"Python Weekend"**, logos, workshop materials, and brand marks are proprietary assets of Python Weekend and Code Campus International. The MIT License **does not** grant permission to use our name, trademarks, or logos. Anyone adapting or hosting this project must re-brand their instance and cannot claim affiliation or endorsement.
