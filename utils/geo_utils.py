import math

# Haversine formula: returns distance in kilometers
def haversine(lat1, lon1, lat2, lon2):
    R = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlambda/2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
    return R * c

def estimate_eta(distance_km, speed_kmh):
    if speed_kmh <= 0:
        speed_kmh = 20
    hours = distance_km / speed_kmh
    return hours * 60

# Distance from point to polyline in meters
# Prototype approach: compute distance to each segment with equirectangular approx
def _distance_point_segment(p, a, b):
    # p, a, b are (lat, lon)
    from math import radians, cos, hypot
    latp = radians(p[0]); lonp = radians(p[1])
    lat1 = radians(a[0]); lon1 = radians(a[1])
    lat2 = radians(b[0]); lon2 = radians(b[1])
    # convert to local cartesian using equirectangular approx
    xm1 = (lon1 - lonp) * cos((lat1 + latp) / 2)
    ym1 = (lat1 - latp)
    xm2 = (lon2 - lonp) * cos((lat2 + latp) / 2)
    ym2 = (lat2 - latp)
    dx = xm2 - xm1
    dy = ym2 - ym1
    if dx == 0 and dy == 0:
        d = math.hypot(xm1, ym1)
        return d * 6371000
    t = max(0, min(1, - (xm1*dx + ym1*dy) / (dx*dx + dy*dy)))
    xproj = xm1 + t*dx
    yproj = ym1 + t*dy
    d = math.hypot(xproj, yproj)
    return d * 6371000

def point_to_polyline_distance(point, polyline):
    if not polyline or len(polyline) < 2:
        return float('inf')
    min_d = float('inf')
    for i in range(len(polyline)-1):
        a = polyline[i]
        b = polyline[i+1]
        try:
            d = _distance_point_segment(point, a, b)
            if d < min_d:
                min_d = d
        except Exception:
            continue
    return min_d
