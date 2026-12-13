"""
Node.js security VM bridge for request signing and payload decryption.
"""

import json
import subprocess
import threading
from pathlib import Path


class NodeSignerBridge:
    """Bridge communicating with comix_signer.js over stdin/stdout."""

    def __init__(
        self,
        script_path: str,
        secure_js_path: str,
        cfg_token: str,
        manga_id: str,
        base_url: str = "https://comix.li"
    ):
        self.script_path = str(Path(script_path).resolve())
        self.secure_js_path = str(Path(secure_js_path).resolve()).replace("\\", "/")
        self.cfg_token = cfg_token
        self.manga_id = manga_id
        self.base_url = (base_url or "https://comix.li").rstrip("/")
        self._msg_id = 0
        self._lock = threading.Lock()

        self.proc = subprocess.Popen(
            ["node", self.script_path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            encoding="utf-8"
        )

        try:
            res = self._send({
                "action": "init",
                "securePath": self.secure_js_path,
                "cfg": self.cfg_token,
                "mangaId": self.manga_id,
                "baseUrl": self.base_url
            })
            if not res.get("success"):
                raise RuntimeError(f"Signer bridge init failed: {res.get('error')}")
        except Exception:
            self.close()
            raise

    def _send(self, payload: dict) -> dict:
        lock = getattr(self, "_lock", None)
        if lock is None:
            lock = threading.Lock()
            self._lock = lock
        with lock:
            self._msg_id += 1
            req_id = self._msg_id
            payload["id"] = req_id
            line = json.dumps(payload) + "\n"
            self.proc.stdin.write(line)
            self.proc.stdin.flush()
            resp_line = self.proc.stdout.readline()
            if not resp_line:
                err = self.proc.stderr.read()
                raise RuntimeError(f"Signer bridge process exited unexpectedly: {err}")
            resp = json.loads(resp_line)
            if "id" in resp and resp["id"] is not None and resp["id"] != req_id:
                raise RuntimeError(f"Signer bridge response ID mismatch: expected {req_id}, got {resp['id']}")
            return resp

    def sign(self, url_path: str, params: dict = None, chapter_id: str = None, manga_id: str = None) -> dict:
        payload = {
            "action": "sign",
            "urlPath": url_path,
            "params": params or {},
            "chapterId": chapter_id
        }
        if manga_id:
            payload["mangaId"] = manga_id
        res = self._send(payload)
        if not res.get("success"):
            raise RuntimeError(f"Failed to sign request {url_path}: {res.get('error')}")
        return res.get("params", {})

    def decrypt(self, url_path: str, data: dict, chapter_id: str = None, manga_id: str = None) -> dict:
        payload = {
            "action": "decrypt",
            "urlPath": url_path,
            "chapterId": chapter_id,
            "data": data
        }
        if manga_id:
            payload["mangaId"] = manga_id
        res = self._send(payload)
        if not res.get("success"):
            raise RuntimeError(f"Failed to decrypt response for {url_path}: {res.get('error')}")
        return res.get("data", {})

    def close(self):
        if self.proc.poll() is not None:
            return
        self.proc.terminate()
        try:
            self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=2)
