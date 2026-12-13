"""
SocketChat - CLIENT (sender + receiver in one window)
Run with:  python3 client.py

How it works:
  - The SEND side: when you press Enter, the text goes to the server over TCP.
  - The RECEIVE side: a background thread listens for messages from the server
    and puts them in a queue; the window checks that queue every 100 ms.
    (Tkinter is not thread-safe, so only the main thread touches the screen.)
  - Admin: log in with the name "admin" (a password box appears), then type
    /kick name, /ban name or /unban name. The server checks the permission.
"""
import socket
import threading
import json
import queue
import tkinter as tk

PORT = 5555

# ---- Colors and font (the whole look of the app lives here) ----
BG, PANEL, TEXT = "#1e1f26", "#2a2c36", "#f0f0f5"
MUTED, ACCENT = "#8b8fa3", "#6c8cff"
GREEN, RED = "#4ade80", "#f87171"
FONT = "Helvetica"


def button(parent, text, command):
    """A flat button (a Label, because Mac ignores Button colors)."""
    b = tk.Label(parent, text=text, bg=ACCENT, fg="white",
                 font=(FONT, 12, "bold"), padx=22, pady=9, cursor="hand2")
    b.bind("<Button-1>", lambda e: command())
    return b


class SocketChat:
    def __init__(self, root):
        self.root = root
        root.title("SocketChat")
        root.geometry("420x680")
        root.minsize(380, 560)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.quit)

        self.sock = None
        self.name = ""
        self.closing = False
        self.offline = False
        self.incoming = queue.Queue()   # messages from the listener thread
        self.frame = None

        self.show_login()
        self.poll()                     # start checking the queue

    # ------------------------------------------------------------------
    # Screens
    # ------------------------------------------------------------------
    def clear(self):
        if self.frame:
            self.frame.destroy()
        self.frame = tk.Frame(self.root, bg=BG)
        self.frame.pack(fill="both", expand=True)

    def field(self, label, default="", parent=None, show=""):
        parent = parent or self.frame
        tk.Label(parent, text=label, bg=BG, fg=MUTED,
                 font=(FONT, 11), anchor="w").pack(fill="x", padx=50, pady=(14, 4))
        e = tk.Entry(parent, bg=PANEL, fg=TEXT, insertbackground=TEXT,
                     relief="flat", font=(FONT, 14), highlightthickness=1,
                     highlightbackground=PANEL, highlightcolor=ACCENT, show=show)
        e.insert(0, default)
        e.pack(fill="x", padx=50, ipady=8)
        e.bind("<Return>", lambda ev: self.connect())
        return e

    def show_login(self):
        self.clear()
        tk.Label(self.frame, text="SocketChat", bg=BG, fg=TEXT,
                 font=(FONT, 30, "bold")).pack(pady=(70, 4))
        tk.Label(self.frame, text="Simple chat over TCP sockets", bg=BG,
                 fg=MUTED, font=(FONT, 12)).pack(pady=(0, 24))
        self.name_entry = self.field("Your name")
        self.ip_entry = self.field("Server address", "127.0.0.1")

        # Password box: only appears when the name is "admin"
        self.pw_frame = tk.Frame(self.frame, bg=BG)
        self.pw_entry = self.field("Admin password", parent=self.pw_frame, show="•")

        self.error = tk.Label(self.frame, text="", bg=BG, fg=RED,
                              font=(FONT, 11), wraplength=320)
        self.error.pack(pady=(16, 8))
        button(self.frame, "Join Chat", self.connect).pack()

        self.name_entry.bind("<KeyRelease>", self.toggle_password)
        self.name_entry.focus_set()

    def toggle_password(self, event=None):
        if self.name_entry.get().strip().lower() == "admin":
            self.pw_frame.pack(fill="x", before=self.error)
        else:
            self.pw_frame.pack_forget()

    def show_chat(self):
        self.clear()

        # Top bar
        header = tk.Frame(self.frame, bg=PANEL)
        header.pack(fill="x")
        tk.Label(header, text="SocketChat", bg=PANEL, fg=TEXT,
                 font=(FONT, 16, "bold")).pack(side="left", padx=16, pady=14)
        self.status = tk.Label(header, text="● Online", bg=PANEL, fg=GREEN,
                               font=(FONT, 11))
        self.status.pack(side="right", padx=16)

        # Bottom bar (packed before the chat area so it always stays visible)
        bottom = tk.Frame(self.frame, bg=PANEL)
        bottom.pack(side="bottom", fill="x")
        self.entry = tk.Entry(bottom, bg=BG, fg=TEXT, insertbackground=TEXT,
                              relief="flat", font=(FONT, 13), highlightthickness=1,
                              highlightbackground=BG, highlightcolor=ACCENT)
        self.entry.pack(side="left", fill="x", expand=True,
                        padx=(14, 8), pady=12, ipady=8)
        button(bottom, "Send", self.send_message).pack(side="right", padx=(0, 14))
        self.entry.bind("<Return>", self.send_message)

        # Message area
        self.chat = tk.Text(self.frame, bg=BG, fg=TEXT, relief="flat", wrap="word",
                            state="disabled", highlightthickness=0,
                            padx=12, pady=10, cursor="arrow")
        self.chat.pack(fill="both", expand=True)
        c = self.chat
        c.tag_configure("me", justify="right", foreground=ACCENT, font=(FONT, 13))
        c.tag_configure("me_meta", justify="right", foreground=MUTED, font=(FONT, 10))
        c.tag_configure("them", justify="left", foreground=TEXT, font=(FONT, 13))
        c.tag_configure("them_meta", justify="left", foreground=MUTED, font=(FONT, 10))
        c.tag_configure("system", justify="center", foreground=MUTED,
                        font=(FONT, 10, "italic"), spacing1=6, spacing3=6)
        self.entry.focus_set()

    # ------------------------------------------------------------------
    # Networking
    # ------------------------------------------------------------------
    def connect(self):
        name = self.name_entry.get().strip()
        host = self.ip_entry.get().strip() or "127.0.0.1"
        if not name:
            self.error.config(text="Please enter your name.")
            return
        password = self.pw_entry.get() if name.lower() == "admin" else ""

        sock = None
        try:
            sock = socket.create_connection((host, PORT), timeout=5)   # TCP connect
            join = {"type": "join", "name": name, "password": password}
            sock.sendall(json.dumps(join).encode() + b"\n")
            reader = sock.makefile("r", encoding="utf-8")
            reply = json.loads(reader.readline())                      # wait for server answer
        except (OSError, ValueError):
            if sock:
                sock.close()
            self.error.config(
                text="Can't reach the server.\nCheck the address and that server.py is running.")
            return

        if reply.get("type") != "welcome":
            sock.close()
            self.error.config(text=reply.get("text", "Could not join."))
            return

        sock.settimeout(None)
        self.sock, self.name = sock, name
        self.offline = False
        self.show_chat()
        if name.lower() == "admin":
            self.add_system("You are the admin. Commands: /kick name · /ban name · /unban name")
        threading.Thread(target=self.listen, args=(reader,), daemon=True).start()

    def listen(self, reader):
        """RECEIVER: runs in the background and waits for server messages."""
        try:
            for line in reader:
                self.incoming.put(json.loads(line))
        except (OSError, ValueError):
            pass
        self.incoming.put({"type": "disconnected"})

    def send_message(self, event=None):
        """SENDER: send what is typed in the box."""
        text = self.entry.get().strip()
        if not text or self.offline:
            return
        try:
            self.sock.sendall(json.dumps({"type": "msg", "text": text}).encode() + b"\n")
        except OSError:
            self.go_offline()
            return
        self.entry.delete(0, "end")

    def poll(self):
        """Every 100 ms, show anything the listener thread has received."""
        while not self.incoming.empty():
            data = self.incoming.get()
            kind = data.get("type")
            if kind == "msg":
                self.add_message(data["from"], data["text"], data["time"])
            elif kind == "system":
                self.add_system(data["text"])
            elif kind == "kicked":
                self.go_offline(data["text"])      # "You were kicked/banned by the admin."
            elif kind == "disconnected" and not self.closing:
                self.go_offline()
        self.root.after(100, self.poll)

    # ------------------------------------------------------------------
    # Showing things on screen
    # ------------------------------------------------------------------
    def add_message(self, who, text, time_):
        mine = who == self.name
        side = "me" if mine else "them"
        self.chat.config(state="normal")
        self.chat.insert("end", f"{'You' if mine else who}  ·  {time_}\n", side + "_meta")
        self.chat.insert("end", f"{text}\n\n", side)
        self.chat.config(state="disabled")
        self.chat.see("end")                      # auto-scroll

    def add_system(self, text):
        self.chat.config(state="normal")
        self.chat.insert("end", f"— {text} —\n", "system")
        self.chat.config(state="disabled")
        self.chat.see("end")

    def go_offline(self, note="Disconnected from server"):
        if self.offline:
            return
        self.offline = True
        self.status.config(text="● Offline", fg=RED)
        self.add_system(note)
        self.entry.config(state="disabled")

    def quit(self):
        self.closing = True
        if self.sock:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
                self.sock.close()
            except OSError:
                pass
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    SocketChat(root)
    root.mainloop()
