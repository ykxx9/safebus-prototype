import os
import json
import csv
import tempfile
import random
import string
from datetime import datetime, timezone
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_from_directory, flash
from flask_sqlalchemy import SQLAlchemy
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash
from utils.csv_helpers import read_csv, write_csv, append_csv
from utils.geo_utils import haversine, estimate_eta, point_to_polyline_distance

# ----- Config -----
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, 'data')
SAMPLE_DIR = os.path.join(BASE_DIR, 'sample_data')
os.makedirs(DATA_DIR, exist_ok=True)

# App
app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY') or os.urandom(24)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(BASE_DIR, 'users.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

db = SQLAlchemy(app)


# ===========================
# Database Model
# ===========================
class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='parent')
    parent_id = db.Column(db.String(20))


# Demo accounts, created on first run
def create_demo_users():
    demo_users = [
        ('admin', 'admin@safebus.local', os.getenv('ADMIN_PASSWORD', 'admin123'), 'admin', None),
        ('parent1', 'parent1@safebus.local', os.getenv('PARENT_PASSWORD', 'parent123'), 'parent', 'P1'),
    ]
    for username, email, password, role, parent_id in demo_users:
        if not User.query.filter_by(email=email).first():
            db.session.add(User(username=username, email=email,
                                password=generate_password_hash(password),
                                role=role, parent_id=parent_id))
    db.session.commit()


with app.app_context():
    db.create_all()
    create_demo_users()


# ----- Access control -----
def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            if request.path.startswith('/api/'):
                return jsonify({'error': 'login required'}), 401
            return redirect(url_for('login'))
        return fn(*args, **kwargs)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if session.get('role') != 'admin':
            if request.path.startswith('/api/'):
                return jsonify({'error': 'admin only'}), 403
            return redirect(url_for('login'))
        return fn(*args, **kwargs)
    return wrapper


# Each demo parent is linked to the sample child S1
PARENT_CHILDREN = {'P1': 'S1'}


def my_child_id():
    return PARENT_CHILDREN.get(session.get('parent_id'), 'S1')


# Utility to generate unique IDs
def gen_id(prefix='A'):
    ts = datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')
    suffix = ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
    return f"{prefix}{ts}{suffix}"

# On first run: copy sample_data to data
def ensure_data_loaded():
    if not any(os.scandir(DATA_DIR)):
        print('Populating data from sample_data...')
        for fname in os.listdir(SAMPLE_DIR):
            src = os.path.join(SAMPLE_DIR, fname)
            dst = os.path.join(DATA_DIR, fname)
            with open(src, 'rb') as fsrc, open(dst, 'wb') as fdst:
                fdst.write(fsrc.read())

ensure_data_loaded()

# ----- Routes: UI -----
@app.route('/')
def home():
    # Public landing page
    return render_template('home.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        if not username or not email or not password:
            flash('All fields are required.', 'warning')
            return redirect(url_for('register'))

        # Check if user already exists
        if User.query.filter((User.username == username) | (User.email == email)).first():
            flash('Username or email already exists.', 'warning')
            return redirect(url_for('register'))

        # New accounts are always parents, admin cannot be self-registered
        db.session.add(User(username=username, email=email,
                            password=generate_password_hash(password),
                            role='parent', parent_id='P1'))
        db.session.commit()

        flash('Registration successful! Please log in.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password, password):
            session.clear()
            session['user_id'] = user.id
            session['username'] = user.username
            session['role'] = user.role
            session['parent_id'] = user.parent_id
            if user.role == 'admin':
                return redirect(url_for('admin_dashboard'))
            return redirect(url_for('parent_dashboard'))

        flash('Invalid email or password.', 'danger')
        return redirect(url_for('login'))

    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))

# Admin pages
@app.route('/admin')
@admin_required
def admin_dashboard():
    return render_template('admin_dashboard.html')

@app.route('/admin/track')
@admin_required
def admin_track_bus():
    return render_template('admin_track_bus.html')

@app.route('/admin/alerts')
@admin_required
def admin_alerts():
    return render_template('admin_alerts.html')

@app.route('/admin/requests')
@admin_required
def admin_requests():
    return render_template('admin_requests.html')

# Parent pages
@app.route('/parent')
@login_required
def parent_dashboard():
    if session.get('role') != 'parent':
        return redirect(url_for('admin_dashboard'))
    return render_template('parent_dashboard.html')

@app.route('/parent/request')
@login_required
def parent_request():
    if session.get('role') != 'parent':
        return redirect(url_for('admin_dashboard'))
    return render_template('parent_request.html')

# Serve static (for convenience)
@app.route('/static/<path:path>')
def send_static(path):
    return send_from_directory('static', path)

# ----- API Endpoints -----

