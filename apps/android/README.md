# LabForge for Android

A Trusted Web Activity: a small Android app that opens the live LabForge site full screen in the
phone's Chrome. Sign-in, uploads and downloads work as on the web, and the app never needs an
update when the site changes. A phone whose browser can't show it full screen gets that browser's
own tab; only a phone with no such browser falls back to a WebView (which can't pick or save files).

GitHub builds it (`.github/workflows/android.yml`); nothing needs installing on your computer.

| Build | When | Where |
| --- | --- | --- |
| Debug APK | every change under `apps/android/`, and every release | the run's `android-app` artifact, and the release |
| Signed APK + AAB (for Play) | releases, once the signing secrets below exist | the release |

## Release signing (one time)

The signing key is the app's identity: lose it and the Play Store listing can never be updated.
Make it once, back it up somewhere safe, and keep it out of the repository.

```powershell
keytool -genkeypair -v -keystore labforge-release.jks -alias labforge -keyalg RSA -keysize 4096 -validity 10000
[Convert]::ToBase64String([IO.File]::ReadAllBytes("labforge-release.jks")) | Set-Clipboard
```

Repository secrets (Settings → Secrets and variables → Actions): `ANDROID_KEYSTORE_BASE64` (the
clipboard), `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS` (`labforge`), `ANDROID_KEY_PASSWORD`.

## Full screen, no URL bar

Chrome hides its URL bar only when the site vouches for the app. Print the key's fingerprint:

```powershell
keytool -list -v -keystore labforge-release.jks -alias labforge
```

and on Render set `ANDROID_APP_PACKAGE=in.labforge.app` and `ANDROID_APP_SHA256=<the SHA256 line>`.
The server then answers `/.well-known/assetlinks.json`. (Play App Signing re-signs the app: add the
fingerprint from Play Console → App integrity too, comma-separated.)

Debug builds are signed with a throwaway key, so they always show the URL bar, and each one
must be uninstalled before the next is installed.

## Google Play rules

The store page, the form answers and the steps are in [docs/play-store.md](../../docs/play-store.md).

The app adds `?app=android` to every address it opens (`LauncherActivity.java`). The page notes that (for the app's own tab only, never the
student's ordinary Chrome tabs) and hides the Razorpay report packs: Play doesn't allow outside
payments for digital goods in an app. Invites and rewarded ads still work, and so do the site's
web ads (a TWA is Chrome, so AdSense runs as on the website).

## Settings

- Site: repository variable `LABFORGE_APP_URL` (default `https://labforge-e9yk.onrender.com`).
- Package: `in.labforge.app` in `app/build.gradle`. It is permanent once published on Play.
