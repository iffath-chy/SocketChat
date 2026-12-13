"""
SocketChat - SERVER (with admin features)
Run with:  python3 server.py

How it works:
  1. The server listens on a TCP port.
  2. Each client that connects gets its own thread.
  3. Whatever one client sends, the server relays to everyone.
  4. The user named "admin" (with the right password) can use:
         /kick name     remove a user (they can come back)
         /ban name      remove a user and block that name
         /unban name    allow a banned name again
     The SERVER checks the permission, so a hacked client cannot cheat.
Messages are JSON, one per line, e.g. {"type": "msg", "text": "Hi"}
"""
import socket
import threading
import json
import time

HOST = "0.0.0.0"   # listen on all network interfaces
PORT = 5555
ADMIN_PASSWORD = "adminpass"   # simple on purpose; a real app would store a hash
BANS_FILE = "bans.txt"         # banned names, one per line

clients = {}                 # socket -> username
lock = threading.Lock()      # protects the clients dictionary


def send(sock, data):
    """Send one JSON message (ends with a newline so the receiver knows where it stops)."""
    sock.sendall((json.dumps(data) + "\n").encode("utf-8"))


def broadcast(data):
    """Send a message to every connected client."""
    with lock:
        for s in list(clients):
            try:
                send(s, data)
            except OSError:
                pass         # that client is gone; its own thread will clean up


def tell(sock, text):
    """Send a private system message to ONE client."""
    try:
        send(sock, {"type": "system", "text": text})
    except OSError:
        pass


# ---------------------------------------------------------------------
# Ban list (stored in a text file so bans survive a server restart)
# ---------------------------------------------------------------------
def load_bans():
    try:
        with open(BANS_FILE) as f:
            return [line.strip().lower() for line in f if line.strip()]
    except FileNotFoundError:
        return []


def save_bans(names):
    with open(BANS_FILE, "w") as f:
        f.write("".join(n + "\n" for n in names))


# ---------------------------------------------------------------------
# Admin commands
# ---------------------------------------------------------------------
def kick(name, word):
    """Disconnect the user called `name`. Returns their name, or None if not online."""
    with lock:
        target = None
        for s, n in clients.items():
            if n.lower() == name.lower():
                target = s
                break
        if target is None:
            return None
        username = clients.pop(target)      # removed first, so no "left" notice later
    try:
        send(target, {"type": "kicked", "text": f"You were {word} by the admin."})
        target.shutdown(socket.SHUT_RDWR)   # wakes up that client's thread
    except OSError:
        pass
    target.close()
    return username


def handle_command(sock, username, text):
    """Runs when a message starts with '/'."""
    # Permission check happens HERE, on the server.
    if username.lower() != "admin":
        tell(sock, "Only the admin can use commands.")
        return

    parts = text.split(maxsplit=1)
    command = parts[0].lower()
    target = parts[1].strip() if len(parts) > 1 else ""
    if command not in ("/kick", "/ban", "/unban") or not target:
        tell(sock, "Use: /kick name   /ban name   /unban name")
        return

    if command == "/unban":
        bans = load_bans()
        if target.lower() in bans:
            save_bans([n for n in bans if n != target.lower()])
            tell(sock, f"{target} is no longer banned.")
            print(f"[admin] unbanned {target}")
        else:
            tell(sock, f"{target} is not on the ban list.")
        return

    if target.lower() == "admin":
        tell(sock, "You can't kick or ban the admin.")
        return

    if command == "/ban":
        bans = load_bans()
        if target.lower() not in bans:
            bans.append(target.lower())
            save_bans(bans)
        removed = kick(target, "banned")
        print(f"[admin] banned {target}")
        if removed:
            broadcast({"type": "system", "text": f"{removed} was banned by the admin"})
        else:
            tell(sock, f"{target} isn't online, but the name is now banned.")
    else:  # /kick
        removed = kick(target, "kicked")
        print(f"[admin] kicked {target}")
        if removed:
            broadcast({"type": "system", "text": f"{removed} was kicked by the admin"})
        else:
            tell(sock, f"No user named {target} is online.")


# ---------------------------------------------------------------------
# One thread per client
# ---------------------------------------------------------------------
def handle_client(sock, addr):
    reader = sock.makefile("r", encoding="utf-8")
    username = None
    try:
        # Step 1: the first message must be a "join" with a username
        join = json.loads(reader.readline())
        name = join.get("name", "").strip()
        password = join.get("password", "")

        error = None
        if not name:
            error = "Please enter a name."
        elif name.lower() in load_bans():
            error = "You are banned from this server."
        elif name.lower() == "admin" and password != ADMIN_PASSWORD:
            error = "Wrong admin password."

        with lock:
            if error is None and name.lower() in [n.lower() for n in clients.values()]:
                error = "That name is already taken."
            if error is None:
                clients[sock] = name
                username = name

        if username is None:
            send(sock, {"type": "error", "text": error})
            return

        send(sock, {"type": "welcome"})
        print(f"[+] {username} joined from {addr[0]}")
        broadcast({"type": "system", "text": f"{username} joined the chat"})

        # Step 2: keep reading messages from this client
        for line in reader:
            data = json.loads(line)
            text = data.get("text", "").strip()
            if data.get("type") != "msg" or not text:
                continue
            if text.startswith("/"):
                handle_command(sock, username, text)
            else:
                print(f"[msg] {username}: {text}")
                broadcast({
                    "type": "msg",
                    "from": username,
                    "text": text,
                    "time": time.strftime("%H:%M"),
                })
    except (OSError, ValueError):
        pass                 # connection dropped or bad data
    finally:
        # Step 3: clean up when the client leaves
        with lock:
            was_present = clients.pop(sock, None) is not None
        sock.close()
        if username and was_present:     # kicked users were already removed
            print(f"[-] {username} left")
            broadcast({"type": "system", "text": f"{username} left the chat"})


def local_ip():
    """Best-effort guess of this computer's LAN address (to show on screen)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))   # no data is sent
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def main():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)   # TCP
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((HOST, PORT))
    server.listen()
    print("=" * 40)
    print(" SocketChat server is running")
    print(f" Port: {PORT}")
    print(f" Same computer: 127.0.0.1")
    print(f" Other devices: {local_ip()}")
    print(f" Admin login: name 'admin' + password '{ADMIN_PASSWORD}'")
    print("=" * 40)
    try:
        while True:
            sock, addr = server.accept()      # waits for a new client
            threading.Thread(target=handle_client, args=(sock, addr), daemon=True).start()
    except KeyboardInterrupt:
        print("\nServer stopped.")
    finally:
        server.close()


if __name__ == "__main__":
    main()
