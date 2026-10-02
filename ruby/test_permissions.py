import threading
import time
import requests
import uvicorn
from ruby.main import app

def run_server():
    uvicorn.run(app, host='127.0.0.1', port=8001, log_level='error')

def main():
    server_thread = threading.Thread(target=run_server, daemon=True)
    server_thread.start()
    time.sleep(3)
    
    base_url = 'http://127.0.0.1:8001/api/v1'
    
    print("=== Permission System Verification ===\n")
    
    # Register and login as superuser (first user becomes superuser in some setups, but let's test properly)
    print("1. Registering admin user...")
    resp = requests.post(f'{base_url}/auth/register', json={
        'email': 'admin@example.com',
        'username': 'admin',
        'password': 'admin123',
        'full_name': 'Admin User'
    })
    print(f'Register admin: {resp.status_code}')
    
    resp = requests.post(f'{base_url}/auth/login', json={
        'username': 'admin',
        'password': 'admin123'
    })
    token = resp.json()['access_token']
    headers = {'Authorization': f'Bearer {token}'}
    
    # Create a test capability
    print("\n2. Creating test capability...")
    resp = requests.post(f'{base_url}/capabilities', 
        headers=headers,
        json={
            'name': 'test.read_only_cap',
            'display_name': 'Read Only Capability',
            'version': '1.0.0',
            'description': 'A capability for read-only operations',
            'required_actions': ['read_only'],
            'risk_level': 'low'
        })
    print(f'Create capability: {resp.status_code} - {resp.json()}')
    
    # Create another user
    print("\n3. Registering regular user...")
    resp = requests.post(f'{base_url}/auth/register', json={
        'email': 'user@example.com',
        'username': 'regularuser',
        'password': 'password123',
        'full_name': 'Regular User'
    })
    print(f'Register user: {resp.status_code}')
    
    resp = requests.post(f'{base_url}/auth/login', json={
        'username': 'regularuser',
        'password': 'password123'
    })
    user_token = resp.json()['access_token']
    user_headers = {'Authorization': f'Bearer {user_token}'}
    
    # Test permission check for read_only on the new capability
    print("\n4. Checking permission for read_only on test capability...")
    resp = requests.post(f'{base_url}/permissions/check', 
        headers=user_headers,
        json={'capability_id': 'test.read_only_cap', 'action': 'read_only'})
    print(f'Permission check (read_only): {resp.status_code} - {resp.json()}')
    
    # Test permission check for external_action (should require confirmation)
    print("\n5. Checking permission for external_action (should require confirmation)...")
    resp = requests.post(f'{base_url}/permissions/check', 
        headers=user_headers,
        json={'capability_id': 'test.read_only_cap', 'action': 'external_action'})
    print(f'Permission check (external_action): {resp.status_code} - {resp.json()}')
    
    # Grant explicit permission for external_action
    print("\n6. Granting explicit permission for external_action...")
    resp = requests.post(f'{base_url}/permissions/grant', 
        headers=headers,
        json={
            'capability_id': 'test.read_only_cap',
            'action': 'external_action',
            'decision': 'allowed',
            'user-id': 'admin-user-id'  # This would need the actual user ID
        })
    print(f'Grant permission: {resp.status_code} - {resp.json()}')
    
    print("\n=== Permission system verification completed ===")

if __name__ == "__main__":
    main()