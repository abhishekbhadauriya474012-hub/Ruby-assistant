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
    
    print("=== Security Verification Tests ===\n")
    
    # 1. Register two users
    print("1. Registering user A...")
    resp = requests.post(f'{base_url}/auth/register', json={
        'email': 'usera@example.com',
        'username': 'usera',
        'password': 'password123',
        'full_name': 'User A'
    })
    print(f'Register A: {resp.status_code}')
    
    print("\n2. Registering user B...")
    resp = requests.post(f'{base_url}/auth/register', json={
        'email': 'userb@example.com',
        'username': 'userb',
        'password': 'password123',
        'full_name': 'User B'
    })
    print(f'Register B: {resp.status_code}')
    
    # 3. Login both users
    print("\n3. Logging in both users...")
    resp = requests.post(f'{base_url}/auth/login', json={
        'username': 'usera',
        'password': 'password123'
    })
    token_a = resp.json()['access_token']
    headers_a = {'Authorization': f'Bearer {token_a}'}
    
    resp = requests.post(f'{base_url}/auth/login', json={
        'username': 'userb',
        'password': 'password123'
    })
    token_b = resp.json()['access_token']
    headers_b = {'Authorization': f'Bearer {token_b}'}
    
    # 4. User A creates a task
    print("\n4. User A creates a task...")
    resp = requests.post(f'{base_url}/tasks', 
        headers=headers_a,
        json={'title': 'User A Task', 'description': 'Private task'})
    task_a_id = resp.json()['id']
    print(f'Task A created: {task_a_id}')
    
    # 5. User B tries to access User A's task (should fail)
    print("\n5. User B tries to access User A's task...")
    resp = requests.get(f'{base_url}/tasks/{task_a_id}', headers=headers_b)
    print(f'User B access: {resp.status_code} (expected 404)')
    
    # 6. User B tries to cancel User A's task (should fail)
    print("\n6. User B tries to cancel User A's task...")
    resp = requests.post(f'{base_url}/tasks/{task_a_id}/cancel', 
        headers=headers_b, json={'reason': 'trying to steal'})
    print(f'User B cancel: {resp.status_code} (expected 404)')
    
    # 7. User A creates a capability
    print("\n7. User A creates a capability (requires superuser)...")
    # This should fail for regular user
    resp = requests.post(f'{base_url}/capabilities', 
        headers=headers_a,
        json={'name': 'test.capability', 'display_name': 'Test', 'version': '1.0.0'})
    print(f'Create capability (non-superuser): {resp.status_code} (expected 403)')
    
    # 8. Test permission check for external action (should require confirmation)
    print("\n8. Checking permission for external action...")
    resp = requests.post(f'{base_url}/permissions/check', 
        headers=headers_a,
        json={'capability_id': 'test.capability', 'action': 'external_action'})
    print(f'Permission check: {resp.status_code} - {resp.json()}')
    
    # 9. Test permission check for read_only (should be allowed)
    print("\n9. Checking permission for read_only...")
    resp = requests.post(f'{base_url}/permissions/check', 
        headers=headers_a,
        json={'capability_id': 'test.capability', 'action': 'read_only'})
    print(f'Permission check: {resp.status_code} - {resp.json()}')
    
    # 10. Test invalid token
    print("\n10. Testing invalid token...")
    resp = requests.get(f'{base_url}/tasks', headers={'Authorization': 'Bearer invalid'})
    print(f'Invalid token: {resp.status_code} (expected 401)')
    
    # 11. Test expired token (we can't easily test this without manipulating time)
    print("\n11. Testing expired token (simulated)...")
    # We'll skip this as it requires time manipulation
    
    print("\n=== Security verification completed ===")

if __name__ == "__main__":
    main()