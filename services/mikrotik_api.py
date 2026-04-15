"""
Low-level RouterOS API client (port 8728).
Tidak butuh library tambahan — pakai socket langsung.
"""

import socket
import hashlib
import binascii


class MikrotikAPI:
    def __init__(self, host: str, username: str, password: str, port: int = 8728, timeout: int = 10):
        self.host     = host
        self.username = username
        self.password = password
        self.port     = port
        self.timeout  = timeout
        self.sock     = None

    # ── Connect & Login ───────────────────────────────────
    def connect(self) -> bool:
        try:
            self.sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
            self._login()
            return True
        except Exception as e:
            raise ConnectionError(f"Gagal konek ke Mikrotik {self.host}:{self.port} → {e}")

    def disconnect(self):
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None

    def _login(self):
        # Coba login modern (ROS 6.43+)
        self._send_sentence(["/login", f"=name={self.username}", f"=password={self.password}"])
        response = self._read_sentence()

        if response and response[0] == "!done":
            return  # Login berhasil (modern)

        # Fallback: login lama dengan challenge (ROS < 6.43)
        challenge = None
        for word in response:
            if word.startswith("=ret="):
                challenge = word[5:]
                break

        if challenge:
            hashed = self._hash_password(self.password, challenge)
            self._send_sentence(["/login", f"=name={self.username}", f"=response=00{hashed}"])
            response = self._read_sentence()
            if not response or response[0] != "!done":
                raise PermissionError("Login Mikrotik gagal — cek username/password")

    def _hash_password(self, password: str, challenge: str) -> str:
        md5 = hashlib.md5()
        md5.update(b"\x00")
        md5.update(password.encode("utf-8"))
        md5.update(binascii.unhexlify(challenge))
        return md5.hexdigest()

    # ── Send & Receive ─────────────────────────────────────
    def _encode_length(self, length: int) -> bytes:
        if length < 0x80:
            return bytes([length])
        elif length < 0x4000:
            length |= 0x8000
            return bytes([(length >> 8) & 0xFF, length & 0xFF])
        elif length < 0x200000:
            length |= 0xC00000
            return bytes([(length >> 16) & 0xFF, (length >> 8) & 0xFF, length & 0xFF])
        elif length < 0x10000000:
            length |= 0xE0000000
            return bytes([(length >> 24) & 0xFF, (length >> 16) & 0xFF,
                          (length >> 8) & 0xFF, length & 0xFF])
        else:
            return bytes([0xF0, (length >> 24) & 0xFF, (length >> 16) & 0xFF,
                          (length >> 8) & 0xFF, length & 0xFF])

    def _send_sentence(self, words: list):
        sentence = b""
        for word in words:
            encoded = word.encode("utf-8")
            sentence += self._encode_length(len(encoded)) + encoded
        sentence += b"\x00"
        self.sock.sendall(sentence)

    def _read_length(self) -> int:
        b = self.sock.recv(1)
        if not b:
            return 0
        first = b[0]
        if first < 0x80:
            return first
        elif first < 0xC0:
            second = self.sock.recv(1)[0]
            return ((first & ~0x80) << 8) | second
        elif first < 0xE0:
            data = self.sock.recv(2)
            return ((first & ~0xC0) << 16) | (data[0] << 8) | data[1]
        elif first < 0xF0:
            data = self.sock.recv(3)
            return ((first & ~0xE0) << 24) | (data[0] << 16) | (data[1] << 8) | data[2]
        else:
            data = self.sock.recv(4)
            return (data[0] << 24) | (data[1] << 16) | (data[2] << 8) | data[3]

    def _read_sentence(self) -> list:
        words = []
        while True:
            length = self._read_length()
            if length == 0:
                break
            word = b""
            while len(word) < length:
                chunk = self.sock.recv(length - len(word))
                if not chunk:
                    break
                word += chunk
            words.append(word.decode("utf-8", errors="replace"))
        return words

    # ── Query API ─────────────────────────────────────────
    def query(self, command: str, params: list = None) -> list:
        """
        Kirim command ke Mikrotik dan kembalikan list of dict.
        Contoh: query("/interface/print")
        """
        sentence = [command]
        if params:
            sentence.extend(params)
        sentence.append("=.proplist=" + ",".join(params) if params and params[0].startswith(".proplist") else "")
        # Bersihkan empty string
        sentence = [s for s in sentence if s]

        self._send_sentence(sentence)

        results = []
        current = {}

        while True:
            words = self._read_sentence()
            if not words:
                break

            reply_type = words[0] if words else ""

            if reply_type == "!re":
                current = {}
                for word in words[1:]:
                    if "=" in word and word.startswith("="):
                        key, _, value = word[1:].partition("=")
                        current[key] = value
                results.append(current)

            elif reply_type == "!done":
                break

            elif reply_type == "!trap":
                error_msg = ""
                for word in words[1:]:
                    if word.startswith("=message="):
                        error_msg = word[9:]
                raise RuntimeError(f"Mikrotik error: {error_msg}")

        return results

    # ── Context manager ───────────────────────────────────
    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *args):
        self.disconnect()
