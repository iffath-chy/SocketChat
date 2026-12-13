# SocketChat

A simple messaging app built with Python TCP sockets. One server relays messages between clients; each client window can both send and receive.

## Files
- `server.py` - TCP server (relays messages, announces joins/leaves, admin commands)
- `client.py` - GUI client (Tkinter), run one copy per user

## Run (macOS Terminal)
```bash
cd path/to/socketchat
python3 server.py      # Terminal tab 1
python3 client.py      # Terminal tab 2 (sender)
python3 client.py      # Terminal tab 3 (receiver)
```
Use `127.0.0.1` as the server address on one computer. For two devices on the same Wi-Fi, use the IP the server prints.

## Admin features
- Join with the name `admin` and the password `adminpass` (a password box appears).
- Admin commands, typed in the message box:
  - `/kick name` removes a user (they can rejoin)
  - `/ban name` removes a user and blocks that name (saved in `bans.txt`)
  - `/unban name` allows the name again
- The server checks permissions, so other users typing `/kick` get "Only the admin can use commands."

## Protocol
- Transport: TCP, port 5555
- Messages: JSON, one per line
  - client to server: `{"type":"join","name":"Percy","password":""}`, `{"type":"msg","text":"Hi"}`
  - server to client: `{"type":"welcome"}`, `{"type":"error","text":"..."}`, `{"type":"kicked","text":"..."}`, `{"type":"system","text":"..."}`, `{"type":"msg","from":"Percy","text":"Hi","time":"14:32"}`
