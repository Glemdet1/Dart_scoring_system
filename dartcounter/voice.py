"""Spoken announcements through the pc speakers (Windows)."""
import re, subprocess, sys, threading



class PcVoice:
    """Says 'Game on' and 'Game shot' through the pc's speakers (Windows speech)."""

    def __init__(self, enabled=True):
        self.enabled = enabled and sys.platform == "win32"
        self.lock = threading.Lock()

    def say_event(self, ev):
        kind = ev.get("kind")
        who = re.sub(r"[^A-Za-z0-9 ]", "", str(ev.get("who", "")))
        text = {"start": "Game on", "win": f"Game shot. {who} wins the game", "180": "One hundred and eighty"}.get(kind)
        if text:
            self.say(text)

    def say(self, text):
        if not self.enabled:
            return
        script = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                  "try { $v = $s.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo } | Where-Object { $_.Culture.Name -like 'en*' } | "
                  "Select-Object -First 1; if ($v) { $s.SelectVoice($v.Name) } } catch {}; "
                  f"$s.Speak('{text}')")

        def run():
            with self.lock:
                try:
                    subprocess.run(["powershell", "-NoProfile", "-Command", script], timeout=20,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                except (OSError, subprocess.SubprocessError):
                    pass
        threading.Thread(target=run, daemon=True).start()


