"""標準の RobotFileParser を、RFC 9309 の * と $ に対応した Protego で判定するよう差し替える。
fetch_docs.py の先頭で import するだけで有効になる(Protego が無ければ何もしない)。"""
import urllib.robotparser as _rp

try:
    from protego import Protego
except ImportError:  # 無ければ一度だけ入れてみる
    import subprocess
    import sys
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "--user", "-q", "protego"], timeout=120, check=False)
        from protego import Protego
    except Exception:  # noqa: BLE001
        Protego = None

if Protego is not None:
    _orig_parse = _rp.RobotFileParser.parse

    def _parse(self, lines):
        _orig_parse(self, lines)
        self._protego = Protego.parse("\n".join(lines))

    def _can_fetch(self, useragent, url):
        p = getattr(self, "_protego", None)
        if p is None:
            return False
        return p.can_fetch(url, useragent)

    _rp.RobotFileParser.parse = _parse
    _rp.RobotFileParser.can_fetch = _can_fetch
