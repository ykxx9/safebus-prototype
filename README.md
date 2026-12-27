# SafeBus: School Bus Tracking Prototype

**Live demo:** https://safebus-prototype.onrender.com

_Hosted on Render's free plan, so the first load can take about a minute._

A prototype I built to help a school and parents keep track of buses: live bus positions, missed-bus requests and safety alerts.

## Demo login

| Role | Email | Password |
|---|---|---|
| Admin | `admin@safebus.local` | `admin123` |
| Parent | `parent1@safebus.local` | `parent123` |

## Features

- Live bus map (Leaflet + OpenStreetMap)
- Admin dashboard with alerts, bus history and missed-bus requests
- Parent dashboard showing only their own child, with a missed-bus button
- Alerts for route deviation, unplanned stops and driver-camera events
- Phone GPS page (`/gps`) that sends a bus's position (admin only)
- Email and password login with hashed passwords; new sign-ups are always parents

## Built with

Python, Flask, Flask-SQLAlchemy, CSV files for bus data, Leaflet.js

## Run locally

```bash
git clone https://github.com/ykxx9/safebus-prototype.git
cd safebus-prototype
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000

## Good to know

- All children, buses and locations are made-up sample data.
- Every parent account is linked to the same sample child.
- A camera device can post to `/api/drivercam_ingest` with the `X-Ingest-Key` header if `INGEST_KEY` is set.
- `ADMIN_PASSWORD` and `PARENT_PASSWORD` change the demo passwords (before first run).
- This is a demo. Data is stored in SQLite and resets when the app is redeployed.
