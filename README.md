# SafeBus Prototype

A Flask school bus tracking, parent request, and driver alert prototype backed by CSV data files and SQLite user authentication, with Leaflet.js live mapping.

## Features
- Role-based user registration and password-hashed login (`admin` and `parent` roles) backed by SQLite (`users.db`)
- Admin dashboard, live bus map tracking (`/admin/track`), alert acknowledgment (`/admin/alerts`), and missed-bus request handling (`/admin/requests`)
- Parent dashboard (`/parent`) and missed-bus request submission (`/parent/request`)
- Mobile GPS reporting (`/gps`) and JSON polling APIs (`/api/buses`, `/api/bus_locations`, `/api/alerts`, `/api/requests`, etc.)

## Tech Stack
- Python
- Flask & Flask-CORS
- Werkzeug Security & SQLite (auth)
- CSV storage with `filelock`
- Leaflet.js / HTML / CSS

## How to Run
```bash
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000` in your browser. You can register a new account at `/register` or sign in with the seeded demo accounts (`admin` / `adminpass`, `parent1` / `parentpass`).
