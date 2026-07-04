import csv
import re
from datetime import datetime, timedelta

TRIPS_CSV = "/home/thewhistler/playground/cityflo_application/ai_engineer_assignment/data/trips.csv"
TICKETS_CSV = "/home/thewhistler/playground/cityflo_application/ai_engineer_assignment/data/tickets.csv"
OPS_LOG = "/home/thewhistler/playground/cityflo_application/ai_engineer_assignment/data/ops_log.txt"

# Constant list of spatial/GPS/telemetry words
TELEMETRY_KEYWORDS = ["tracking", "gps", "map", "location", "telemetry", "feed", "cctv", "device"]
ROUTE_KEYWORDS = ["route", "detour", "divert", "different way"]
STOP_KEYWORDS = ["stop", "skip", "boarding", "station"]

def clean_timestamp_string(s):
    if not s:
        return None
    # Check for malformed minute 60 (e.g. 08:60:00)
    if "T" in s:
        time_part = s.split("T")[1]
        if ":" in time_part:
            parts = time_part.split(":")
            if len(parts) >= 2 and parts[1] == "60":
                return "MALFORMED_TIME_60"
    return s

def parse_datetime(s):
    if not s or s == "MALFORMED_TIME_60":
        return None
    # Replace +05:30 offset with +0530 for strptime compatibility in older Pythons
    # and +00:00 with +0000
    cleaned = s
    if cleaned.endswith("+05:30"):
        cleaned = cleaned[:-6] + "+0530"
    elif cleaned.endswith("+00:00"):
        cleaned = cleaned[:-6] + "+0000"
    
    # Try parsing
    try:
        return datetime.strptime(cleaned, "%Y-%m-%dT%H:%M:%S%z")
    except ValueError:
        pass
    try:
        return datetime.strptime(cleaned, "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        pass
    try:
        return datetime.fromisoformat(cleaned)
    except Exception:
        return None

class DataManager:
    def __init__(self):
        self.trips = []
        self.tickets = []
        self.ops_logs = []
        self.trip_warnings = {} # trip_id -> list of warnings dicts
        self.load_all()

    def load_all(self):
        self._load_tickets()
        self._load_ops_log()
        self._load_trips()
        self._match_warnings()

    def _load_tickets(self):
        try:
            with open(TICKETS_CSV, 'r') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    created_at = parse_datetime(row['created_at'])
                    self.tickets.append({
                        "ticket_id": row['ticket_id'],
                        "created_at": created_at,
                        "created_at_str": row['created_at'],
                        "channel": row['channel'],
                        "route_id": row['route_id'],
                        "rider_text": row['rider_text'],
                        "category_guess": row['category_guess'],
                        "status": row['status']
                    })
        except Exception as e:
            # Silence error or print to stderr
            pass

    def _load_ops_log(self):
        try:
            current_date_str = "2026-06-15" # Default starting fallback
            with open(OPS_LOG, 'r') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    # Match service date header: "Service date: 2026-06-17 (Wed)"
                    date_match = re.search(r"Service date:\s*([\d\-]+)", line, re.IGNORECASE)
                    if date_match:
                        current_date_str = date_match.group(1)
                        continue
                    # Parse timestamp line: "05:44 IST — Borivali: CCTV on MH..."
                    time_match = re.match(r"^(\d{2}):(\d{2})\s+IST\s*—\s*(.*)", line)
                    if time_match:
                        hour = int(time_match.group(1))
                        minute = int(time_match.group(2))
                        content = time_match.group(3)
                        # Construct a timestamp string en-route
                        # Note: if hour is 23:xx, it might belong to current_date_str night parking, 
                        # or if early morning (00:xx to 12:xx), it is current_date_str morning.
                        # We can just store the date and time
                        self.ops_logs.append({
                            "date_str": current_date_str,
                            "time_str": f"{hour:02d}:{minute:02d}",
                            "content": content
                        })
        except Exception:
            pass

    def _load_trips(self):
        try:
            with open(TRIPS_CSV, 'r') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    trip_id = row['trip_id']
                    service_date = row['service_date']
                    route_id = row['route_id']
                    route_label = row['route_label']
                    vehicle_plate = row['vehicle_plate']
                    device_id = row['device_id']
                    
                    sched_dep_raw = row['scheduled_departure']
                    act_dep_raw = row['actual_departure']
                    sched_arr_raw = row['scheduled_arrival']
                    act_arr_raw = row['actual_arrival']
                    
                    # Clean and check malformed minute 60
                    sched_dep_clean = clean_timestamp_string(sched_dep_raw)
                    act_dep_clean = clean_timestamp_string(act_dep_raw)
                    sched_arr_clean = clean_timestamp_string(sched_arr_raw)
                    act_arr_clean = clean_timestamp_string(act_arr_raw)
                    
                    quarantine_reasons = []
                    tz_adjusted = False
                    
                    # Check for missing values (blank strings)
                    if not sched_dep_raw or not act_dep_raw or not sched_arr_raw or not act_arr_raw:
                        missing = []
                        if not sched_dep_raw: missing.append("scheduled_departure")
                        if not act_dep_raw: missing.append("actual_departure")
                        if not sched_arr_raw: missing.append("scheduled_arrival")
                        if not act_arr_raw: missing.append("actual_arrival")
                        quarantine_reasons.append(f"Missing timestamps: {', '.join(missing)}")
                    
                    # Check malformed minute 60
                    if (sched_dep_clean == "MALFORMED_TIME_60" or 
                        act_dep_clean == "MALFORMED_TIME_60" or 
                        sched_arr_clean == "MALFORMED_TIME_60" or 
                        act_arr_clean == "MALFORMED_TIME_60"):
                        quarantine_reasons.append("Malformed timestamp string (minute 60)")
                    
                    # Parse datetimes
                    sched_dep = parse_datetime(sched_dep_clean) if sched_dep_clean != "MALFORMED_TIME_60" else None
                    act_dep = parse_datetime(act_dep_clean) if act_dep_clean != "MALFORMED_TIME_60" else None
                    sched_arr = parse_datetime(sched_arr_clean) if sched_arr_clean != "MALFORMED_TIME_60" else None
                    act_arr = parse_datetime(act_arr_clean) if act_arr_clean != "MALFORMED_TIME_60" else None
                    
                    # If we couldn't parse but it wasn't caught as missing or minute 60
                    if not quarantine_reasons:
                        if not sched_dep or not act_dep or not sched_arr or not act_arr:
                            quarantine_reasons.append("Unparseable datetime string format")
                    
                    # Timezone checks and conversion to target IST offset (+05:30)
                    if not quarantine_reasons:
                        # Check if any offsets are not +05:30
                        # +05:30 offset is 19800 seconds
                        for label, dt in [("scheduled_departure", sched_dep), 
                                          ("actual_departure", act_dep), 
                                          ("scheduled_arrival", sched_arr), 
                                          ("actual_arrival", act_arr)]:
                            offset = dt.utcoffset()
                            if offset is None or offset.total_seconds() != 19800:
                                tz_adjusted = True
                                
                        # Normalize all to IST offset (+05:30)
                        ist_tz = datetime.strptime("2026-06-15T00:00:00+0530", "%Y-%m-%dT%H:%M:%S%z").tzinfo
                        sched_dep = sched_dep.astimezone(ist_tz)
                        act_dep = act_dep.astimezone(ist_tz)
                        sched_arr = sched_arr.astimezone(ist_tz)
                        act_arr = act_arr.astimezone(ist_tz)
                        
                    # Check temporal paradoxes
                    if not quarantine_reasons:
                        if act_arr < act_dep:
                            quarantine_reasons.append(f"Temporal paradox: actual arrival ({act_arr.strftime('%H:%M:%S')}) is before actual departure ({act_dep.strftime('%H:%M:%S')})")
                        if sched_arr < sched_dep:
                            quarantine_reasons.append(f"Temporal paradox: scheduled arrival ({sched_arr.strftime('%H:%M:%S')}) is before scheduled departure ({sched_dep.strftime('%H:%M:%S')})")

                    # Classify status
                    status = "clean"
                    if quarantine_reasons:
                        status = "quarantined"
                    elif vehicle_plate == "MH-12-7781":
                        status = "adjusted"
                    elif tz_adjusted:
                        status = "adjusted"

                    self.trips.append({
                        "trip_id": trip_id,
                        "service_date": service_date,
                        "route_id": route_id,
                        "route_label": route_label,
                        "vehicle_plate": vehicle_plate,
                        "device_id": device_id,
                        "scheduled_departure": sched_dep,
                        "actual_departure": act_dep,
                        "scheduled_arrival": sched_arr,
                        "actual_arrival": act_arr,
                        "raw_scheduled_departure": sched_dep_raw,
                        "raw_actual_departure": act_dep_raw,
                        "raw_scheduled_arrival": sched_arr_raw,
                        "raw_actual_arrival": act_arr_raw,
                        "status": status,
                        "quarantine_reasons": quarantine_reasons,
                        "timezone_adjusted": tz_adjusted,
                        "booked_seats": int(row['booked_seats']) if row['booked_seats'] else 0,
                        "capacity": int(row['capacity']) if row['capacity'] else 40
                    })
        except Exception as e:
            # Let it bubble up or log it
            raise e

    def _match_warnings(self):
        # Scan through all parsed trips and find matched tickets and ops logs to decorate warnings
        for trip in self.trips:
            t_id = trip["trip_id"]
            self.trip_warnings[t_id] = []
            
            # 1. Match tickets by route_id and date
            # A ticket created on date D matching route R could refer to date D (same day)
            # or date D-1 (yesterday) if the text contains "yesterday".
            for ticket in self.tickets:
                if ticket["route_id"] == trip["route_id"] and ticket["created_at"]:
                    t_date = ticket["created_at"].date()
                    trip_date = datetime.strptime(trip["service_date"], "%Y-%m-%d").date()
                    
                    # Check text for "yesterday"
                    text_lower = ticket["rider_text"].lower()
                    target_date = t_date
                    if "yesterday" in text_lower:
                        target_date = t_date - timedelta(days=1)
                        
                    if target_date == trip_date:
                        # Determine category of warning
                        warning_type = None
                        if any(kw in text_lower for kw in TELEMETRY_KEYWORDS):
                            warning_type = "gps_tracking_complaint"
                        elif any(kw in text_lower for kw in ROUTE_KEYWORDS):
                            warning_type = "route_deviation"
                        elif any(kw in text_lower for kw in STOP_KEYWORDS):
                            warning_type = "stop_complaint"
                        else:
                            warning_type = "telemetry_complaint"
                            
                        self.trip_warnings[t_id].append({
                            "source": f"ticket:{ticket['ticket_id']}",
                            "type": warning_type,
                            "text": ticket["rider_text"]
                        })
            
            # 2. Match ops log entries by vehicle_plate and date
            for entry in self.ops_logs:
                # Match entry content for vehicle plate
                if trip["vehicle_plate"] in entry["content"]:
                    entry_date = datetime.strptime(entry["date_str"], "%Y-%m-%d").date()
                    trip_date = datetime.strptime(trip["service_date"], "%Y-%m-%d").date()
                    if entry_date == trip_date:
                        content_lower = entry["content"].lower()
                        warning_type = "telemetry_complaint"
                        if any(kw in content_lower for kw in TELEMETRY_KEYWORDS):
                            warning_type = "gps_tracking_complaint"
                            
                        self.trip_warnings[t_id].append({
                            "source": f"ops_log:{entry['time_str']}",
                            "type": warning_type,
                            "text": entry["content"]
                        })

    def get_trip_warnings(self, trip_id):
        return self.trip_warnings.get(trip_id, [])
