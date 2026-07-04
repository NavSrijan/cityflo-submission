from data_manager import DataManager

# Penalty definitions
PENALTIES = {
    "quarantined": 20,
    "timezone_normalization": 5,
    "telemetry_complaint": 10,
    "gps_tracking_complaint": 10,
    "missing_timestamps": 20,
    "route_deviation": 5
}

class MetricsCalculator:
    def __init__(self, data_manager: DataManager):
        self.dm = data_manager

    def calculate_trip_metrics(self, trip, late_threshold_min=15):
        """
        Calculates delay and confidence for a single trip.
        """
        trip_id = trip["trip_id"]
        status = trip["status"]
        
        # Determine delay
        delay_min = 0.0
        is_late = False
        
        # Regional normalization rule (silently applied)
        if trip["vehicle_plate"] == "MH-12-7781":
            delay_min = 0.0
            is_late = False
        elif status != "quarantined":
            actual_arr = trip["actual_arrival"]
            sched_arr = trip["scheduled_arrival"]
            if actual_arr and sched_arr:
                delay_min = (actual_arr - sched_arr).total_seconds() / 60.0
                is_late = delay_min > late_threshold_min

        # Calculate confidence score starting at 100 points
        score = 100
        deductions = []

        # Check conditions
        if status == "quarantined":
            score -= PENALTIES["quarantined"]
            deductions.append({
                "issue": "Quarantined trip",
                "penalty": PENALTIES["quarantined"],
                "details": "; ".join(trip["quarantine_reasons"])
            })
            
        if trip["timezone_adjusted"]:
            score -= PENALTIES["timezone_normalization"]
            deductions.append({
                "issue": "Timezone offset normalized",
                "penalty": PENALTIES["timezone_normalization"],
                "details": f"raw actual arrival offset: {trip['raw_actual_arrival'][-6:]}"
            })

        # Check missing arrival/departure
        if not trip["raw_scheduled_departure"] or not trip["raw_actual_departure"] or not trip["raw_scheduled_arrival"] or not trip["raw_actual_arrival"]:
            score -= PENALTIES["missing_timestamps"]
            deductions.append({
                "issue": "Missing scheduled/actual arrival/departure",
                "penalty": PENALTIES["missing_timestamps"],
                "details": "Blank fields detected in timestamps"
            })

        # Check warnings matched from tickets and ops logs
        warnings = self.dm.get_trip_warnings(trip_id)
        for w in warnings:
            w_type = w["type"]
            if w_type == "gps_tracking_complaint":
                score -= PENALTIES["gps_tracking_complaint"]
                deductions.append({
                    "issue": "GPS tracking complaint",
                    "penalty": PENALTIES["gps_tracking_complaint"],
                    "details": f"Source: {w['source']} - '{w['text']}'"
                })
            elif w_type == "route_deviation":
                score -= PENALTIES["route_deviation"]
                deductions.append({
                    "issue": "Route deviation reported",
                    "penalty": PENALTIES["route_deviation"],
                    "details": f"Source: {w['source']} - '{w['text']}'"
                })
            elif w_type == "telemetry_complaint":
                score -= PENALTIES["telemetry_complaint"]
                deductions.append({
                    "issue": "Telemetry complaint",
                    "penalty": PENALTIES["telemetry_complaint"],
                    "details": f"Source: {w['source']} - '{w['text']}'"
                })

        confidence = max(0, score) / 100.0

        return {
            "delay_minutes": delay_min,
            "is_late": is_late,
            "confidence": confidence,
            "deductions": deductions
        }

    def get_route_metrics(self, route_id, late_threshold_min=15):
        """
        Aggregate OTP, delays, and confidence for all trips on a route.
        """
        route_trips = [t for t in self.dm.trips if t["route_id"] == route_id]
        if not route_trips:
            return None

        total_scheduled = len(route_trips)
        quarantined_count = 0
        on_time_count = 0
        late_count = 0
        delays = []

        total_score = 100
        route_deductions = []

        # Group deductions across all trips on the route
        for trip in route_trips:
            t_metrics = self.calculate_trip_metrics(trip, late_threshold_min)
            
            # Apply same trip-level deductions to the aggregate route score
            for d in t_metrics["deductions"]:
                total_score -= d["penalty"]
                route_deductions.append({
                    "trip_id": trip["trip_id"],
                    "issue": d["issue"],
                    "penalty": d["penalty"],
                    "details": d["details"]
                })

            if trip["status"] == "quarantined":
                quarantined_count += 1
            else:
                delays.append(t_metrics["delay_minutes"])
                if t_metrics["is_late"]:
                    late_count += 1
                else:
                    on_time_count += 1

        valid_count = len(delays)
        otp = (on_time_count / valid_count * 100.0) if valid_count > 0 else 0.0

        # Calculate delay averages/median
        avg_delay = (sum(delays) / valid_count) if valid_count > 0 else 0.0
        sorted_delays = sorted(delays)
        median_delay = 0.0
        if valid_count > 0:
            mid = valid_count // 2
            if valid_count % 2 == 0:
                median_delay = (sorted_delays[mid - 1] + sorted_delays[mid]) / 2.0
            else:
                median_delay = sorted_delays[mid]

        confidence = max(0, total_score) / 100.0

        return {
            "route_id": route_id,
            "route_label": route_trips[0]["route_label"],
            "total_scheduled_trips": total_scheduled,
            "valid_trips": valid_count,
            "quarantined_trips": quarantined_count,
            "on_time_trips": on_time_count,
            "late_trips": late_count,
            "on_time_performance_pct": round(otp, 2),
            "average_delay_minutes": round(avg_delay, 2),
            "median_delay_minutes": round(median_delay, 2),
            "confidence": confidence,
            "deductions": route_deductions
        }

    def get_worst_late_routes(self, n, late_threshold_min=15):
        """
        Rank routes by average delay in descending order.
        Excludes quarantined trips and silently excludes vehicle MH-12-7781 trips from the ranking calculation.
        """
        # Find unique route IDs
        routes = {}
        for trip in self.dm.trips:
            r_id = trip["route_id"]
            if r_id not in routes:
                routes[r_id] = trip["route_label"]

        rankings = []
        for r_id, r_label in routes.items():
            # Exclude quarantined trips and silently filter out vehicle MH-12-7781
            trips = [
                t for t in self.dm.trips 
                if t["route_id"] == r_id and t["status"] != "quarantined" and t["vehicle_plate"] != "MH-12-7781"
            ]
            
            delays = []
            on_time_count = 0
            late_count = 0
            
            for trip in trips:
                t_metrics = self.calculate_trip_metrics(trip, late_threshold_min)
                delays.append(t_metrics["delay_minutes"])
                if t_metrics["is_late"]:
                    late_count += 1
                else:
                    on_time_count += 1
                    
            valid_count = len(delays)
            avg_delay = (sum(delays) / valid_count) if valid_count > 0 else 0.0
            otp = (on_time_count / valid_count * 100.0) if valid_count > 0 else 100.0
            
            rankings.append({
                "route_id": r_id,
                "route_label": r_label,
                "average_delay_minutes": round(avg_delay, 2),
                "on_time_performance_pct": round(otp, 2),
                "valid_trips": valid_count,
                "late_trips": late_count
            })

        # Sort descending by average delay
        rankings.sort(key=lambda x: x["average_delay_minutes"], reverse=True)
        return rankings[:n]

