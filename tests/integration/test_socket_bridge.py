import threading
import uvicorn
import asyncio
import time
import requests
import socketio
import pytest
from d2.api.app import app
from d2.api.session import InMemorySessionStore

@pytest.fixture(scope="module")
def server():
    # Use a thread so we share the InMemorySessionStore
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
    # Thread will be killed when main process exits since it's a daemon

@pytest.mark.asyncio
async def test_socket_connection_refused_no_auth(server):
    sio = socketio.AsyncClient()
    with pytest.raises(socketio.exceptions.ConnectionError):
        await sio.connect(server, auth={})

@pytest.mark.asyncio
async def test_socket_connection_success_with_auth(server):
    # Create a fake session in memory
    token = InMemorySessionStore.create_session({"role": "doctor", "sub": "test-sub"})
    
    sio = socketio.AsyncClient()
    await sio.connect(server, auth={"token": token})
    assert sio.sid is not None
    await sio.disconnect()

@pytest.mark.asyncio
async def test_socket_join_room(server):
    token = InMemorySessionStore.create_session({"role": "patient", "sub": "p-sub"})
    sio = socketio.AsyncClient()
    await sio.connect(server, auth={"token": token})
    
    # We can't easily verify the room membership from the client side without emitting back
    # But we can at least ensure the event doesn't crash the server
    await sio.emit("join_room", {"roomId": "patient:123"})
    await asyncio.sleep(0.1)
    
    await sio.disconnect()
