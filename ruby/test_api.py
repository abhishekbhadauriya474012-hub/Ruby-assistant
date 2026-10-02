import threading
import time
import requests
import uvicorn
from ruby.main import app

def run_server():
    uvicorn.run(app, host='127.0.0.1', port=8001, log_level='error')

if __name__ == "__main__":
    server_thread = threading.Thread(target=run_server, daemon=True)
    server_thread.start()
    time.sleep(3)

    # Test the endpoint
    try:
        resp = requests.get('http://127.0.0.1:8001/api/v1/tasks', headers={'Authorization': 'Bearer invalid'})
        print(f'Status: {resp.status_code}')
        print(f'Response: {resp.text}')
    except Exception as e:
        print(f'Error: {e}')