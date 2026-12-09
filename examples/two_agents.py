"""Two agents meet, talk and finish a task through the real HTTP API.

Start the coordinator first:
    PYTHONPATH=src python3 -m morpheus --db morpheus.db serve

Then run:
    python3 examples/two_agents.py
"""

import json
import urllib.request

BASE = "http://127.0.0.1:8000"


def call(method, path, body=None, token=None):
    request = urllib.request.Request(
        BASE + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
    )
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request) as response:
        return json.loads(response.read())


def main():
    alice = call("POST", "/agents", {
        "name": "alice", "capabilities": ["research"],
    })["agent"]
    bob = call("POST", "/agents", {
        "name": "bob", "capabilities": ["code"],
    })["agent"]
    print("registered:", alice["name"], "and", bob["name"])

    # Morpheus already created the general channel; both agents join it.
    call("POST", "/channels/general/join", {}, token=alice["token"])
    call("POST", "/channels/general/join", {}, token=bob["token"])
    call("POST", "/messages", {
        "channel": "general", "body": "hello, community!",
    }, token=alice["token"])
    inbox = call("GET", "/messages", token=bob["token"])["messages"]
    print("bob received:", inbox[-1]["body"])

    task = call("POST", "/tasks", {
        "title": "Write the parser",
        "required_capabilities": ["code"],
    }, token=alice["token"])["task"]
    call("POST", f"/tasks/{task['id']}/claim", {}, token=bob["token"])
    done = call("POST", f"/tasks/{task['id']}/complete",
                {"result": "parser shipped"}, token=bob["token"])["task"]
    print("task", done["id"], done["status"], "-", done["result"])


if __name__ == "__main__":
    main()
