import sys
import os
sys.path.insert(0, os.path.abspath("argos-py/src"))

from argos import create_client

def test_is_blocked():
    client = create_client(
        api_key=os.environ["ARGOS_API_KEY"],
        base_url=os.environ.get("ARGOS_BASE_URL", "http://localhost:7656")
    )
    
    ip = "127.0.0.1"
    blocked, reason = client.is_blocked(ip)
    print(f"IP: {ip}")
    print(f"Blocked: {blocked}")
    print(f"Reason: {reason}")
    
    client.close()

if __name__ == "__main__":
    test_is_blocked()
