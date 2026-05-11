import threading
import uvicorn
import asyncio
import time
import requests
import socketio
import pytest
from d2.api.app import app

@pytest.fixture(scope="module")
def server():
    def run_server():
        uvicorn.run(app, host="127.0.0.1", port=8889, log_level="error")
    
    thread = threading.Thread(target=run_server, daemon=True)
    thread.start()
    
    # Wait for server to start
    timeout = 10
    start = time.time()
    while time.time() - start < timeout:
        try:
            requests.get("http://127.0.0.1:8889/v1/health")
            break
        except:
            time.sleep(0.5)
    
    yield "http://127.0.0.1:8889"

def test_socket_connection_success(server):
    sio = socketio.Client()
    sio.connect(server)
    assert sio.sid is not None
    sio.disconnect()

def test_socket_join_room(server):
    sio = socketio.Client()
    sio.connect(server)
    
    sio.emit("join_room", {"roomId": "patient:123"})
    time.sleep(0.1)
    
    sio.disconnect()
