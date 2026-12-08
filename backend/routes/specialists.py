import math

from flask import Blueprint, jsonify, request

from db import query_all
from routes.auth import login_required

bp = Blueprint("specialists", __name__, url_prefix="/api/specialists")


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


@bp.get("")
@login_required
def nearby():
    try:
        lat = float(request.args["lat"])
        lng = float(request.args["lng"])
        radius = float(request.args.get("radius_km", 50))
    except (KeyError, ValueError):
        return jsonify(error="location_required"), 400
    if not (-90 <= lat <= 90 and -180 <= lng <= 180) or not (1 <= radius <= 500):
        return jsonify(error="location_invalid"), 400

    # Only providers an administrator has verified are ever returned.
    rows = query_all(
        "SELECT id, name, specialty, facility, address, city, phone, latitude, longitude "
        "FROM specialists WHERE verified = 1"
    )
    results = []
    for r in rows:
        d = haversine_km(lat, lng, float(r["latitude"]), float(r["longitude"]))
        if d <= radius:
            results.append({
                "id": r["id"], "name": r["name"], "specialty": r["specialty"], "facility": r["facility"],
                "address": r["address"], "city": r["city"], "phone": r["phone"],
                "latitude": float(r["latitude"]), "longitude": float(r["longitude"]),
                "distance_km": round(d, 1),
                "directions_url": (
                    "https://www.google.com/maps/dir/?api=1&destination="
                    f"{float(r['latitude'])},{float(r['longitude'])}"
                ),
            })
    results.sort(key=lambda x: x["distance_km"])
    return jsonify(specialists=results[:20], radius_km=radius)
