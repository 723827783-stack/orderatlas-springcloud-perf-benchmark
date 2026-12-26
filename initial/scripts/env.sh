# Shared environment resolution for the OrderAtlas helper scripts.
# shellcheck shell=bash
# Override JAVA_HOME / MVN_BIN if your JDK 21 or Maven lives somewhere else.
if [ -z "${JAVA_HOME:-}" ] && [ -d "$HOME/.local/jdk/jdk-21.0.5.jdk" ]; then
  export JAVA_HOME="$HOME/.local/jdk/jdk-21.0.5.jdk"
fi
if [ -n "${JAVA_HOME:-}" ] && [ -x "$JAVA_HOME/bin/java" ]; then
  JAVA_BIN="$JAVA_HOME/bin/java"
else
  JAVA_BIN="$(command -v java || true)"
fi
if [ -x "$HOME/.local/apache-maven-3.9.16/bin/mvn" ]; then
  MVN_BIN="${MVN_BIN:-$HOME/.local/apache-maven-3.9.16/bin/mvn}"
else
  MVN_BIN="${MVN_BIN:-mvn}"
fi
if [ -z "$JAVA_BIN" ]; then
  echo "ERROR: java not found. Set JAVA_HOME to a JDK 21 installation." >&2
  exit 1
fi
