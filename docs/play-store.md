# Publishing LabForge on Google Play

Everything for the store page is in `store/play/`. What is left needs your accounts and keys.

| File | Where it goes in Play Console → Main store listing |
| --- | --- |
| `icon-512.png` | App icon |
| `feature-graphic.png` | Feature graphic |
| `phone/01…07` | Phone screenshots, in this order |
| `tablet/01…04` | 7-inch and 10-inch tablet screenshots (the same four) |
| `listing/title.txt`, `short-description.txt`, `full-description.txt` | App name, short and full description |
| `listing/release-notes.txt` | Release notes of the first release |

The screens are real captures of the app with a made-up student. To change a caption or the logo,
edit `store/source/carousel.py` or `logo.py` and run `python store/source/icons.py` and
`python store/source/carousel.py` (they need Chrome, Pillow and `npm ci` in `apps/frontend`).

## 1. Put this version live

The app shows the live website, so the site has to have these changes before anyone reviews the
app. On Render set:

| Variable | Value |
| --- | --- |
| `ANDROID_APP_PACKAGE` | `in.labforge.app` |
| `ANDROID_APP_SHA256` | the fingerprints from step 3, comma-separated |
| `LABFORGE_PUBLIC_URL` | `https://labforge-e9yk.onrender.com` |
| `VITE_CONTACT_EMAIL` | **Required before you submit.** An address you read. Without it the privacy policy has no private contact, and someone who can't sign in has no way to ask for deletion |
| `LABFORGE_REVIEW_EMAIL`, `LABFORGE_REVIEW_CODE` | an address you own and six digits you choose (not all alike), for Google's reviewers |

Then sign in once with the review address and give it about 20 reports under `/admin` → Accounts.
Reviewers try things several times, and may delete the account: check it again before each submission.

`VITE_` values are built into the page, so deploy again after changing one.

Open `/privacy`, `/delete-account` and `/.well-known/assetlinks.json` on the site: all three must load.

**Choose the address before you publish.** It is built into the app. If you plan to buy a domain,
set it up first and put it in the repository variable `LABFORGE_APP_URL`; changing it later means
an app update.

## 2. Signing key

Make the key once and back it up (the commands are in [apps/android/README.md](../apps/android/README.md)),
then add the four repository secrets: `ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`,
`ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD`. Tag a release (`vX.Y.Z`) and download
`labforge-vX.Y.Z-android.aab` from it. Each upload to Play needs a higher version than the last.

## 3. Play Console

1. Create the app: free, "App", default language English (India).
2. Upload the `.aab` to **Testing → Closed testing**. Accept Play App Signing.
3. Copy the SHA-256 from **App integrity → App signing key certificate** *and* the one of your
   upload key into `ANDROID_APP_SHA256` on Render. Without Play's fingerprint the installed app
   shows an address bar.
4. Fill in **App content** with the answers below.
5. A personal developer account made after 13 November 2023 needs
   [12 testers who stay opted in for 14 days in a row](https://support.google.com/googleplay/android-developer/answer/14151465?hl=en)
   before it can ask for production access. Start this first: it is the longest step.
6. Once the app is public, set `LABFORGE_ANDROID_URL` to its Play page, so the website's
   "Download the app" button leads there.

## App content answers

These describe the app as it is now. Change them if you turn on ads or error reports.

- **Privacy policy:** `https://labforge-e9yk.onrender.com/privacy`
- **App access:** some parts are restricted. Give the reviewer email and code, and write: "Tap Email
  me a code, then type the code given here. No email is sent. To try a report, choose Paste the text
  instead and paste any programming exercise." Keep the server awake during the review.
- **Ads:** *No* while `VITE_ADSENSE_CLIENT` and `VITE_REWARDED_AD_UNIT` are empty, as they are on the
  live site today. *Yes* from the day either is set. Update it before you turn ads on.
- **Content rating:** category Utility, productivity, communication or other. No violence, sexual
  content, gambling or drugs. Users can't talk to each other or see each other's reports. If asked
  about AI-generated content: yes, text and code, and it can be reported inside the app.
- **Target audience:** 18 and over. Not appealing to children.
- **News, government, health, finance:** no to each.
- **Account deletion URL:** `https://labforge-e9yk.onrender.com/delete-account`

### Data safety

Collects data: yes. Encrypted in transit: yes. Can be deleted on request: yes.

| Data | Collected | Shared | Required | Why |
| --- | --- | --- | --- | --- |
| Email address | yes | no | required | account management, app functionality, fraud prevention |
| Name | yes | no | optional | app functionality (printed on the report) |
| User IDs (the UID on the report) | yes | no | optional | app functionality |
| Device or other IDs (a random id for the browser) | yes | no | required | app functionality, fraud prevention |
| Files and docs (the sheet) | yes | yes | optional | app functionality |
| Photos (screenshots you add) | yes | no | optional | app functionality |
| Other user-generated content (code, notes, feedback) | yes | yes | optional | app functionality |
| App interactions (which reports were made, what failed) | yes | no | required | app functionality, analytics |

"Shared" is yes where the text goes to an AI service: some free plans let the provider use what it
receives to improve its own products, so it is more than a service provider working for you.
With AdSense on, also declare device or other IDs as shared, and approximate location and app interactions as
collected and shared for advertising. With Sentry on, declare crash logs and diagnostics.

## What could hold it up

- **"Enabling dishonest behaviour".** Play
  [doesn't allow apps that help people mislead others](https://support.google.com/googleplay/android-developer/answer/9888077),
  and a reviewer may read "Lab report out" that way. The description and most of the pictures are about
  running, checking and understanding programs, and the app tells students to follow their college's
  rules. Keep to that in replies and adverts: no "let it do your assignment".
- **Ads.** [Google's publisher rules](https://support.google.com/publisherpolicies/answer/10436828)
  have the same clause, so AdSense may refuse the site even if Play accepts the app.
- **The college's name.** The "Chandigarh University CSE layout (unofficial)" format prints the
  university's header. The store pictures don't show it, and the app starts with the plain format, but
  it is still one tap away and the university could object to it. Written permission, or leaving that format out of the app, removes the risk.
- **A sleeping server.** On Render's free plan the first open can take a minute, and a reviewer may
  take that for a broken app.
