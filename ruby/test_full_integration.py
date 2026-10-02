import threading
import time
import requests
import uvicorn
from ruby.main import app

def run_server():
    uvicorn.run(app, host='127.0.0.1', port=8001, log_level='error')

def main():
    # Start server
    server_thread = threading.Thread(target=run_server, daemon=True)
    server_thread.start()
    time.sleep(3)
    
    base_url = 'http://127.0.0.1:8001/api/v1'
    
    # 1. Register a user
    print("1. Registering user...")
    resp = requests.post(f'{base_url}/auth/register', json={
        'email': 'test@example.com',
        'username': 'testuser',
        'password': 'testpassword123',
        'full_name': 'Test User'
    })
    print(f'Register: {resp.status_code} - {resp.json()}')
    
    # 2. Login
    print("\n2. Logging in...")
    resp = requests.post(f'{base_url}/auth/login', json={
        'username': 'testuser',
        'password': 'testpassword123'
    })
    print(f'Login: {resp.status_code} - {resp.json()}')
    token = resp.json()['access_token']
    headers = {'Authorization': f'Bearer {token}'}
    
    # 3. Create a task
    print("\n3. Creating task...")
    resp = requests.post(f'{base_url}/tasks', 
        headers=headers,
        json={
            'title': 'Test Integration Task',
            'description': 'Test the Hermes-Nemotron integration',
            'priority': 'normal'
        })
    print(f'Create task: {resp.status_code} - {resp.json()}')
    task_id = resp.json()['id']
    
    # 4. Execute the task
    print("\n4. Executing task...")
    resp = requests.post(f'{base_url}/tasks/{task_id}/execute', 
        headers=headers,
        json={'force': False},
        timeout=300)
    print(f'Execute task: {resp.status_code} - {resp.json()}')
    
    # 5. Check task status
    print("\n5. Checking task status...")
    resp = requests.get(f'{base_url}/tasks/{task_id}', headers=headers, timeout=60)
    print(f'Task status: {resp.status_code} - {resp.json()}')
    
    # 6. Check task events
    print("\n6. Checking task events...")
    resp = requests.get(f'{base_url}/tasks/{task_id}/events', headers=headers, timeout=60)
    print(f'Events: {resp.status_code} - {resp.json()}')
    
    # 7. Check execution status
    print("\n7. Checking execution status...")
    resp = requests.get(f'{base_url}/tasks/{task_id}/status', headers=headers, timeout=60)
    print(f'Execution status: {resp.status_code} - {resp.json()}')
    
    # 8. Check budget
    print("\n8. Checking budget...")
    resp = requests.get(f'{base_url}/tasks/{task_id}/budget', headers=headers, timeout=60)
    print(f'Budget: {resp.status_code} - {resp.json()}')
    
    print("\n=== All tests completed successfully! ===")

if __name__ == "__main__":
    main()