def load_buses():
    return read_csv(os.path.join(DATA_DIR, 'buses.csv'))

def load_routes():
    rows = read_csv(os.path.join(DATA_DIR, 'routes.csv'))
    # parse stops_json
    for r in rows:
        if 'stops_json' in r and r['stops_json']:
            try:
                r['stops'] = json.loads(r['stops_json'])
            except Exception:
                r['stops'] = []
    return rows

@app.route('/api/buses')
def api_buses():
    return jsonify(load_buses())

@app.route('/api/routes')
def api_routes():
    return jsonify(load_routes())

@app.route('/api/bus_locations')
def api_bus_locations():
    rows = read_csv(os.path.join(DATA_DIR, 'bus_locations.csv'))
    return jsonify(rows)

@app.route('/api/historical_routes')
@admin_required
def api_historical_routes():
    bus_id = request.args.get('bus_id')
    if not bus_id:
        return jsonify({'error': 'bus_id required'}), 400
    rows = read_csv(os.path.join(DATA_DIR, 'historical_routes.csv'))
    res = [r for r in rows if r.get('bus_id') == bus_id]
    return jsonify(res)

@app.route('/api/alerts')
@admin_required
def api_alerts():
    atype = request.args.get('type')
    student_id = request.args.get('student_id')
    rows = read_csv(os.path.join(DATA_DIR, 'alerts.csv'))
    if atype:
        rows = [r for r in rows if r.get('alert_type') == atype]
    if student_id:
        rows = [r for r in rows if r.get('student_id') == student_id]
    # simple pagination
    page = int(request.args.get('page', '1'))
    per = int(request.args.get('per', '50'))
    start = (page-1)*per
    return jsonify({'total': len(rows), 'page': page, 'per': per, 'alerts': rows[start:start+per]})

@app.route('/api/ack_alert', methods=['POST'])
@admin_required
def api_ack_alert():
    data = request.get_json() or {}
    aid = data.get('alert_id')
    if not aid:
        return jsonify({'error': 'alert_id required'}), 400
    alerts_path = os.path.join(DATA_DIR, 'alerts.csv')
    rows = read_csv(alerts_path)
    found = False
    for r in rows:
        if r.get('alert_id') == aid:
            r['acknowledged'] = 'true'
            found = True
    if not found:
        return jsonify({'error': 'alert not found'}), 404
    write_csv(alerts_path, rows)
    return jsonify({'status': 'ok'})

@app.route('/api/student_status')
@login_required
def api_student_status():
    sid = request.args.get('student_id')
    if session.get('role') != 'admin':
        sid = my_child_id()
    rows = read_csv(os.path.join(DATA_DIR, 'student_status.csv'))
    if sid:
        rows = [r for r in rows if r.get('student_id') == sid]
    # return latest per student
    latest = {}
    for r in rows:
        t = r.get('timestamp') or ''
        if r['student_id'] not in latest or t>latest[r['student_id']]['timestamp']:
            latest[r['student_id']] = r
    return jsonify(list(latest.values()))

