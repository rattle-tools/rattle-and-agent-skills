#!/usr/bin/env bash
# Shared profile and credential preflight. Source after setting ROOT.
# Use FreeHand's public offline status command; never copy/read credentials here.
FREEHAND_EXPERIMENT_HOME="$ROOT/.poc/freehand-home"

freehand_profile_ready() {
  FREEHAND_HOME="$FREEHAND_EXPERIMENT_HOME" freehand status >/dev/null 2>&1
}

freehand_login_instructions() {
  printf '%s\n' 'FreeHand uses a separate profile for this experiment; a normal freehand login uses a different profile.'
  printf '%s\n' 'Sign into this experiment with:'
  printf '  FREEHAND_HOME=%q freehand login\n' "$FREEHAND_EXPERIMENT_HOME"
}

setup_freehand_login() {
  if freehand_profile_ready; then
    printf '%s\n' 'FreeHand credentials are available for this experiment.'
    return 0
  fi

  freehand_login_instructions
  printf '%s\n' 'FreeHand handles sign-in. Credentials stay in the ignored .poc/freehand-home profile.'
  printf 'Sign into FreeHand for this experiment now? [y/N] '
  local login_answer
  if IFS= read -r login_answer; then
    case "$login_answer" in
      [yY]|[yY][eE][sS])
        if FREEHAND_HOME="$FREEHAND_EXPERIMENT_HOME" freehand login; then
          if freehand_profile_ready; then
            printf '%s\n' 'FreeHand credentials are available for this experiment.'
            return 0
          fi
        fi
        printf '%s\n' 'FreeHand sign-in did not finish or credentials could not be confirmed.'
        ;;
    esac
  fi

  printf '\n%s\n' 'Login pending. Deterministic setup is complete; sign in before the live agent run.'
  freehand_login_instructions
  return 0
}
