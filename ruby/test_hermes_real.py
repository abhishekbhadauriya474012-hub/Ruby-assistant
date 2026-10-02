import threading
import time
import requests
import subprocess
import sys
import os

# Set environment variables
os.environ["HERMES__ENABLED"] = "true"
os.environ["HERMES__HOST"] = "localhost"
os.environ["HERMES__PORT"] = "8081"
os.environ["HERMES__PORT"] = "8081"
os.environ["MODEL__API_KEY"] = "test_key"
os.environ["PYTHONPATH"] = "D:\\ruby Assistant\\ruby"

def run_server():
    subprocess.run([
        "hermes", "serve", 
        "--port", "8081", 
        "--host", "127.0.0.1", 
        "--skip-build"
    ], stdout=subprocess.PIPE, stderr=subprocess.PIPE)

def main():
    # Start Hermes server
    print("Starting Hermes server...")
    proc = subprocess.Popen(
        ["hermes", "serve", "--port", "8081", "--host", "127.0.0.1", "--skip-build"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )
    
    print(f"Started Hermes server with PID: {proc.pid}")
    
    # Wait for server to start
    time.sleep(5)
    
    # Test health endpoint
    print("\nTesting health endpoint...")
    try:
        r = requests.get('http://127.0.0.1:8081/health', timeout=5)
        print(f'Health: {r.status_code} - {r.text[:200]}')
    except Exception as e:
        print(f'Health error: {e}')
    
    # Test OpenAPI spec
    print("\nChecking OpenAPI spec...")
    try:
        r = requests.get('http://127.0.0.1:8081/openapi.json', timeout=5)
        print(f'OpenAPI: {r.status_code}')
        if r.status_code == 200:
            paths = r.json().get('paths', {})
            task_paths = [p for p in paths.keys() if 'task' in p.lower()]
            print(f'Task-related paths: {task_paths}')
            if not task_paths:
                print("No task-related endpoints found")
    except Exception as e:
        print(f'OpenAPI error: {e}')
    
    # Test the proxy
    print("\nTesting Hermes proxy...")
    try:
        r = requests.get('http://127.0.0.1:8645/health', timeout=5)
        print(f'Proxy health: {r.status_code}')
    except Exception as e:
        print(f'Proxy health error: {e}')
    
    # Test Nemotron via proxy
    print("\nTesting Nemotron via proxy...")
    try:
        r = requests.post(
            'http://127.0.0.1:8645/v1/chat/completions',
            json={
                "model": "nvidia/nemotron-3-ultra-550b-a55b",
                "messages": [{"role": "user", "content": "Reply with exactly: RUBY REAL RUNTIME ONLINE"}],
                "max_tokens": 50
            },
            timeout=30
        )
        print(f'Nemotron via proxy: {r.status_code}')
        print(f'Response: {r.json()}')
    except Exception as e:
        print(f'Nemotron error: {e}')
    
    # Clean up
    print("\nShutting down...")
    subprocess.run(["hermes", "serve", "--stop"], capture_output=True)

if __name__ == "__main__":
    main()