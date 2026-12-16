#!/usr/bin/env bash
# Install the APK on a running emulator, open the app, and wait until the LabForge page is on
# screen. CI runs it (android.yml); the screenshot and screen text are kept as an artifact.
set -euo pipefail
apk="$1"
out="${2:-emulator}"
mkdir -p "$out"

adb wait-for-device
# A fresh emulator's Chrome opens on its welcome screen; a real phone's Chrome is already set up.
# Skip the welcome screen the way Chrome's own test setup does.
adb shell 'echo "_ --disable-fre --no-default-browser-check --no-first-run" > /data/local/tmp/chrome-command-line'
adb shell am set-debug-app --persistent com.android.chrome
adb shell am force-stop com.android.chrome
adb install -r "$apk"
adb logcat -c
adb shell am start -W -n in.labforge.app/com.google.androidbrowserhelper.trusted.LauncherActivity

# The site may be waking up (Render's free plan sleeps), so allow a few minutes.
for i in $(seq 1 30); do
  sleep 10
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
  adb pull /sdcard/ui.xml "$out/ui.xml" >/dev/null 2>&1 || true
  if grep -qiE "experiment sheet|Sign in to write a report" "$out/ui.xml" 2>/dev/null; then
    adb exec-out screencap -p > "$out/screen.png"
    adb shell dumpsys activity activities | grep -E "mResumedActivity|topResumedActivity" | tee "$out/activity.txt"
    echo "LabForge is on screen after $((i * 10))s."
    exit 0
  fi
  top=$(adb shell dumpsys activity activities | grep -m1 -E "topResumedActivity" || true)
  echo "waiting for the page ($((i * 10))s): ${top##* u0 }"
done

adb exec-out screencap -p > "$out/screen.png" || true
adb shell dumpsys activity activities | grep -E "mResumedActivity|topResumedActivity" > "$out/activity.txt" || true
cat "$out/activity.txt"
adb logcat -d > "$out/logcat.txt" || true
grep -E "AndroidRuntime|FATAL|labforge|TWA|TrustedWeb|androidbrowserhelper|customtabs" "$out/logcat.txt" | tail -60 || true
echo "The page never appeared." >&2
exit 1
