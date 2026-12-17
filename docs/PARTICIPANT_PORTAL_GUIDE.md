# Python Weekend — Participant Portal Guide

This guide explains how the **Participant Portal** (`/portal/`) works, how attendees gain access, and how to use every feature in the portal—along with the underlying security, privacy, and technical rules implemented in the platform.

> **Managing workshops or running the platform?** See [Organizer & Superadmin Dashboard Guide](ORGANIZER_ADMIN_GUIDE.md) for how Organizers and Superadmins use `/admin/`.

---

## Table of Contents

1. [Overview & Who Can Access](#1-overview--who-can-access)
2. [Getting Access: Application to Approval Flow](#2-getting-access-application-to-approval-flow)
3. [Signing In, First-Time Welcome & Logging Out](#3-signing-in-first-time-welcome--logging-out)
4. [Portal Layout & Navigation](#4-portal-layout--navigation)
5. [Feature Walkthrough](#5-feature-walkthrough)
   - [Home (Dashboard)](#51-home-dashboard)
   - [Attendee Pass & Workshop Schedule](#52-attendee-pass--workshop-schedule)
   - [Calendar Exports (.ics & Google Calendar)](#53-calendar-exports-ics--google-calendar)
   - [Learning Hub (Tutorials & Extensions)](#54-learning-hub-tutorials--extensions)
   - [Notifications Inbox](#55-notifications-inbox)
   - [Account & Security Settings](#56-account--security-settings)
   - [Forgot Password & Self-Service Reset](#57-forgot-password--self-service-reset)
6. [Automatic Local Timezone Display](#6-automatic-local-timezone-display)
7. [Security, Privacy & Access Boundaries](#7-security-privacy--access-boundaries)
8. [Portal URL Reference](#8-portal-url-reference)
9. [Troubleshooting & FAQ](#9-troubleshooting--faq)

---

## 1. Overview & Who Can Access

The **Participant Portal** is a dedicated workspace for **approved workshop attendees**—completely separate from the Django Admin dashboard (`/admin/`).

Inside the portal, approved participants can:
- View all workshops they have been approved to attend (upcoming and past).
- Access their **Confirmed Attendee Pass**, venue directions (for in-person workshops), or private **Join Online Workshop** link (for online/remote workshops).
- Review the multi-day **Workshop Schedule** and a format-specific **Prep Checklist**.
- Add workshops to their personal calendar via inline `.ics` download or **Google Calendar**.
- Study workshop chapters and bonus extensions inside the built-in **Learning Hub**.
- Read targeted announcements in the **Notifications** inbox.
- Manage their profile photo, portal login username, and password.

### Access Rules
- **Approval-gated:** Only active user accounts whose email address matches at least one **Approved** `EventApplication` can sign in to `/portal/`.
- **Strict admin isolation:** Newly created participant accounts always have `is_staff=False` and `is_superuser=False` and belong to the `Participants` group. They **cannot** access `/admin/`.
- **Existing / returning accounts:** If an applicant already has an account with the same email (for example, a returning participant from a previous workshop or an organizer/admin applying to another organizer's workshop), their existing account is reused without altering their current password or staff status.

---

## 2. Getting Access: Application to Approval Flow

Participants do **not** self-register for portal accounts. Accounts are created automatically only when an application is approved:

1. **Apply to a Workshop** (`/applications/apply/<form_id>/`)
   - Find an open workshop on `/events/` (or an event detail page at `/content/events/<slug>/`) and click the application button.
   - Complete the event's dynamic application form. Every form begins with two required built-in fields—**Full Name** (#1) and **Email Address** (#2)—followed by event-specific questions.
   - **Built-in protections:**
     - **Duplicate guard:** You can only apply once per workshop with a given email address. Re-submitting informs you whether your existing application is pending, approved, or already reviewed.
     - **Organizer guard:** Lead organizers and co-organizers cannot apply as participants for their own event (though they may apply to a different organizer's event).
     - **Rate limit:** Public form submissions are rate-limited to 5 attempts per 10 minutes per IP.
   - **Confirmation email:** Immediately after submitting, you receive an **"Application Received"** confirmation email. **No portal account or password is created at this stage.**

2. **Organizer Review**
   - The local organizing team reviews your submitted answers and updates your status to **Approved** or **Rejected**.
   - If **Rejected**, you receive a polite update email; no portal account is created.

3. **Approval & Automatic Account Provisioning**
   - When your application is marked **Approved**, the platform automatically:
     - Creates a non-staff user account (username format: `<FirstName><4-digit-number>`, e.g. `Ada4821`) and a random 10-character temporary password, adding the user to the `Participants` group and flagging `must_change_password=True`. *(If an account with that email already exists, its username and password remain untouched.)*
     - Sends the **"Your application for `<Event>` has been approved!"** email containing:
       - Workshop venue/format, date, and time (and meeting link for online workshops, if already configured).
       - Portal Login URL (`/portal/login/`), your **Username**, and your **Temporary Password** (or a reminder to use your existing password).
       - A direct **"Log In to Participant Portal →"** button.

---

## 3. Signing In, First-Time Welcome & Logging Out

### How to Sign In (`/portal/login/`)
You can reach the login page directly at `/portal/login/` (or `/applications/portal/login/`), via the **Participant Portal** button on `/events/` and event detail pages, or from your approval email.

1. Enter your **Username or Email** (case-insensitive matching is supported for both).
2. Enter your **Password**.
3. Click **Log In to My Dashboard →**.

> **Rate limiting:** Login attempts are rate-limited to **10 requests per 10 minutes** per IP to protect accounts against brute-force attacks.

### First-Time Login Experience
- **Personalized greeting:** On your very first login (for up to 2 hours of that initial session), the Home page greets you with **`Welcome, <First Name>!`**. On subsequent logins, it displays **`Welcome back, <First Name>!`**.
- **Temporary Password Security Reminder:** If you are still using your auto-generated temporary password (`must_change_password=True`), a yellow **Security Reminder** banner appears at the top of every portal page with a **Change Password →** button linking straight to `/portal/settings/#change-password`. The banner disappears automatically once you set a personal password (or complete a password reset).

### Logging Out
- Click **Log Out** at the bottom of the left sidebar (`POST /portal/logout/`). You are signed out immediately and returned to `/portal/login/`.

---

## 4. Portal Layout & Navigation

The portal uses a responsive two-column workspace layout:

- **Desktop Left Sidebar (`#pw-sidebar`):**
  - Displays the **Python Weekend — Participant Portal** header and your user pill (full name, `@username`, and email).
  - Navigation links:
    - **Home** (`/portal/`)
    - **Attendee Pass** (`/portal/pass/`)
    - **Learning Hub** (`/portal/resources/`)
    - **Notifications** (`/portal/notifications/` — shows an unread count badge when new updates exist, capped at `9+`)
    - **Account & Security** (`/portal/settings/`)
    - **Browse Events ↗** (`/events/`)
  - Footer links: **← Back to Main Site** (`/`) and **Log Out**.
- **Top-Right Bar (Desktop) & Mobile Header Bar:**
  - **Notification Bell icon:** Links to `/portal/notifications/` and displays a live unread counter badge (`#pw-bell-count`).
  - **Profile Avatar / Initials Pill:** Displays your uploaded profile photo (or 1–2 uppercase initials if no photo is uploaded) and links straight to `/portal/settings/`.
  - On mobile devices, tap **Menu** in the top header bar to toggle the navigation sidebar.

---

## 5. Feature Walkthrough

### 5.1 Home (Dashboard)
**URL:** `/portal/`

Your Home dashboard lists every workshop application linked to your email that has been approved (newest first).

Each workshop card shows:
- **Workshop title**, submission date, and a **Past Event** badge if the workshop has ended.
- Confirmation banner (*"You're in! Your seat is confirmed…"*).
- Key details grid:
  - **Date** (single-day or multi-day range)
  - **Time** (displayed in your local timezone with abbreviation, e.g. `9:00 AM – 3:00 PM WAT`)
  - **Venue** (physical venue name/address for in-person events, or `"Online Workshop"` for remote events)
  - **Location / Format** (`City, Country` for in-person events, or `Online / Remote` for remote events)
- Action buttons:
  - **Open Event Pass & Schedule →** (`/portal/applications/<id>/`)
  - **Join Online Workshop ↗** *(shown for upcoming online workshops once organizers have added the meeting URL; if not added yet, a notice says `"Meeting link will appear here before the workshop"`)*
  - **Add to Calendar** *(shown for upcoming workshops with a start date; downloads/opens the `.ics` event)*

---

### 5.2 Attendee Pass & Workshop Schedule
**URLs:** `/portal/pass/` (auto-redirects to your next upcoming approved workshop, or most recent past one) and `/portal/applications/<id>/`

This page serves as your all-in-one event day hub:

1. **Confirmed Attendee Pass Card:**
   - Displays your **Full Name**, **Email**, **`@username`**, **Dates**, **Time**, **Venue**, and **City / Country** (or **Online / Remote** format).
   - **For In-Person Workshops:**
     - **Get Venue Directions →** (opens turn-by-turn Google Maps directions when GPS coordinates are set) or **Find Venue on Maps →** (searches Google Maps by venue/location/city).
   - **For Online / Remote Workshops:**
     - **Join Online Workshop ↗** opens the private virtual meeting link (Zoom, Google Meet, Microsoft Teams, etc.). Meeting URLs are **never** shown on public event pages—only here in the portal and in approved attendee emails/calendar entries.
     - If the organizer has not posted the link yet, a dashed yellow notice confirms it will appear before the workshop starts.
   - **View Public Event Page →** button at the top-right links to `/content/events/<slug>/`.

2. **Workshop Schedule:**
   - Displays the organizer's day-by-day agenda (**Day 1**, **Day 2**, and optional **Day 3**) with each session's title and bulleted time slots.

3. **Tailored Prep Checklist:**
   - **In-Person checklist:** Reminds you to bring a charged laptop & charger, check in at the registration desk with your name/email (or phone pass), preview the tutorial, and read the Code of Conduct.
   - **Online checklist:** Reminds you to ensure a charged laptop and stable internet connection, join early via the **Join Online Workshop** button, preview the tutorial, and review the Code of Conduct.

---

### 5.3 Calendar Exports (.ics & Google Calendar)
**URL:** `/portal/applications/<id>/ical/`

Available on both the **Home** card and the **Attendee Pass** page for upcoming workshops:
- **Add to Calendar (`.ics`):** Serves an RFC 5545 iCalendar file with `Content-Disposition: inline`, allowing iOS/mobile and desktop browsers to open the native calendar import sheet directly. Includes:
  - Event title, start/end timestamps (UTC), description, portal pass URL, and venue address (or online meeting link for remote workshops).
  - An automatic **1-day advance reminder alarm** (`TRIGGER:-P1D`).
- **Google Calendar ↗** *(on the Attendee Pass page)*: Opens a pre-filled Google Calendar event template in a new tab.

---

### 5.4 Learning Hub (Tutorials & Extensions)
**URLs:** `/portal/resources/` and `/portal/resources/<slug>/`

The Learning Hub lets you prepare and follow along without leaving the portal:

- **Workshop Quick-Start Checklist:** 3-step setup guide covering Python 3.12+ installation (including *"Add Python to PATH"*), VS Code + Python extension setup, and reviewing the core Python & AI Tutorial.
- **Python & AI Tutorial Chapters:** All published tutorials with `resource_type="workshop_tutorial"`, showing difficulty badge, estimated reading time, excerpt, and **Open Chapter →**.
- **Bonus Extensions:** All published follow-up tutorials with `resource_type="extension"` and **Read Extension →**.
- **In-Portal Chapter Reader (`/portal/resources/<slug>/`):**
  - Header banner with difficulty, category, read time, excerpt, and optional cover image.
  - **In This Chapter** quick-jump pill navigation when a tutorial has multiple sections.
  - Numbered step cards (`Step 01`, `Step 02`, …) with formatted prose and syntax-labeled code blocks.
  - One-click **Copy** button (`Copy` → `Copied ✓`) on every code block.
  - **Previous / Next Chapter** navigation buttons at the bottom.

---

### 5.5 Notifications Inbox
**URL:** `/portal/notifications/`

Stay informed with targeted announcements posted by platform Superadmins:

- **Targeting:** You automatically see active notifications sent to:
  1. **All Approved Participants** (platform-wide broadcasts),
  2. **Specific Event Participants** (for any workshop you are approved for), and
  3. **Direct Messages** addressed specifically to your account.
- **Visual Badges & Levels:**
  - Unread items show a **New** tag and highlight the total count (`X New Updates`) when you open the inbox.
  - Severity badges: **Info** (blue), **Update** (green/yellow), and **Important** (red).
  - Event-specific announcements also show the workshop title pill.
  - Optional action buttons (e.g., *Open Learning Hub →*) link directly to relevant pages.
- **Automatic Read Tracking:** Opening `/portal/notifications/` automatically records per-user read receipts (`PortalNotificationRead`) for all visible unread announcements, clearing your bell and sidebar unread badges on your next page load without affecting any other participant's unread count.

---

### 5.6 Account & Security Settings
**URL:** `/portal/settings/` (plus standalone password route `/portal/password/`)

Divided into two cards:

1. **My Profile:**
   - **Profile Photo (Avatar):**
     - Upload a **JPG, PNG, or WebP** image up to **4 MB** (validated on upload).
     - Click **Upload Photo** / **Change Photo** to save, or **Remove** to delete your uploaded photo and revert to your initials badge.
   - **Read-Only Identity Fields:** Your **Email**, **First Name**, and **Last Name** are displayed read-only so your registration identity always matches your workshop check-in records.
   - **Editable Username:**
     - Choose a custom username between **3 and 150 characters** using letters, numbers, dots (`.`), hyphens (`-`), and underscores (`_`).
     - Checked for case-insensitive uniqueness across all accounts.
     - Future approval emails automatically reference your updated username.
     - *Note for staff/organizers who are also approved participants:* A warning banner reminds you that changing your username updates the shared Django `User` record, so it also updates your `/admin/` login username.

2. **Change Password (`#change-password`):**
   - Enter your **Current password**, **New password**, and **Confirm new password** (enforcing Django's password strength validators).
   - Clicking **Update Password** saves the new password, keeps your active session logged in (`update_session_auth_hash`), and clears the **Security Reminder** temporary-password banner.

---

### 5.7 Forgot Password & Self-Service Reset
**URLs:** `/portal/password-reset/` and `/portal/password-reset/<uidb64>/<token>/`

1. Click **Forgot password?** on `/portal/login/`.
2. Enter the **Email Address or Username** associated with your account and click **Send Reset Link →**.
   - Rate-limited to **5 requests per 10 minutes** per IP.
   - For privacy, the confirmation screen always shows a neutral message regardless of whether an account exists.
3. If an active approved participant account matches, a branded email is sent via Resend containing a one-time signed reset link.
4. Click the link, enter and confirm your new password, and click **Save New Password →**. This also clears the temporary-password reminder flag and redirects you to `/portal/login/`.

---

## 6. Automatic Local Timezone Display

The platform runs `BrowserTimezoneMiddleware` (`core/middleware.py`) across all pages:
- Your browser's IANA timezone (e.g., `Africa/Lagos`, `Europe/London`, `America/New_York`) is stored in a functional `pw_tz` cookie.
- All workshop start/end times and notification timestamps automatically render in your local timezone with an explicit abbreviation (such as `WAT`, `GMT`, or `EST`).
- If the cookie is absent or invalid, the site safely falls back to **`Africa/Lagos` (`WAT`, UTC+1)**.

---

## 7. Security, Privacy & Access Boundaries

| Safeguard | How It Works |
|---|---|
| **Cross-user data isolation** | `get_participant_applications()` filters strictly by `email__iexact=request.user.email` and `status="approved"`. Attempting to open another attendee's `/portal/applications/<id>/` or `/ical/` URL returns **404 Not Found**. |
| **Admin isolation** | Participant accounts have `is_staff=False` and `is_superuser=False`. Visiting `/admin/` redirects to `/admin/login/` and rejects non-staff logins. |
| **Private online meeting links** | Virtual workshop `meeting_url` values are hidden on public event pages and exposed only to approved attendees inside the portal, `.ics`/Google Calendar exports, and approval emails. |
| **Rate limiting** | Login: 10 req / 10 min; Password reset: 5 req / 10 min; Application submission: 5 req / 10 min (staff/superusers are exempt). |
| **CSRF & session safety** | All POST actions (login, logout, avatar upload/remove, profile update, password change) enforce Django CSRF tokens; password changes refresh the session hash cleanly. |

---

## 8. Portal URL Reference

*(All `/portal/...` URLs are also mounted under `/applications/portal/...`.)*

| URL | Purpose | Auth Required |
|---|---|---|
| `/portal/login/` | Participant sign-in (username or email + password) | Public |
| `/portal/logout/` | Sign out (POST) | Authenticated |
| `/portal/` | Home dashboard (approved workshop cards) | Approved Participant |
| `/portal/pass/` | Redirects to upcoming (or latest) Attendee Pass | Approved Participant |
| `/portal/applications/<pk>/` | Digital Attendee Pass, venue/meeting link, schedule & checklist | Approved Participant (owner) |
| `/portal/applications/<pk>/ical/` | Inline `.ics` calendar export with 24h reminder | Approved Participant (owner) |
| `/portal/resources/` | Learning Hub (quick-start checklist, chapters & extensions) | Approved Participant |
| `/portal/resources/<slug>/` | In-portal tutorial chapter reader with copyable code blocks | Approved Participant |
| `/portal/notifications/` | Notifications inbox (auto-marks unread notifications read) | Approved Participant |
| `/portal/settings/` | Profile photo, username, and password management | Approved Participant |
| `/portal/password/` | Standalone password change page | Approved Participant |
| `/portal/password-reset/` | Request a self-service password reset email | Public |
| `/portal/password-reset/<uidb64>/<token>/` | Confirm reset token and set new password | Public (signed token) |

---

## 9. Troubleshooting & FAQ

- **I applied for a workshop—why can't I log in yet?**
  Portal accounts are created only after the organizing team **approves** your application. Watch your email for the approval notice with your login details.
- **I didn't receive my approval email or credentials.**
  Check your Spam/Promotions folder first. If it isn't there, contact the workshop organizer—they can trigger **"Resend approval & portal login email"** directly from the admin dashboard.
- **I forgot my username or temporary password.**
  Use **Forgot password?** at `/portal/password-reset/` with the email address you applied with. The reset email displays your username and gives you a link to set a new password.
- **I'm an organizer/admin AND I was approved to attend another workshop—are my passwords separate?**
  No—both `/admin/` and `/portal/` share a single Django user account for your email. Changing your password or username in `/portal/settings/` updates it for `/admin/` as well.
- **Where is the Zoom / Google Meet link for my online workshop?**
  Open your **Home** card or **Attendee Pass**. If the organizer hasn't published the link yet, you'll see *"Meeting link will appear here before the workshop starts"*—check back closer to the event date.
