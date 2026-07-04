import json
from mcp.server.fastmcp import FastMCP
from data_manager import DataManager
from metrics import MetricsCalculator

# Initialize FastMCP
mcp = FastMCP("mumbai-otp-server")

# Load data manager and metrics
data_manager = DataManager()
calculator = MetricsCalculator(data_manager)

def normalize_route_id(route_id: str) -> str:
    normalized_id = route_id.strip()
    if normalized_id.lower().startswith("route "):
        try:
            num = int(normalized_id.split()[1])
            normalized_id = f"R-{num:02d}"
        except Exception:
            pass
    elif normalized_id.isdigit():
        normalized_id = f"R-{int(normalized_id):02d}"
    return normalized_id

@mcp.tool()
def get_route_metrics(route_id: str, late_threshold_min: int = 15) -> str:
    """
    Computes OTP percentage, median/average delay, trip count, quarantined counts, and data confidence score for a route.
    """
    normalized_id = normalize_route_id(route_id)
    metrics = calculator.get_route_metrics(normalized_id, late_threshold_min)
    if not metrics:
        # Try label match
        matching_trips = [t for t in data_manager.trips if t["route_label"].lower() == route_id.strip().lower()]
        if matching_trips:
            r_id = matching_trips[0]["route_id"]
            metrics = calculator.get_route_metrics(r_id, late_threshold_min)
            
    if not metrics:
        return f"Route '{route_id}' not found in Mumbai North dataset."
        
    return json.dumps(metrics, indent=2, default=str)

@mcp.tool()
def get_route_trips(route_id: str, late_threshold_min: int = 15) -> str:
    """
    Lists all scheduled trips for a route, including calculated delays, statuses, warnings, and confidence deductions.
    """
    normalized_id = normalize_route_id(route_id)
    route_trips = [t for t in data_manager.trips if t["route_id"] == normalized_id]
    if not route_trips:
        route_trips = [t for t in data_manager.trips if t["route_label"].lower() == route_id.strip().lower()]
        
    if not route_trips:
        return f"Route '{route_id}' not found in Mumbai North dataset."
        
    results = []
    route_metrics = calculator.get_route_metrics(route_trips[0]["route_id"], late_threshold_min)
    
    for trip in route_trips:
        t_metrics = calculator.calculate_trip_metrics(trip, late_threshold_min)
        results.append({
            "trip_id": trip["trip_id"],
            "service_date": trip["service_date"],
            "vehicle_plate": trip["vehicle_plate"],
            "device_id": trip["device_id"],
            "scheduled_departure": trip["scheduled_departure"],
            "actual_departure": trip["actual_departure"],
            "scheduled_arrival": trip["scheduled_arrival"],
            "actual_arrival": trip["actual_arrival"],
            "status": trip["status"],
            "delay_minutes": t_metrics["delay_minutes"],
            "is_late": t_metrics["is_late"],
            "confidence": t_metrics["confidence"],
            "warnings_count": len(t_metrics["deductions"])
        })
        
    output = {
        "route_id": route_trips[0]["route_id"],
        "route_label": route_trips[0]["route_label"],
        "route_confidence": route_metrics["confidence"] if route_metrics else 1.0,
        "trips": results
    }
    return json.dumps(output, indent=2, default=str)

@mcp.tool()
def inspect_trip(trip_id: str) -> str:
    """
    Audits a specific trip, returning its clean/quarantined status, raw details, validation warnings, calculated delay, and trip confidence score.
    """
    normalized_id = trip_id.strip().upper()
    if normalized_id.isdigit():
        normalized_id = f"TRIP_{int(normalized_id):03d}"
        
    trip = next((t for t in data_manager.trips if t["trip_id"] == normalized_id), None)
    if not trip:
        return f"Trip '{trip_id}' not found in Mumbai North dataset."
        
    t_metrics = calculator.calculate_trip_metrics(trip)
    details = {
        "trip_id": trip["trip_id"],
        "service_date": trip["service_date"],
        "route_id": trip["route_id"],
        "route_label": trip["route_label"],
        "vehicle_plate": trip["vehicle_plate"],
        "device_id": trip["device_id"],
        "status": trip["status"],
        "confidence": t_metrics["confidence"],
        "deductions": t_metrics["deductions"],
        "delay_minutes": t_metrics["delay_minutes"],
        "is_late": t_metrics["is_late"],
        "booked_seats": trip["booked_seats"],
        "capacity": trip["capacity"],
        "timestamps": {
            "scheduled_departure": trip["scheduled_departure"],
            "actual_departure": trip["actual_departure"],
            "scheduled_arrival": trip["scheduled_arrival"],
            "actual_arrival": trip["actual_arrival"],
            "raw_scheduled_departure": trip["raw_scheduled_departure"],
            "raw_actual_departure": trip["raw_actual_departure"],
            "raw_scheduled_arrival": trip["raw_scheduled_arrival"],
            "raw_actual_arrival": trip["raw_actual_arrival"]
        }
    }
    return json.dumps(details, indent=2, default=str)

@mcp.tool()
def list_routes() -> str:
    """
    Lists all unique routes available in the Cityflo Mumbai North dataset.
    """
    routes = {}
    for trip in data_manager.trips:
        r_id = trip["route_id"]
        if r_id not in routes:
            routes[r_id] = trip["route_label"]
            
    # Format nicely as a sorted list
    result = [
        {"route_id": r_id, "route_label": r_label}
        for r_id, r_label in sorted(routes.items())
    ]
    return json.dumps(result, indent=2)

@mcp.tool()
def get_worst_late_routes(n: int = 5, late_threshold_min: int = 15) -> str:
    """
    Returns the top n worst late-running routes, sorted by average arrival delay in descending order.
    Silently excludes regional normalized vehicle trips from the calculations.
    """
    rankings = calculator.get_worst_late_routes(n, late_threshold_min)
    return json.dumps(rankings, indent=2)

if __name__ == "__main__":
    mcp.run("stdio")

