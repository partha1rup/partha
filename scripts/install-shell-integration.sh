#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BIN_DIR="$HOME/.local/bin"
SHARE_DIR="$HOME/.local/share/partha"
mkdir -p "$BIN_DIR" "$SHARE_DIR" "$HOME/.local/share/applications" "$HOME/.local/share/mime/packages"

cat > "$BIN_DIR/partha" <<WRAPPER
#!/usr/bin/env bash
export PYTHONPATH="$PROJECT_ROOT\${PYTHONPATH:+:\$PYTHONPATH}"
exec python3 -m partha_compiler "\$@"
WRAPPER
chmod +x "$BIN_DIR/partha"

# Also install into /usr/local/bin when writable so shebang lines such as
# #!/usr/bin/env partha work in non-interactive shells too.
if [ -w /usr/local/bin ]; then
  cp "$BIN_DIR/partha" /usr/local/bin/partha
  chmod +x /usr/local/bin/partha
fi

cp "$PROJECT_ROOT/shell/partha-hook.sh" "$SHARE_DIR/partha-hook.sh"

MARKER="# Partha shell integration"
SOURCE_LINE='[ -f "$HOME/.local/share/partha/partha-hook.sh" ] && . "$HOME/.local/share/partha/partha-hook.sh"'
for rc in "$HOME/.bashrc" "$HOME/.zshrc" "$HOME/.profile"; do
  touch "$rc"
  if ! grep -Fq "$MARKER" "$rc"; then
    printf '\n%s\n%s\n' "$MARKER" "$SOURCE_LINE" >> "$rc"
  fi
done

cat > "$HOME/.local/share/applications/partha.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=Partha Runtime
Comment=Run Partha programs
Exec=partha run %f
Terminal=true
Categories=Development;
MimeType=text/x-partha;
DESKTOP

cat > "$HOME/.local/share/mime/packages/partha.xml" <<'MIME'
<?xml version="1.0" encoding="UTF-8"?>
<mime-info xmlns="http://www.freedesktop.org/standards/shared-mime-info">
  <mime-type type="text/x-partha">
    <comment>Partha program</comment>
    <subclass-of type="text/plain"/>
    <glob pattern="*.partha" weight="100"/>
  </mime-type>
</mime-info>
MIME

if command -v update-mime-database >/dev/null 2>&1; then
  update-mime-database "$HOME/.local/share/mime" >/dev/null 2>&1 || true
fi
if command -v xdg-mime >/dev/null 2>&1; then
  xdg-mime default partha.desktop text/x-partha >/dev/null 2>&1 || true
fi

chmod +x "$PROJECT_ROOT"/examples/*.partha 2>/dev/null || true

echo "Partha shell integration installed."
echo "Open a new terminal, or run: source ~/.bashrc"
echo "Then type a .partha filename, for example: hello.partha"
