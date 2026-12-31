# Partha shell integration.
# Typing a .partha filename in Bash or Zsh runs it with the Partha runtime:
#   hello.partha
#   "my program.partha"
#   hello.partha arg1 arg2

case ":$PATH:" in
  *":$HOME/.local/bin:"*) ;;
  *) export PATH="$HOME/.local/bin:$PATH" ;;
esac

_partha_is_partha_file() {
  case "$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')" in
    *.partha) return 0 ;;
    *) return 1 ;;
  esac
}

_partha_run_typed_file() {
  _partha_cmd="$1"
  shift
  case "$_partha_cmd" in
    */*) _partha_file="$_partha_cmd" ;;
    *) _partha_file="./$_partha_cmd" ;;
  esac
  if [ -f "$_partha_file" ]; then
    command partha run "$_partha_file" -- "$@"
    return $?
  fi
  printf 'partha: file not found: %s\n' "$_partha_cmd" >&2
  return 127
}

if [ -n "${ZSH_VERSION:-}" ]; then
  command_not_found_handler() {
    if _partha_is_partha_file "$1"; then
      _partha_run_typed_file "$@"
      return $?
    fi
    printf 'zsh: command not found: %s\n' "$1" >&2
    return 127
  }
else
  command_not_found_handle() {
    if _partha_is_partha_file "$1"; then
      _partha_run_typed_file "$@"
      return $?
    fi
    printf 'bash: %s: command not found\n' "$1" >&2
    return 127
  }
fi
