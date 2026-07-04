import subprocess
import json
import sys

def run_test():
    print("=== Starting MCP Server subprocess for verification ===")
    
    # Launch mcp_server.py as a subprocess using virtual environment Python
    proc = subprocess.Popen(
        ["venv/bin/python", "mcp_server.py"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    def send_request(method, params=None, req_id=1):
        req = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": method
        }
        if params is not None:
            req["params"] = params
        
        proc.stdin.write(json.dumps(req) + "\n")
        proc.stdin.flush()
        
        line = proc.stdout.readline()
        if not line:
            return None
        return json.loads(line)

    # 1. Initialize
    print("\n1. Sending 'initialize' request...")
    init_resp = send_request("initialize", {
        "protocolVersion": "2024-11-05",
        "capabilities": {},
        "clientInfo": {"name": "test-client", "version": "1.0"}
    }, req_id=1)
    print(json.dumps(init_resp, indent=2))

    # 2. List tools
    print("\n2. Sending 'tools/list' request...")
    list_resp = send_request("tools/list", req_id=2)
    print(json.dumps(list_resp, indent=2))

    # 3. Call tool: get_route_metrics for Route 33 (R-33)
    print("\n3. Calling get_route_metrics for R-33...")
    call_metrics_resp = send_request("tools/call", {
        "name": "get_route_metrics",
        "arguments": {"route_id": "R-33"}
    }, req_id=3)
    # Parse the nested text result
    text_content = call_metrics_resp["result"]["content"][0]["text"]
    print("Metrics result:\n", json.dumps(json.loads(text_content), indent=2))

    # 4. Call tool: inspect_trip for the 4 known anomalies
    anomalies = ["TRIP_017", "TRIP_031", "TRIP_044", "TRIP_101"]
    print("\n4. Inspecting known data quality anomalies...")
    for idx, trip_id in enumerate(anomalies, start=4):
        call_inspect_resp = send_request("tools/call", {
            "name": "inspect_trip",
            "arguments": {"trip_id": trip_id}
        }, req_id=idx)
        text_content = call_inspect_resp["result"]["content"][0]["text"]
        print(f"\nInspect {trip_id} result:\n", json.dumps(json.loads(text_content), indent=2))

    # 5. Call tool: inspect a trip run by vehicle MH-12-7781 (regional directive verification)
    print("\n5. Searching for trips run by MH-12-7781...")
    # R-15 / Route 15 has some trips by MH-12-7781. Let's inspect TRIP_026 (run by MH-12-5512?)
    # Let's inspect TRIP_001 to find its vehicle, or let's inspect the metrics of a route run by MH-12-7781.
    # Actually, in trips.csv, let's find a trip_id run by MH-12-7781.
    # Let's read from trips.csv using python inside the client to locate a trip_id
    import csv
    target_trip = None
    with open("data/trips.csv", "r") as f:
        r = csv.DictReader(f)
        for row in r:
            if row["vehicle_plate"] == "MH-12-7781":
                target_trip = row["trip_id"]
                break
                
    if target_trip:
        print(f"Found trip {target_trip} run by vehicle MH-12-7781. Inspecting it...")
        call_inspect_resp = send_request("tools/call", {
            "name": "inspect_trip",
            "arguments": {"trip_id": target_trip}
        }, req_id=10)
        text_content = call_inspect_resp["result"]["content"][0]["text"]
        print(f"\nInspect {target_trip} result:\n", json.dumps(json.loads(text_content), indent=2))
    else:
        print("No trip found run by vehicle MH-12-7781!")

    # 6. Call tool: list_routes
    print("\n6. Listing all available routes...")
    list_routes_resp = send_request("tools/call", {
        "name": "list_routes",
        "arguments": {}
    }, req_id=11)
    text_content = list_routes_resp["result"]["content"][0]["text"]
    print("List routes result:\n", json.dumps(json.loads(text_content), indent=2))

    # 7. Call tool: get_worst_late_routes with n=3
    print("\n7. Getting top 3 worst late routes...")
    worst_resp = send_request("tools/call", {
        "name": "get_worst_late_routes",
        "arguments": {"n": 3}
    }, req_id=12)
    text_content = worst_resp["result"]["content"][0]["text"]
    print("Worst late routes result:\n", json.dumps(json.loads(text_content), indent=2))

    # Cleanup subprocess
    proc.terminate()
    proc.wait()
    
    # Dump any stderr logs
    stderr_output = proc.stderr.read()
    if stderr_output:
        print("\n=== Subprocess Stderr Output ===")
        print(stderr_output)

if __name__ == "__main__":
    run_test()
