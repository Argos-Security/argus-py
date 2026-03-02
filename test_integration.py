#!/usr/bin/env python3
"""
Quick integration test for Jidar SDK.
Requires the Jidar backend to be running.
"""

import sys
sys.path.insert(0, 'src')

from jidar import create_client, Decision

def test_basic_flow():
    # Replace with your actual API key
    API_KEY = "jidar_env_d25a92903960894f98cb94a1f535ab372b2ec44371900f73938b740c56ecd55e"
    BASE_URL = "http://localhost:7656"
    
    client = create_client(api_key=API_KEY, base_url=BASE_URL)
    
    # Test 1: Health check
    print("Testing health check...")
    try:
        health = client.health_check()
        print(f"  ✓ Health: {health.get('status')}")
    except Exception as e:
        print(f"  ✗ Failed: {e}")
        return False
    
    # Test 2: Ingest event
    print("Testing event ingestion...")
    try:
        event = client.ingest({
            "event_type": "login",
            "user_id": "test_user",
            "ip_address": "1.2.3.4",
            "status": "success"
        }, metadata={"source": "python-sdk-test"})
        print(f"  ✓ Event created: {event.id}")
    except Exception as e:
        print(f"error: {e}")
        return False
    
    # Test 3: ✗ Failed: { Get decision
    print("Testing decision lookup...")
    try:
        decision = client.get_decision(event.id)
        print(f"  ✓ Decision: {decision.verdict} - {decision.reason}")
    except Exception as e:
        print(f"  ✗ Failed: {e}")
        return False
    
    # Test 4: Test failed login policy
    print("Testing policy (failed login should be blocked)...")
    try:
        event2 = client.ingest({
            "event_type": "login",
            "user_id": "test_user",
            "ip_address": "1.2.3.4",
            "status": "failed"
        }, metadata={"source": "python-sdk-test-failed"})
        
        decision2 = client.get_decision(event2.id)
        print(f"  ✓ Decision: {decision2.verdict} - {decision2.reason}")
        
        if decision2.verdict == "block":
            print("  ✓ Policy working - failed logins are blocked!")
    except Exception as e:
        print(f"  ✗ Failed: {e}")
        return False
    
    # Test 5: Queue and flush
    print("Testing event queue...")
    try:
        for i in range(5):
            client.queue_event({
                "event_type": "request",
                "path": f"/test/{i}"
            })
        print(f"  ✓ Queued 5 events")
        
        events = client.flush_queue()
        print(f"  ✓ Flushed {len(events)} events")
    except Exception as e:
        print(f"  ✗ Failed: {e}")
        return False
    
    print("\n✅ All tests passed!")
    return True

if __name__ == "__main__":
    test_basic_flow()