@app.route('/api/missed_request', methods=['POST'])
@login_required
def api_missed_request():
    data = request.get_json() or {}
    parent_id = data.get('parent_id')
    child_id = data.get('child_id')
    if session.get('role') != 'admin':
        parent_id, child_id = session.get('parent_id'), my_child_id()
    try:
        lat = float(data.get('lat'))
        lng = float(data.get('lng'))
    except (TypeError, ValueError):
        return jsonify({'error': 'valid lat and lng required'}), 400
    if not parent_id or not child_id:
        return jsonify({'error': 'parent_id and child_id required'}), 400
    # create request
    req_id = gen_id('R')
    timestamp = datetime.now(timezone.utc).isoformat()
    request_row = {'request_id': req_id, 'parent_id': parent_id, 'child_id': child_id, 'timestamp': timestamp, 'status': 'pending', 'assigned_bus': '', 'message': ''}
    append_csv(os.path.join(DATA_DIR, 'missed_requests.csv'), request_row)

    # Auto-assignment logic (same as before)
    srows = read_csv(os.path.join(DATA_DIR, 'student_status.csv'))
    student_row = next((s for s in srows if s.get('student_id') == child_id), None)
    candidate_buses = []
    buses = read_csv(os.path.join(DATA_DIR, 'buses.csv'))
    bus_locs = read_csv(os.path.join(DATA_DIR, 'bus_locations.csv'))
    # find same route buses
    if student_row and student_row.get('bus_id'):
        route_buses = [b for b in buses if b.get('route_id') == student_row.get('route_id')]
        candidate_buses.extend(route_buses)
    # fallback: any bus within radius
    RADIUS_KM = 1.5
    if lat and lng:
        for bl in bus_locs:
            try:
                b_lat = float(bl.get('lat', 0) or 0)
                b_lng = float(bl.get('lng', 0) or 0)
            except Exception:
                continue
            dist_km = haversine(lat, lng, b_lat, b_lng)
            if dist_km <= RADIUS_KM and int(bl.get('available_seats') or 0) > 0:
                bus_meta = next((b for b in buses if b.get('bus_id')==bl.get('bus_id')), None)
                if bus_meta and bus_meta not in candidate_buses:
                    candidate_buses.append(bus_meta)
    # compute ETA and pick best
    best = None
    best_eta = None
    for cb in candidate_buses:
        bl = next((x for x in bus_locs if x.get('bus_id')==cb.get('bus_id')), None)
        if not bl:
            continue
        try:
            b_lat = float(bl.get('lat') or 0)
            b_lng = float(bl.get('lng') or 0)
        except Exception:
            continue
        dist_km = haversine(lat, lng, b_lat, b_lng)
        speed = float(bl.get('speed') or 20)
        if speed <=0:
            speed = 20.0
        eta_min = estimate_eta(dist_km, speed)
        if int(bl.get('available_seats') or 0) <=0:
            continue
        if best is None or eta_min < best_eta:
            best = cb
            best_eta = eta_min
    # Update missed_requests
    mpath = os.path.join(DATA_DIR, 'missed_requests.csv')
    mrows = read_csv(mpath)
    for r in mrows:
        if r.get('request_id') == req_id:
            if best:
                r['status'] = 'assigned'
                r['assigned_bus'] = best.get('bus_id')
                r['message'] = f'Assigned {best.get("bus_id")}'
                append_msg = {'alert_id': gen_id('A'), 'alert_type': 'bus_assigned', 'bus_id': best.get('bus_id'), 'student_id': child_id, 'description': f'Auto-assigned bus {best.get("bus_id")}', 'lat': lat or '', 'lng': lng or '', 'timestamp': datetime.now(timezone.utc).isoformat(), 'acknowledged': 'false', 'severity': 'low'}
                append_csv(os.path.join(DATA_DIR, 'alerts.csv'), append_msg)
            else:
                r['status'] = 'no_bus_available'
                r['message'] = 'No bus found'
                append_msg = {'alert_id': gen_id('A'), 'alert_type': 'child_missing', 'bus_id': '', 'student_id': child_id, 'description': 'Child missing — no bus available', 'lat': lat or '', 'lng': lng or '', 'timestamp': datetime.now(timezone.utc).isoformat(), 'acknowledged': 'false', 'severity': 'high'}
                append_csv(os.path.join(DATA_DIR, 'alerts.csv'), append_msg)
    write_csv(mpath, mrows)

    if best:
        return jsonify({'status': 'assigned', 'assigned_bus': best.get('bus_id'), 'eta_minutes': int(best_eta)})
    else:
        return jsonify({'status': 'no_bus_available'})

@app.route('/api/assign_bus', methods=['POST'])
@admin_required
def api_assign_bus():
    data = request.get_json() or {}
    request_id = data.get('request_id')
    bus_id = data.get('bus_id')
    if not request_id or not bus_id:
        return jsonify({'error': 'request_id and bus_id required'}), 400
    mpath = os.path.join(DATA_DIR, 'missed_requests.csv')
    rows = read_csv(mpath)
    found = False
    for r in rows:
        if r.get('request_id') == request_id:
            r['assigned_bus'] = bus_id
            r['status'] = 'assigned'
            found = True
    if not found:
        return jsonify({'error': 'request not found'}), 404
    write_csv(mpath, rows)
    return jsonify({'status': 'ok'})

@app.route('/api/drivercam_ingest', methods=['POST'])
def api_drivercam_ingest():
    # A camera device sends the X-Ingest-Key header, admins can also post from the browser
    key = os.getenv('INGEST_KEY')
    if session.get('role') != 'admin' and not (key and request.headers.get('X-Ingest-Key') == key):
        return jsonify({'error': 'not allowed'}), 403
    payload = request.get_json() or {}
    items = payload if isinstance(payload, list) else [payload]
    out = []
    for it in items:
        aid = gen_id('D')
        row = {'alert_id': aid, 'bus_id': it.get('bus_id',''), 'alert_type': it.get('alert_type','driver_distracted'), 'confidence': str(it.get('confidence',0)), 'timestamp': datetime.now(timezone.utc).isoformat(), 'description': it.get('description','')}
        append_csv(os.path.join(DATA_DIR, 'drivercam_alerts.csv'), row)
        # create alert if confidence high
        try:
            conf = float(it.get('confidence', 0))
        except (TypeError, ValueError):
            conf = 0.0
        if conf >= 0.7:
            alert = {'alert_id': gen_id('A'), 'alert_type': 'driver_suspicious', 'bus_id': it.get('bus_id',''), 'student_id': '', 'description': f"Drivercam: {it.get('alert_type')}", 'lat': it.get('lat',''), 'lng': it.get('lng',''), 'timestamp': datetime.now(timezone.utc).isoformat(), 'acknowledged': 'false', 'severity': 'high' if conf>0.9 else 'medium'}
            append_csv(os.path.join(DATA_DIR, 'alerts.csv'), alert)
            out.append({'created_alert': alert})
    return jsonify({'status': 'ok', 'created': out})

