#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CLI_ONLY="${1:-}"

SHARE_DIR="$HOME/.local/share/interview-extractor"
BIN_DIR="$HOME/.local/bin"
CODEX_SKILLS_DIR="$HOME/.agents/skills"
AGY_SKILLS_DIR="$HOME/.gemini/config/skills"
CODEX_HOME_DIR="${CODEX_HOME:-$HOME/.codex}"

echo "Installing interview-extractor from $REPO_ROOT ..."

# 1. Install standalone Python package into ~/.local/share/interview-extractor
rm -rf "$SHARE_DIR/interview_extractor"
mkdir -p "$SHARE_DIR" "$BIN_DIR"
cp -R "$REPO_ROOT/interview_extractor" "$SHARE_DIR/interview_extractor"
find "$SHARE_DIR" -name "__pycache__" -type d -exec rm -rf {} +

cat > "$BIN_DIR/interview-extractor" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="$HOME/.local/share/interview-extractor${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m interview_extractor.cli "$@"
EOF
chmod a+rx "$BIN_DIR/interview-extractor"

# 2. Install Codex profile
mkdir -p "$CODEX_HOME_DIR"
cp "$REPO_ROOT/config/interview.config.toml" "$CODEX_HOME_DIR/interview.config.toml"

# 3. Optionally install manual skill copies (skip when installed via plugin)
if [ "$CLI_ONLY" != "--cli-only" ]; then
  mkdir -p "$CODEX_SKILLS_DIR" "$AGY_SKILLS_DIR"
  rm -rf "$CODEX_SKILLS_DIR/interview-extractor"
  cp -R "$REPO_ROOT/skills/interview-extractor" "$CODEX_SKILLS_DIR/interview-extractor"
  ln -sfn "$CODEX_SKILLS_DIR/interview-extractor" "$AGY_SKILLS_DIR/interview-extractor"
fi

echo "Done:"
echo "  CLI:           $BIN_DIR/interview-extractor"
echo "  Package:       $SHARE_DIR/interview_extractor"
echo "  Codex profile: $CODEX_HOME_DIR/interview.config.toml (codex -p interview)"
if [ "$CLI_ONLY" != "--cli-only" ]; then
  echo "  Codex skill:   $CODEX_SKILLS_DIR/interview-extractor"
  echo "  AGY symlink:   $AGY_SKILLS_DIR/interview-extractor -> $(readlink "$AGY_SKILLS_DIR/interview-extractor")"
fi
