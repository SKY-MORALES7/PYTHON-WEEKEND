# Python Weekend — Organizer & Superadmin Dashboard Guide

This guide explains how the **Python Weekend Admin Dashboard** (`/admin/`) works across the entire platform and how both **Workshop Organizers** (and Co-Organizers) and **Platform Superadmins** use its features day to day.

> **Looking for the attendee guide instead?** See [Participant Portal Guide](PARTICIPANT_PORTAL_GUIDE.md) for how approved attendees use `/portal/`.

---

## Table of Contents

1. [Roles & Permission Model](#1-roles--permission-model)
2. [Signing In, Timezones & Account Security](#2-signing-in-timezones--account-security)
3. [Organizer Onboarding Lifecycle](#3-organizer-onboarding-lifecycle)
4. [Managing Events & Workshops](#4-managing-events--workshops)
5. [Building Attendee Application Forms & Questions](#5-building-attendee-application-forms--questions)
6. [Reviewing Event Applications & Submitted Answers](#6-reviewing-event-applications--submitted-answers)
7. [Managing Community Resources (Coaches, Sponsors, Partners & Tutorials)](#7-managing-community-resources-coaches-sponsors-partners--tutorials)
8. [Superadmin-Only Platform Administration](#8-superadmin-only-platform-administration)
9. [Quick-Reference Admin URL Map](#9-quick-reference-admin-url-map)
10. [Troubleshooting & Common Questions](#10-troubleshooting--common-questions)

---

## 1. Roles & Permission Model

Python Weekend enforces strict separation between three user tiers:

| Role | Account Flags & Group | Workspace | Access Scope |
|---|---|---|---|
| **Participant** | `is_staff=False`, `is_superuser=False`, `Participants` group | `/portal/` | Approved workshops, check-in pass, Learning Hub, notifications, personal settings. **Blocked from `/admin/`.** |
| **Organizer / Co-Organizer** | `is_staff=True`, `is_superuser=False`, `Organizers` group | `/admin/` | Scoped to events they own or co-organize, plus shared community directories where they can edit/delete only records they created. |
| **Superadmin** | `is_staff=True`, `is_superuser=True` | `/admin/` | Full unrestricted access across every app, event, user, CMS block, newsletter, notification, and moderation tool. |

### How Organizer Permissions Are Scoped

When an organizer application is approved, the platform automatically ensures the **`Organizers`** group exists and holds permissions on **exactly 12 models**: `Coach`, `Event`, `EventCoach`, `EventSponsor`, `EventPhoto`, `Tutorial`, `Sponsor`, `Partner`, `Form`, `Question`, `Answer`, and `EventApplication`.

Inside `/admin/`, those models follow three distinct access patterns:

1. **Event-Scoped Models** (`Event`, `Form`, `Question`, `Answer`, `EventApplication`):
   - Organizers only see records belonging to events where they are the **`owner`** or listed in **`co_organizers`**.
   - Organizers **cannot** create brand-new `Event` records directly (new draft events are created automatically upon organizer approval or manually by a Superadmin).
   - On `Event`, the **`owner`** and **`workshop_type`** fields are read-only for Organizers.
2. **Shared-View / Creator-Owned Models** (`Coach`, `Sponsor`, `Partner`, `Tutorial`):
   - Organizers can **view** all records across the platform so they can attach existing coaches or sponsors to their workshop without duplicating profiles.
   - Records created by the logged-in organizer are automatically **sorted to the top** of the list.
   - The `created_by` field is hidden and automatically set to the organizer's account when creating a record.
   - Organizers can **edit or delete only records they created** (`created_by == current user`). Records created by other users open in read-only mode and have inline quick-edit checkboxes removed.
3. **Superadmin-Only Modules**:
   - Completely hidden and blocked for non-superusers: **Organizer Applications**, **Portal Notifications**, **Blog Posts**, **Website Content**, **Website Menus & Footer Config**, **FlatPages**, **Newsletters & Subscribers**, **Contact Messages**, and **Users & Groups**.

### Complete Feature & Permission Matrix

| Admin Module | Organizer / Co-Organizer | Superadmin |
|---|---|---|
| **Events** (`Content → Events`) | View, edit, delete own/co-organized events (`owner` & `workshop_type` read-only; no Add) | Full CRUD across all events, including creating events & switching format |
| **Event Photos / Coaches / Sponsors** (inlines on Event) | Full management on own/co-organized events | Full management on all events |
| **Forms** (`Applications → Forms`) | Create, edit, delete forms for own/co-organized events | Full CRUD across all events |
| **Questions** (`Applications → Questions`) | Create, edit, delete custom questions (#3+) for own events; built-ins #1–#2 locked | Full CRUD on custom questions; built-ins #1–#2 locked against direct edits/deletes |
| **Event Applications** (`Applications → Event applications`) | View, approve/reject pending, resend approval emails for own events (no manual Add) | Same across all events + see Organizer links |
| **Answers** (`Applications → Answers`) | 3-level drill-down explorer for own events | 3-level drill-down explorer across all events |
| **Coaches** (`Coach → Coaches`) | View all; add new; edit/delete own (`created_by`) | Full CRUD across all coaches |
| **Sponsors** (`Sponsors → Sponsors`) | View all; add new; edit/delete own (shown on Event pages & `/sponsors/`, not Homepage) | Full CRUD; Superadmin-created sponsors curate the Homepage |
| **Partners** (`Partners → Partners`) | View all; add new; edit/delete own | Full CRUD across all partners |
| **Tutorials** (`Tutorials → Tutorials`) | View all; add new; edit/delete own (`Tutorial` fields) | Full CRUD including `TutorialSection` blocks |
| **Organizer Applications** | No access | Review, approve (auto-provisions accounts & draft Event), reject |
| **Portal Notifications** | No access | Create, target (`all` / `event` / `user`), archive, track reads |
| **Blog Posts** | No access | Author multi-section posts, send test previews, notify subscribers |
| **Website Content** | No access | Edit pre-seeded text, rich-text, and hero/banner image blocks across 12 page scopes |
| **Website Menus & Footer Config** | No access | Manage Header nav/dropdowns, Footer columns, tagline, copyright, and social URLs |
| **FlatPages** | No access | Edit `/faq/` and standalone legal/community flat pages |
| **Newsletters & Subscribers** | No access | Broadcast editions, identify `Known Member` vs suspected bots, deactivate/purge inactive |
| **Contact Messages** | No access | Read inquiries, email replies directly from Admin, purge bot/spam messages |
| **Users & Groups** | No access | Manage all accounts, roles, passwords, and group memberships |

---

## 2. Signing In, Timezones & Account Security

### Accessing the Dashboard

- Navigate to **`/admin/`** (or **`/admin/login/`**).
- Sign in with your staff **Username** and **Password**.
- Approved organizers receive their initial credentials by email upon approval. Superadmin accounts are created via `python manage.py createsuperuser` or promoted in **Users**.

### First-Time Security Checklist for New Organizers

Auto-provisioned organizer accounts start with a generated username (e.g., `Sarah482`) and temporary password (e.g., `admin7294`). Immediately after your first sign-in:

1. Click **Change password** in the top-right Admin header (or visit **`/admin/password_change/`**).
2. Enter your temporary password and set a strong personal password.

### Automatic Browser Timezone Detection

The Admin base template automatically runs the platform's timezone detector (`pw_tz` cookie):

- Every date and time displayed or entered in `/admin/` (such as `Start date`, `End date`, `Submitted at`, and `Created at`) automatically adapts to your browser's local IANA timezone (supporting 400+ global zones).
- If JavaScript or cookies are unavailable, the server falls back cleanly to **`Africa/Lagos` (`WAT`, `UTC+1`)**.

### Rate-Limit Exemption

Authenticated staff and superusers are automatically exempt from the public site's per-IP submission rate limits, allowing you to test public forms or workflows without being throttled.

---

## 3. Organizer Onboarding Lifecycle

### Step A: Prospective Organizers Apply (`/organize/`)

Community leaders apply to host a local or virtual workshop via the **5-Step Organizer Application Wizard** at **`/organize/`** (also reachable at `/applications/organize/`):

1. **Step 1 — Team Details**: Lead organizer's First Name, Last Name, and Email Address, plus an optional roster of additional **Team Members** (stored as JSON). Protected by honeypot and rate limiting (10 submissions per 10 minutes per IP).
2. **Step 2 — Prerequisites**: 8 mandatory confirmation checkboxes (reading the Organizer Intro, Step-by-Step Guide, Environment Setup, and FAQ; confirming 18+ age, free workshop policy, non-profit status, and volunteer/unpaid commitment).
3. **Step 3 — Workshop Format & Capacity**:
   - **Workshop Format**: **`In-Person`** (`in_person`) or **`Online / Remote`** (`remote`).
   - **Expected Attendees**: Target capacity between `1` and `10,000`.
4. **Step 4 — Organizer Commitment**: Formal confirmation of community standards and delivery commitment.
5. **Step 5 — Organizing Experience & Target Location**:
   - If the applicant has organized a Python Weekend before (`has_organized_before = Yes`), they select their **Previous Event**.
   - Otherwise, they choose (or type via `"Other"`) their **Target Country** and **Target State / City**.

### Step B: Superadmin Reviews & Decides (`Applications → Organizer applications`)

Superadmins open **`/admin/applications/organizerapplication/`** to review submissions:

- Click an application to inspect lead organizer details, the formatted **Team Members** table, chosen workshop format, expected attendees, prerequisites, commitment, and target location.
- To decide, either:
  - Change the **Status** dropdown inline on the list view (or inside the detail page) from `Pending` to **`Approved`** or **`Rejected`** and click **Save**, **or**
  - Select one or more rows and run a bulk action:
    - **`Approve selected organizer applications (pending only)`**
    - **`Reject selected organizer applications (pending only)`**

> **Permanent Status Lock:** Once an organizer application is marked **`Approved`** or **`Rejected`**, its `status` field is permanently locked (disabled in both list and detail views and enforced in model validation). Bulk actions automatically skip already-finalized rows.

#### What Happens Automatically on Approval

Approving a pending `OrganizerApplication` runs an automated provisioning pipeline:

1. **Syncs the `Organizers` Group**: Ensures the group exists and has permissions on all 12 organizer models.
2. **Provisions an Admin Account for the Lead Organizer Only**:
   - If no account exists for the lead organizer's email, creates a new staff `User` (`username = <CleanedFirstName><100–999>`, temporary `password = admin<1000–9999>`, `is_staff=True`, `is_superuser=False`).
   - If a `User` already exists (e.g., a returning organizer or former participant), promotes `is_staff=True` while preserving their existing password and superuser status.
   - Adds the lead organizer to the **`Organizers`** group.
   - **Co-Organizers** listed in `team_members` are **not** automatically issued Admin accounts or default passwords.
3. **Creates a Pre-Configured Draft Event**:
   - Creates an unpublished **`Event`** (`published=False`) titled `Python Weekend - <Location>` with a unique slug (`python-weekend-<location>`).
   - Sets `owner` to the lead organizer.
   - Copies **`workshop_type`** (`in_person` or `remote`) and **`expected_attendees`** directly from the application.
   - Pre-fills placeholder dates (`start_date = +60 days`, `end_date = +62 days`) ready for the organizer to update.
4. **Dispatches Personalized Approval Emails via Resend**:
   - **Lead Organizer** receives their direct `/admin/` login URL, username, and either their temporary password (with a security notice to change it at `/admin/password_change/`) or a note to sign in with their existing password.
   - **Co-Organizers** receive an approval update congratulating them and letting them know that **backend access has been given to the Lead Organizer** to manage the event, along with the Lead Organizer's name and email for coordination.

#### What Happens on Rejection

- Politely emails the lead organizer and any listed team members informing them the application was not approved.
- Creates **no** user accounts and **no** draft events.

### Step C: Managing & Removing Co-Organizers (Superadmin Only)

The **`Co organizers`** selector on `Content → Events → <Event>` is visible **only to Superadmins** (hidden from regular Organizers):

- If a Lead Organizer ever requests backend access for a Co-Organizer, a **Superadmin** creates (or opens) the Co-Organizer's account under **`Authentication and Authorization → Users`**, enables **Staff status (`is_staff=True`)**, assigns them to the **`Organizers`** group, and adds them to **`Co organizers`** on the Event.
- **Removing a Co-Organizer**: When a Superadmin removes someone from `co_organizers` and clicks **Save**:
  1. The platform emails them a notification that they have been removed as a co-organizer for that event.
  2. If that user is **not** a superuser and no longer owns or co-organizes **any** remaining events, the system **automatically revokes `is_staff=False`** so they can no longer log into `/admin/`.

---

## 4. Managing Events & Workshops

Go to **`Content → Events`** (`/admin/content/event/`).

- **Superadmins** see all events and can click **Add event** to create new workshops from scratch.
- **Organizers** see only events they own or co-organize and start by editing their auto-created draft event.

### Draft Auto-Slug Synchronization

- While **`Published`** is **unchecked** (draft mode), editing the **`Title`** automatically updates the **`Slug`** live in the form and on save (ensuring unique URLs like `/content/events/python-weekend-abuja/`).
- Once **`Published`** is **checked**, the slug stays locked to its existing value when you edit the title later so public links, bookmarks, and shared URLs never break.

### Smart Format Field Locking (In-Person vs. Online / Remote)

Every workshop has a **`Workshop type`** (`In-Person` or `Online / Remote`). Both the browser JavaScript and server-side validation enforce strict field rules so conflicting venue/link data can never be saved:

| Field | In-Person (`in_person`) | Online / Remote (`remote`) |
|---|---|---|
| **`Online meeting URL`** (`meeting_url`) | **Disabled & cleared** | **Enabled** (Zoom, Google Meet, Microsoft Teams, etc.) |
| **`Location`** (street/address) | **Enabled** | **Disabled & cleared** |
| **`Venue name`** | **Enabled** | **Disabled & cleared** |
| **`Latitude` / `Longitude`** (Map Coordinates) | **Enabled** (plots pin on `/events/map/`) | **Disabled & cleared** (omitted from physical map) |
| **`City` / `Country`** | Enabled | Enabled (optional regional context) |

- **Role behavior**: Superadmins can toggle `Workshop type` directly in Admin and the form immediately enables/disables the matching fields. Organizers see `Workshop type` as read-only (inherited from their approved application); contact a Superadmin if your workshop format needs to change.
- **Online Meeting Link Privacy**: Even when entered on an Online / Remote workshop, **`meeting_url` is never exposed on public event pages or the public `/events/ical/` feed**. It is shown **exclusively** to approved attendees inside their `/portal/` workshop pass, approval emails, and authenticated portal calendar exports.

### Dates, Deadlines & Automatic Past-Event Closure

When setting **`Start date`**, **`End date`**, **`Application open`**, and **`Application deadline`**:

- `End date` cannot be earlier than `Start date`.
- `Application deadline` cannot be after `Start date` and cannot be set in the past when applications are open for an upcoming event.
- **Automatic Closure**: If an existing event's `Start date` has already passed, `Application open` is automatically set to `False` and locked (disabled) in the Admin form.
- On the public site, an event accepts applications only when **all** of these are true: `published=True`, `application_open=True`, `start_date` is in the future, `application_deadline` (if set) has not passed, and an open `Form` exists for the event.

### Event Content Fieldsets

| Fieldset | What to Fill In |
|---|---|
| **Core** | `Title`, `Slug`, `Tagline` (short hero headline), `Image` (banner image, max 8 MB), `Published`, `Owner`, `Co organizers`. |
| **Dates & Location** | `Workshop type`, `Start date`, `End date`, `Location`, `Venue name`, `Online meeting URL`, `City`, `Country`. |
| **Map Coordinates** *(collapsed)* | Optional `Latitude` and `Longitude` (In-Person only) used to plot the workshop on `/events/map/`. |
| **About** | Main workshop overview shown above the schedule on the public event page. |
| **Schedule** | `Day 1`, `Day 2`, and optional `Day 3` titles and schedules. Enter **one item per line** (e.g., `09:00 — Registration`). This schedule also appears inside approved attendees' Participant Portal pass. |
| **What Attendees Learn & Who Should Apply** | Enter **one bullet point per line** in each box. |
| **FAQ** | Enter `Q:` / `A:` pairs separated by a blank line:<br>`Q: Do I need coding experience?`<br>`A: No, complete beginners are welcome!` |
| **Applications** | Toggle `Application open` and set optional `Application deadline`. |
| **Attendance & Capacity** | Set `Expected attendees` — drives the capacity progress bar in the Event Applications dashboard. |
| **Customization** | Optional `Custom HTML`, custom `Sponsors title`, and custom `Schedule title`. |

### Event Photo Gallery (Bulk Upload & Display Rules)

Showcase photos from your workshop (or past editions) using the two photo sections at the bottom of the Event editor:

1. **Event Photo Gallery (Bulk Upload)**: Select one or multiple **JPG, PNG, or WebP** photos (**max 8 MB each**) in **`Upload multiple photos at once`** and click **Save**. Each file is validated and appended automatically with sequential order numbers.
2. **Event Photos (Inline Table)**: Preview uploaded thumbnails, replace or delete individual photos, or change `Order` numbers (`0` auto-numbers at the end; enter `1, 2, 3…` to reorder manually).

**How photos render publicly on `/content/events/<slug>/`**:
- **1 to 4 photos**: Displayed as clean upright photo cards.
- **5 or more photos**: Displayed in an animated tilted photo marquee with a click-to-zoom lightbox viewer.

### Attaching Coaches & Sponsors to an Event

Use the inline tables at the bottom of the Event form:

- **Coaches (`EventCoachInline`)**: Search and attach any existing Coach via autocomplete, optionally override their `Role` for this specific event (e.g., *Lead Mentor*), and set display `Order`.
- **Sponsors (`EventSponsorInline`)**: Search and attach any existing Sponsor via autocomplete, optionally add a per-event `Description`, and set display `Order`.

*(Create new Coach or Sponsor profiles first under **Coaches** or **Sponsors** if they aren't listed yet.)*

### Pre-Publish Checklist for Organizers

**Preview, then publish.** Before ticking **`Published`** on your event:
1. Update `Title`, `Tagline`, `Start date`, `End date`, `City`, `Country`, and either physical venue details (`In-Person`) or `Online meeting URL` (`Online / Remote`).
2. Upload a crisp event banner image (JPG/PNG/WebP, under 8 MB).
3. Fill in `Description`, `Schedule` (Days 1–3), `What you learn`, `Who should apply`, and `FAQ`.
4. Attach your local `Coaches` and `Sponsors`.
5. Create an attendee **Form** under `Applications → Forms` (see Section 5) and ensure both `Form.is_open` and `Event.application_open` are checked.
6. Click **Save and preview** (or **Preview event page ↗** in the Core section / top-right tools) to inspect the private draft page and review the collapsible **Publish checklist**. *(Private event preview is available to the Lead Organizer and Superadmins only; co-organizers do not have preview access.)*
7. Check **`Published`** and click **Save**.

### Deleting Events & Cascade Behavior

- **Superadmins** can delete any Event via the **Delete** button on the Event page or bulk **`Delete selected events`** on the Event list. Deletion cleanly cascades across the event's Forms, built-in Questions, Answers, Applications, Photos, Coaches, Sponsors, and Portal Notifications.
- **Organizers** can delete their own/co-organized events with the same cascade behavior—**unless** a Superadmin has attached an event-specific **Portal Notification** to that event (because Organizers do not have permission to delete `PortalNotification` objects; ask a Superadmin to remove the notification or delete the event).

---

## 5. Building Attendee Application Forms & Questions

### Creating an Event Application Form (`Applications → Forms`)

Go to **`Applications → Forms`** (`/admin/applications/form/`) and click **Add form**:

| Field | Purpose |
|---|---|
| **`Event`** | The workshop this form belongs to (Organizers see only their accessible events). |
| **`Text header`** | Headline shown at the top of the public `/applications/apply/<form_id>/` page. |
| **`Text description`** | Instructions or welcome message shown above the questions. |
| **`Hero image`** | Optional header banner image (validated JPG/PNG/WebP/GIF, max 8 MB, with live preview). |
| **`Confirmation mail`** | Optional custom email body sent to applicants immediately after they submit the form. |
| **`Is open`** | Must be checked (alongside `Event.application_open`) for applicants to submit responses. |

### Automatic Built-In Questions (#1 & #2) & Numbering

The moment a `Form` is saved, the platform **automatically creates and locks two mandatory questions**:

- **Question 1 — `Full Name`** (`Short Text`, Required)
- **Question 2 — `Email Address`** (`Email`, Required)

Key rules to know:
- **Locked Protection**: Built-in questions #1 and #2 are disabled in the Form inline editor and read-only in `Applications → Questions`. They **cannot** be edited, unchecked as optional, or deleted directly (attempting direct deletion returns permission denied or skips them with a warning during bulk delete). Deleting an entire **Form** or **Event** still cascades cleanly.
- **Automatic Numbering**: You do not enter manual order numbers. Every custom question you add starts at **Question 3, Question 4, Question 5…** in creation order. Deleting a custom question automatically resequences the remaining questions cleanly.

### Supported Custom Question Types

| Question Type | How It Renders to Applicants | Notes |
|---|---|---|
| `Short Text` (`text`) | Single-line text input | Ideal for city, laptop availability, GitHub handle, etc. |
| `Paragraph` (`paragraph`) | Multi-line textarea | Ideal for motivation essays or background questions. |
| `Multiple Choice` (`choices`) | Selectable radio/choice options | Selecting this type automatically reveals the **`Choices`** textarea (enter **one option per line**). Hidden automatically for other types. |
| `Email` (`email`) | Email-validated input | For secondary contact emails if needed. |
| `URL` (`url`) | URL-validated input | For portfolio, LinkedIn, or GitHub URLs. |
| `Number` (`number`) | Numeric input | For age, years of experience, etc. |

### Using the Questions Admin Hub (`Applications → Questions`)

Opening **`/admin/applications/question/`** loads a custom **Grouped by Event** view:

- Each event row displays its location/date, **`Upcoming`** / **`Passed`** pill, Form status (**`Form Open`**, **`Form Closed`**, or **`No Form Created`**), total questions, and Required vs. Optional counts.
- Click **`Preview`** to expand an inline ordered table of every question on that event—built-ins display **`Locked`** while custom questions show **`Edit →`**.
- Click **`View Questions »`** to drill into that event's questions, or click **`View All Flat Table →`** (`?all=1`) for Django's standard searchable list.

### Built-In Public Submission Protections

When applicants visit `/applications/apply/<form_id>/`, the platform enforces several automatic safeguards:
- **Duplicate Prevention**: The same email address cannot submit multiple applications to the same event.
- **Organizer Self-Application Block**: An event's `owner` and `co_organizers` are blocked from applying as attendees to their own workshop.
- **Anti-Bot Defense**: Every public application form includes a hidden honeypot field, a cryptographically signed render timestamp (blocks instant bot submissions), a lightweight JS challenge token, spam/gibberish filtering, and per-IP burst rate limiting.

---

## 6. Reviewing Event Applications & Submitted Answers

### The Event Applications Hub (`Applications → Event applications`)

Go to **`Applications → Event applications`** (`/admin/applications/eventapplication/`). Because applications can only originate from real attendee submissions on the website, the **Add** button is intentionally disabled.

#### Grouped Overview (Default View)

By default, applications are grouped by workshop (newest events first):

- **Event Column**: Title, location/date, **`Upcoming`** or **`Passed`** badge. **Superadmins** also see the **Organizer** name (clickable directly to their `OrganizerApplication` when matched).
- **Expected Attendees**: Target capacity configured on the event.
- **Applicants**: Total submissions received.
- **Status Breakdown & Capacity Bar**: Color-coded counts (**Approved**, **Pending**, **Rejected**) plus a progress bar showing `X of Y target filled (Z%)` (turns green at 100%+).
- **Quick Actions**:
  - **`Preview`**: Expands a drawer right inside the table showing the **2 most recent applicants** with direct **`Review Answers →`** links.
  - **`View Applicants »`**: Drills into the full applicant list for that specific workshop.

#### Reviewing, Approving & Rejecting Applicants

After clicking **`View Applicants »`** for a workshop:

1. Click any applicant's name to open their full application record, including the styled **Submitted Responses** Q&A panel.
2. To make a decision on **`Pending`** applications, use any of three methods:
   - **Detail page**: Change **`Status`** to `Approved` or `Rejected` and click **Save**.
   - **Inline table**: Change **`Status`** dropdowns right in the drilled-down list and click **Save** at the bottom.
   - **Bulk actions**: Check multiple rows and select **`Approve selected attendee applications (pending only)`** or **`Reject selected attendee applications (pending only)`**.

> **Permanent Finalization Lock:** Once an attendee application is **`Approved`** or **`Rejected`**, its `status` field is permanently disabled and locked in Admin. Bulk actions automatically ignore already-finalized applications and report how many were skipped.

#### What Happens Automatically When You Approve an Attendee

1. **Participant Portal Account Provisioning**:
   - Creates a non-staff user account (`is_staff=False`, `is_superuser=False`) in the **`Participants`** group with a generated username (`<FirstName><1000–9999>`, e.g., `Ada4821`) and a random 10-character alphanumeric temporary password, flagging `must_change_password=True`.
   - If the attendee already has a Participant Portal account from a previous workshop, their existing account and password are preserved.
2. **Approval & Welcome Email**:
   - Sends an HTML + plain-text email via Resend containing confirmation details, workshop dates/format (including the private `Online meeting URL` for Online / Remote workshops), the `/portal/login/` link, and their login credentials (or existing-account note).

#### Resending Approval Emails & Troubleshooting Delivery

If an approved attendee says they never received their welcome email:

1. Drill into the event under **`Applications → Event applications`**.
2. Check the box next to the approved participant(s).
3. Run the bulk action **`Resend approval & portal login email (approved only)`**.

Unlike automatic approval emails (which send asynchronously in the background), this action runs **synchronously** (`sync=True`) and immediately displays either:
- A **green success banner** confirming delivery via Resend, or
- A **red error banner** showing the exact Resend API failure reason for immediate troubleshooting.

### The 3-Level Answers Explorer (`Applications → Answers`)

Use **`Applications → Answers`** (`/admin/applications/answer/`) whenever you want to inspect raw form responses cleanly without clutter:

- **Level 1 — Grouped by Event**: Shows every accessible event with **Respondents** count, **Total Answers**, **Latest Submission**, **`View Answers »`**, and a **`View All Flat Table →`** shortcut.
- **Level 2 — Applicants for One Event**: Displays **1 row per applicant** (newest submission first), with an instant client-side search box (**`Filter by name or email...`**), answer count, current application status badge, **`View Answers »`**, and a **`View Event Applications →`** shortcut.
- **Level 3 — Single Applicant's Q&A Cards**: Displays every question and response in exact form order inside clean cards, alongside question type, timestamp, application status, and a **`Review Application →`** button to jump straight to approval/rejection.

---

## 7. Managing Community Resources (Coaches, Sponsors, Partners & Tutorials)

All four community directory apps share two helpful features:

1. **Shared-View / Creator-Owned Scoping (for Organizers)**: Organizers can see all existing records (with their own records automatically pinned to the top), add new entries (auto-tagged with `created_by`), and edit/delete only entries they created. Superadmins have full edit/delete rights on all entries.
2. **Validated Admin Image Uploads**: Every photo, logo, and cover image field uses `ValidatedAdminImageField`:
   - Shows a thumbnail preview of the saved image and a **live in-browser preview** the moment you pick a new file before clicking Save.
   - Displays crisp thumbnails in Admin list tables.
   - Accepts **JPG, PNG, WebP, or GIF** up to **8 MB** (preventing oversized uploads from failing on Cloudinary).

### Coaches (`Coach → Coaches`)

- **Fields**: `Name`, `Role`, `Bio`, `Photo`, `GitHub` URL, `LinkedIn` URL, `Active`.
- **Where they appear**: Active coaches appear on the public **`/coaches/`** directory and can be attached to any workshop via `Event → Coaches` inline.

### Sponsors (`Sponsors → Sponsors`)

- **Fields**: `Name`, `Logo`, `Website`, `Tagline`, **`Tier`** (`Platinum`, `Gold`, `Silver`, `Community`), `Active`.
- **Where they appear & Homepage Curation Rule**:
  - All active sponsors appear on **`/sponsors/`** (grouped by tier) and on any **Event page** they are attached to via `Event → Sponsors`.
  - **Homepage (`/`) Curation**: To keep the platform homepage curated, only active sponsors created by a **Superadmin** (or legacy sponsors with `created_by = None`) appear in the Homepage sponsor showcase. Local sponsors created by Organizers automatically appear on their workshop pages and on `/sponsors/`, not on the global Homepage.

### Partners (`Partners → Partners`)

- **Fields**: `Name`, `Logo`, `Website`, `Tagline`, **`Category`** (`Global Partner`, `Event Partner`, `Community Supporter`), `Active`.
- **Inline Editing**: `Active` and `Category` can be updated directly from the list table (for records you own, or all records as Superadmin).
- **Where they appear**: Active partners appear grouped by category on **`/partners/`** and on the Homepage partners section.

### Tutorials (`Tutorials → Tutorials`)

- **Fields**: `Title`, `Slug` (auto-populated from title), `Excerpt`, `Content` (optional legacy plain-text block rendered above sections), **`Difficulty`** (`Beginner`, `Intermediate`, `Advanced`), **`Resource type`** (`Python & AI Tutorial`, `Organiser's Manual`, `Mentoring Guide`, `Tutorial Extension`), `Estimated minutes`, `Cover image`, `Published`.
- **Structured Sections (`TutorialSection` inline)**: Build multi-chapter guides using ordered blocks containing `Order` (`0` = first), optional `Heading` (`<h2>`), multi-paragraph `Body` (blank line separates paragraphs), `Code block` (preserves indentation), and syntax `Language` (`Python`, `HTML`, `CSS`, `JavaScript`, `Bash`, `Plain Text`).
  - *Note on Permissions*: Superadmins have full `TutorialSection` inline access automatically. Organizers have `Tutorial` permissions via the `Organizers` group and can edit tutorial fields directly (including `Content`); if an organizer needs to manage inline `TutorialSection` rows, a Superadmin can grant `tutorials | tutorial section` permissions to the `Organizers` group or user.
- **Automatic Learning Hub Sync**: Any published Tutorial with resource type **`Python & AI Tutorial`** or **`Tutorial Extension`** automatically appears both on the public **`/resources/`** page and inside the Participant Portal **Learning Hub** (`/portal/resources/`). **`Organiser's Manual`** and **`Mentoring Guide`** entries publish to `/resources/`.

---

## 8. Superadmin-Only Platform Administration

The following modules are restricted exclusively to **Superadmins** (`is_superuser=True`).

### 8.1 Portal Notifications (`Applications → Portal Notifications`)

Push targeted announcements directly to approved attendees inside `/portal/notifications/` and trigger their real-time unread bell badge:

- **Notification Content**: `Title`, `Message`, **`Level`** (`Info`, `Update`, or `Important` — controls the visual accent badge), and **`Is active`** (uncheck to archive/hide without deleting).
- **Audience Targeting** (validated on save):
  - **`All Approved Participants`** (`all`): Visible to every approved participant across the platform.
  - **`Specific Event Participants`** (`event`): Requires selecting an **`Event`**; visible only to approved attendees of that workshop.
  - **`Specific Participant`** (`user`): Requires selecting a **`Recipient`**; delivered as a direct message to that individual user.
- **Optional Action Button**: Add **`Action label`** (e.g., *Open Learning Hub*) and **`Action url`** (e.g., `/portal/resources/` or an external HTTPS link) to render a clickable button inside the notification card.
- **Read Tracking**: The **`Reads`** (`read_count`) column shows how many unique participants have marked the notification as read.

### 8.2 Community Blog & Subscriber Alerts (`Content → Blog posts`)

Create structured community articles at **`/admin/content/blogpost/`**:

- **Post Fields**: `Title`, `Slug` (auto-populated), `Author` (auto-fills from your name/username if left blank), `Published`, `Published at`, `Cover image` (collapsed, max 8 MB), `Excerpt` (shown on blog cards and used as the email preview paragraph; falls back to the opening paragraph if blank).
- **Multi-Section Authoring (`BlogSection` inline)**: Add ordered sections with `Order`, `Heading`, `Body` (blank lines create separate paragraphs), optional section `Image` (max 8 MB with live preview), and optional syntax-highlighted `Code block` + `Language`.
- **Automatic One-Time Newsletter Broadcast**:
  - Keep **`Notify subscribers`** checked to email all active newsletter subscribers automatically the **first time** the post is saved with `Published = True`.
  - **Duplicate Protection**: Drafts are never emailed, and editing an already-published post later never sends duplicate alerts (`newsletter_notified_at` records the send timestamp).
  - The **`Subscribers Emailed`** column clearly tracks status: **`Sent (Date)`**, **`Draft`**, **`Skipped`**, or **`Not sent yet`**.
- **Blog Bulk Actions**:
  - **`Send test preview email to myself`**: Sends a live test preview of up to **5 selected posts** to your Superadmin account email (`request.user.email`) without touching `newsletter_notified_at`.
  - **`Send blog post email alert to active newsletter subscribers`**: Manually triggers the subscriber alert for published posts that haven't been emailed yet (automatically skips drafts and already-sent posts).

### 8.3 Website Content CMS (`Content → Website Content`)

Edit website copy and hero/banner images safely without touching code at **`/admin/content/pagecontent/`**:

- **Visual Page Grid**: Opens a visual directory of **12 page scopes**: `Home`, `About`, `Support Us`, `Sponsors`, `Partners`, `Contribute`, `Resources`, `Newsletter`, `FAQ`, `Code of Conduct`, `Jobs`, and `Global (all pages)`.
- Click any page card to see its pre-seeded content keys. **Add** and **Delete** are intentionally disabled so template keys are never broken.
- **Content Types**: `Plain text (single line)`, `Rich text (multi-paragraph)`, and `Image upload` (e.g., homepage hero banner; clearing an image reverts cleanly to the template default).
- Every edit screen displays a yellow **Guidance (`What to write`)** banner explaining exactly where the block appears and recommended length. Leave a text block blank to fall back to the built-in default copy.
- **Instant Cache Refresh**: Saving any `PageContent` record automatically clears the `site_page_content_map` cache so updates appear immediately on the live site.

### 8.4 Website Menus & Global Footer Configuration (`Content → Website Menus`)

Manage site navigation and footer links at **`/admin/content/websitemenuitem/`**:

- **Header Navigation**:
  - Top-level links have `Position = Header` and `Parent = blank` (ordered sequentially: `Home (1)`, `Events (2)`, `Volunteer (3)`, `Resources (4)`, `Support Us (5)`, `What's New? (6)`, `Contact Us (7)`).
  - Add dropdown sub-links directly inside any top-level header item using the **`Dropdown child links`** inline table (or by setting `Parent` on a menu item). On desktop, dropdowns open on hover; on mobile, sub-menus stay collapsed until the visitor taps the parent item.
- **Footer Columns**:
  - Set `Position = Footer`, leave `Parent` blank, and enter a **`Footer column`** name (e.g., *Python Weekend*, *Support Us*, *Resources*, *Legal*) to group links under that heading.
- **Inline Controls**: Reorder `Order` or toggle `Is active` directly from the list view. Every save/delete automatically clears `site_menu_header` and `site_menu_footer` caches.
- **Global Footer Config (`Socials & Copyright`)**:
  - Click the **`Global Footer Config (Socials & Copyright)`** button at the top-right of the Website Menus page (or go to `/admin/content/footerconfig/`).
  - Edit the footer **`Tagline`**, **`Copyright text`** (supports `{year}` dynamic year placeholder), and **`Facebook`**, **`Instagram`**, **`Twitter / X`**, and **`LinkedIn`** URLs (leave any social URL blank to hide its icon). Saving automatically clears `site_footer_config`.

### 8.5 FlatPages (`Flatpages → Flat pages`)

Manage standalone static pages at **`/admin/flatpages/flatpage/`**:

- Automatically attaches the current `Site` on save so pages always resolve cleanly.
- **`/faq/`**: Format content using plain text **`Q: Your question?`** and **`A: Your answer text.`** lines—the FAQ template parses them into structured Q&A cards.
- **Standardized Layout Pages** (`/about/`, `/privacy/`, `/terms/`, `/code-of-conduct/`, `/support/`, `/partners/`, `/resources/`, `/contribute/`, `/jobs/`, `/organize/`): The Admin form displays a guidance banner reminding you that these pages use standardized templates whose headings and text blocks should be edited under **`Website Content (PageContent)`**.

### 8.6 Newsletters & Subscriber Hygiene (`Newsletter`)

#### Sending Newsletter Editions (`Newsletter → Newsletters`)

- Go to **`/admin/newsletter/newsletter/`** and click **Add newsletter**.
- Enter **`Subject`** and **`Content`**, then click **Save**.
- **Automatic Broadcast on Create**: Saving a newly created `Newsletter` automatically queues delivery to **all active subscribers**, embedding a personalized cryptographically signed **1-click unsubscribe link** for each recipient.
- To re-send an existing edition later, select it in the list and run **`Send selected newsletter(s) to all active subscribers`**.

#### Managing Subscribers (`Newsletter → Newsletter subscribers`)

Registered as a proxy over `subscribers.Subscriber` at **`/admin/newsletter/newslettersubscriber/`**:

- **`Known Member` Column (`✓` / `✗`) & `By community match` Filter**: Automatically cross-references every subscriber email against all registered Users, Event Applications, and Organizer Applications so you can instantly distinguish real community members from unknown emails / suspected bots.
- **Bulk Hygiene Actions**:
  - **`Deactivate selected subscribers`**: Marks selected rows `is_active = False` without deleting history.
  - **`Purge ALL inactive (unsubscribed) subscribers`**: Permanently deletes all inactive/unsubscribed records in one click.

### 8.7 Contact Messages & Spam Cleanup (`Core → Contact messages`)

Review public submissions from `/contact/` at **`/admin/core/contactmessage/`**:

- Filter by **`Interest`** (`Attend an event`, `Volunteer as a coach`, `Sponsor Python Weekend`, `Become a Partner`, `Something else`), **`Read`** status, or submission date.
- **Built-In Email Reply**: Open any message, type your response into the **`Reply`** field, and click **Save**. Whenever `Reply` is newly added or changed, the platform automatically:
  1. Marks **`Read = True`**.
  2. Stamps **`Replied at`** with the current timestamp.
  3. Emails your reply (with the sender's original message quoted below) directly via Resend.
- **Bulk Actions**:
  - **`Mark selected messages as read`**
  - **`Purge all detected bot/spam contact messages`**: Automatically removes messages matching bot signatures (camelCase single-token bot names without spaces or single-word messages).

### 8.8 Users, Groups & Email Infrastructure

- **Users & Groups (`Authentication and Authorization`)**: Manage user accounts, reset passwords, assign `is_staff` / `is_superuser`, or inspect `Organizers` and `Participants` group memberships.
- **Email Delivery Engine**:
  - Production emails are delivered through the **Resend HTTPS REST API** (`api.resend.com` over port 443) with automatic retry/backoff on HTTP 429 rate limits and optional SMTP fallback when Resend is unconfigured.
  - Controlled globally by environment variables: `EMAIL_ENABLED` (kill-switch), `RESEND_API_KEY`, `DEFAULT_FROM_EMAIL`, and `SITE_URL` (used for building absolute portal/admin/blog/unsubscribe links).

---

## 9. Quick-Reference Admin URL Map

| Admin Path | Purpose | Access |
|---|---|---|
| `/admin/` | Admin Dashboard Home | Organizer & Superadmin |
| `/admin/password_change/` | Change your own Admin password | Organizer & Superadmin |
| `/admin/content/event/` | Manage Workshops / Events | Scoped (Organizer) / All (Superadmin) |
| `/admin/applications/form/` | Manage Attendee Application Forms | Scoped (Organizer) / All (Superadmin) |
| `/admin/applications/question/` | Grouped Workshop Questions Manager | Scoped (Organizer) / All (Superadmin) |
| `/admin/applications/eventapplication/` | Event Applications Hub (Approve/Reject/Resend) | Scoped (Organizer) / All (Superadmin) |
| `/admin/applications/answer/` | 3-Level Submitted Answers Explorer | Scoped (Organizer) / All (Superadmin) |
| `/admin/coach/coach/` | Coaches & Mentors Directory | Shared View / Own Edit (Organizer) / All (Superadmin) |
| `/admin/sponsors/sponsor/` | Sponsors Directory | Shared View / Own Edit (Organizer) / All (Superadmin) |
| `/admin/partners/partner/` | Partners Directory | Shared View / Own Edit (Organizer) / All (Superadmin) |
| `/admin/tutorials/tutorial/` | Tutorials & Learning Hub Resources | Shared View / Own Edit (Organizer) / All (Superadmin) |
| `/admin/applications/organizerapplication/` | Review & Approve Organizer Applications | Superadmin only |
| `/admin/applications/portalnotification/` | Send & Manage Portal Notifications | Superadmin only |
| `/admin/content/blogpost/` | Author Blog Posts & Subscriber Alerts | Superadmin only |
| `/admin/content/pagecontent/` | Website Content CMS (12-Page Grid) | Superadmin only |
| `/admin/content/websitemenuitem/` | Header & Footer Navigation Menus | Superadmin only |
| `/admin/content/footerconfig/` | Global Footer Tagline, Copyright & Social Links | Superadmin only |
| `/admin/flatpages/flatpage/` | FAQ & Standalone FlatPages | Superadmin only |
| `/admin/newsletter/newsletter/` | Compose & Broadcast Newsletter Editions | Superadmin only |
| `/admin/newsletter/newslettersubscriber/` | Manage Subscribers & Filter Bots | Superadmin only |
| `/admin/core/contactmessage/` | Review, Reply & Purge Contact Inquiries | Superadmin only |
| `/admin/auth/user/` | User Accounts & Permissions | Superadmin only |
| `/admin/auth/group/` | Permission Groups (`Organizers`, `Participants`) | Superadmin only |

---

## 10. Troubleshooting & Common Questions

### Why is `Online meeting URL` (or `Location` / `Venue name` / GPS) greyed out on my Event?
The platform locks incompatible location fields based on **`Workshop type`**:
- **In-Person** workshops disable `Online meeting URL`.
- **Online / Remote** workshops disable `Location`, `Venue name`, `Latitude`, and `Longitude`.

If you are an **Organizer** and need to switch your workshop between In-Person and Online / Remote, ask a **Superadmin** to update `Workshop type` on your event.

### Why can't I check `Application open` on my Event?
If the event's **`Start date`** has already passed, the platform automatically closes and disables `Application open`. Update `Start date` to a future date (and ensure `Application deadline` is not in the past) before reopening applications.

### Why can't I edit or delete Question #1 (`Full Name`) or Question #2 (`Email Address`)?
Both questions are required system fields used to capture every applicant's identity and provision their Participant Portal account upon approval. They are permanently locked against edits and direct deletion. You can freely edit or delete any custom question (`#3` and above), or delete the entire `Form` / `Event` if needed.

### Why can't I change an `Approved` or `Rejected` application back to `Pending`?
Once a decision is saved on either an **Event Application** or an **Organizer Application**, email notifications and account provisioning are already triggered—so the `Status` field is permanently locked to prevent accidental re-sends or inconsistent accounts.

### An approved attendee says they didn't receive their Participant Portal credentials. What should I do?
1. Ask them to check their Spam/Promotions folder first.
2. In **`Applications → Event applications`**, drill into the workshop, select the approved attendee, and run **`Resend approval & portal login email (approved only)`**.
3. Check the top banner: a green banner confirms Resend accepted the email; a red banner displays the exact error message (such as an invalid recipient domain or missing `RESEND_API_KEY`).
4. Alternatively, the participant can reset their own password anytime at **`/portal/password-reset/`** using the exact email address they applied with.

### Why isn't the local sponsor I created showing up on the Homepage?
By design, the global Homepage (`/`) showcases only active sponsors created by **Superadmins** (plus legacy platform sponsors). Sponsors created by Organizers appear automatically on **`/sponsors/`** and on any **Event page** where they are attached via the `Sponsors` inline.

### A removed Co-Organizer says they can no longer log into `/admin/`. Why?
When a user is removed from an event's `Co organizers` list, the system checks whether they still own or co-organize any other workshops. If they have no remaining events (and are not a Superadmin), `is_staff` is automatically set to `False` for security. Re-adding them to an event (or re-enabling `Staff status` under `Users` by a Superadmin) restores access.

### Why did Django say I don't have permission to delete an Event when logged in as an Organizer?
If a Superadmin created an event-targeted **Portal Notification** pointing to that event, Django's cascade safety check requires `PortalNotification` delete permission (Superadmin-only). Ask a Superadmin to either delete/unlink that notification or delete the event.

### Why was my image upload rejected?
Admin image fields accept **JPG, PNG, WebP, or GIF** (and bulk event photos accept **JPG, PNG, or WebP**) with a maximum file size of **8 MB per image**. Compress or resize larger photos before uploading.