@app.route('/api/update_locations', methods=['POST'])
@admin_required
def api_update_locations():
    items = request.get_json() or []
    if not isinstance(items, list):
        items = [items]
    bl_path = os.path.join(DATA_DIR, 'bus_locations.csv')
    hist_path = os.path.join(DATA_DIR, 'historical_routes.csv')
    bl_rows = read_csv(bl_path)
    hist_rows = read_csv(hist_path)
    alerts_created = []
    for it in items:
        bus_id = it.get('bus_id')
        try:
            lat = float(it.get('lat'))
            lng = float(it.get('lng'))
        except (TypeError, ValueError):
            return jsonify({'error': 'valid lat and lng required'}), 400
        timestamp = it.get('timestamp') or datetime.now(timezone.utc).isoformat()
        speed = it.get('speed', 20)
        available_seats = it.get('available_seats', 0)
        # update or append
        updated = False
        for r in bl_rows:
            if r.get('bus_id') == bus_id:
                r.update({'lat': str(lat), 'lng': str(lng), 'timestamp': timestamp, 'speed': str(speed), 'available_seats': str(available_seats)})
                updated = True
        if not updated:
            bl_rows.append({'bus_id': bus_id, 'lat': str(lat), 'lng': str(lng), 'timestamp': timestamp, 'speed': str(speed), 'available_seats': str(available_seats)})
        # append to history
        hist_rows.append({'bus_id': bus_id, 'timestamp': timestamp, 'lat': str(lat), 'lng': str(lng)})
        # Run route deviation checks
        buses = read_csv(os.path.join(DATA_DIR, 'buses.csv'))
        routes = load_routes()
        busmeta = next((b for b in buses if b.get('bus_id')==bus_id), None)
        if busmeta:
            route_id = busmeta.get('route_id')
            route = next((r for r in routes if r.get('route_id')==route_id), None)
            if route and route.get('stops'):
                polyline = [(float(s.get('lat')), float(s.get('lng'))) for s in route.get('stops')]
                # distance from route
                dist_m = point_to_polyline_distance((lat, lng), polyline)
                if dist_m > 150:
                    alert = {'alert_id': gen_id('A'), 'alert_type': 'route_deviation', 'bus_id': bus_id, 'student_id': '', 'description': f'Bus deviated {int(dist_m)} m from route {route_id}', 'lat': lat, 'lng': lng, 'timestamp': datetime.now(timezone.utc).isoformat(), 'acknowledged': 'false', 'severity': 'medium'}
                    append_csv(os.path.join(DATA_DIR, 'alerts.csv'), alert)
                    alerts_created.append(alert)
        # unauthorized stop: speed==0 and not at a stop for > configured seconds
        # For prototype: if speed==0 and not near any stop (<50m) create unauthorized_stop
        if float(speed) == 0 and busmeta and route and route.get('stops'):
            near_stop = False
            for s in route.get('stops'):
                sd = haversine(lat, lng, float(s.get('lat')), float(s.get('lng')))
                if sd*1000 <= 50:
                    near_stop = True
                    break
            if not near_stop:
                alert = {'alert_id': gen_id('A'), 'alert_type': 'unauthorized_stop', 'bus_id': bus_id, 'student_id': '', 'description': 'Stopped at unauthorized location', 'lat': lat, 'lng': lng, 'timestamp': datetime.now(timezone.utc).isoformat(), 'acknowledged': 'false', 'severity': 'high'}
                append_csv(os.path.join(DATA_DIR, 'alerts.csv'), alert)
                alerts_created.append(alert)
    # atomic writes
    write_csv(bl_path, bl_rows)
    write_csv(hist_path, hist_rows)
    return jsonify({'status': 'ok', 'alerts_created': alerts_created})

@app.route('/api/requests')
@admin_required
def api_requests():
    rows = read_csv(os.path.join(DATA_DIR, 'missed_requests.csv'))
    return jsonify(rows)

@app.route("/gps")
@admin_required
def mobile_gps():
    return render_template("mobile_gps.html")


# Run server
if __name__ == '__main__':
    app.run(debug=os.getenv('FLASK_DEBUG') == '1', port=int(os.getenv('PORT', 5000)))
