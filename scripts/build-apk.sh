#!/bin/bash
# Build APK Release de Motor Inspection para Android
# Uso: bash scripts/build-apk.sh [version] [backend_url]
#
# Requisitos:
#   - JDK 17+
#   - Android SDK (ANDROID_HOME)
#   - Node.js 20+
#
# Ejemplo:
#   bash scripts/build-apk.sh 1.0.0 http://localhost:8000

set -e

VERSION=${1:-1.0.0}
BACKEND_URL=${2:-http://localhost:8000}

echo "========================================"
echo "  Motor Inspection — Build APK v$VERSION"
echo "========================================"
echo ""

# 1. Build frontend con URL del backend
echo "[1/4] Build frontend (VITE_API_URL=$BACKEND_URL)..."
cd "$(dirname "$0")/../frontend"
VITE_API_URL=$BACKEND_URL npm run build

# 2. Sync con Capacitor
echo "[2/4] Capacitor sync..."
npx cap sync android

# 3. Build APK Release
echo "[3/4] Compilando APK (assembleRelease)..."
cd android
./gradlew assembleRelease

# 4. Copiar APK
echo "[4/4] Copiando APK..."
APK_SRC="app/build/outputs/apk/release/app-release-unsigned.apk"
APK_DST="../../MotorInspection-v${VERSION}-unsigned.apk"
cp "$APK_SRC" "$APK_DST"

echo ""
echo "========================================"
echo "  APK generado: $APK_DST"
echo ""
echo "  Para firmar:"
echo "    jarsigner -keystore <keystore> \\"
echo "      $APK_DST <alias>"
echo ""
echo "  O alinearlo con zipalign:"
echo "    zipalign -v 4 $APK_DST MotorInspection-v$VERSION.apk"
echo "========================================"
